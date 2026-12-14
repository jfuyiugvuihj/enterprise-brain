"""JWT auth and user management with PostgreSQL fallback."""
import os
import re
import secrets  # 只为一件事留在这儿：给 SSO 新建用户铸造不可猜的本地占位口令（见 upsert_sso_user）
import time
from threading import RLock
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
import yaml
from dotenv import load_dotenv
from fastapi import Request

from app.common.logger import logger

load_dotenv()

try:
    import psycopg
    from psycopg.rows import dict_row
except ModuleNotFoundError:  # pragma: no cover
    psycopg = None
    dict_row = None

_tz = timezone(timedelta(hours=8))
_PG_URL = os.getenv("DATABASE_URL", "postgresql://postgres@localhost:5432/enterprise_brain")

# ---------------------------------------------------------------------------
# R229 乙案（把短暂解析失败收敛成可重试）——鉴权建连的时延参数。
#
# 现网症状：/queue/status 间歇 500，栈停在
# `psycopg.OperationalError: failed to resolve host 'postgres' [Errno -3]`。
# 根因是鉴权这条路"每个请求新建一条 psycopg 连接、失败即抛给调用方"，而
# `_raw_conn()` 连 `connect_timeout` 都没有，于是解析器抖一下 = 用户一个 500。
#
# 下面五个数全是"有界"，不是"最优"：调大能多吸一点抖动，调大的同时拉长最坏情况
# 的单请求时延，而这条路跑在事件循环上（见 `_connect_for_request` 代价 5）。
# ---------------------------------------------------------------------------
_CONNECT_TIMEOUT_SECONDS = 2
_CONNECT_ATTEMPTS = 3
_RETRY_BACKOFF_BASE_SECONDS = 0.05
_RETRY_BACKOFF_CAP_SECONDS = 0.2
_RETRY_BUDGET_SECONDS = 3.0

# ---------------------------------------------------------------------------
# R230 自愈：上面那五个数管的是"一枚请求怎么连"，这枚数管的是"隔多久才许再问一次"。
#
# 它不是第二套时延参数——超时/退避/预算仍然只有 R229 那五枚，本单一个新数都不带。
# 它是一枚节流：没有它，每一发撞上门的登录请求都会自己去握一次手（见
# `_retry_readiness_probe` 的代价 2）。
# ---------------------------------------------------------------------------
_READY_PROBE_INTERVAL_SECONDS = 15.0

_config_path = os.path.join(os.path.dirname(__file__), "..", "..", "config.yaml")
_config = {}
try:
    with open(_config_path, "r", encoding="utf-8") as f:
        _config = yaml.safe_load(f) or {}
except FileNotFoundError:
    pass

_auth_cfg = _config.get("auth", {})
_EXPIRE_HOURS = _auth_cfg.get("token_expire_hours", 24)

PUBLIC_PATHS = {"/", "/docs", "/openapi.json", "/redoc", "/api/v1/login", "/api/v1/health", "/api/v1/sso/login"}
_MEM_USERS: dict[str, dict] = {}
_MEM_ACCOUNT_LOCK = RLock()
_PRODUCTION_ENVIRONMENTS = {"production", "prod"}


class _FakeRow:
    def __init__(self, row: dict | None = None, rowcount: int = 0):
        self._row = row
        self.rowcount = rowcount

    def fetchone(self):
        return self._row

    def fetchall(self):
        return [self._row] if self._row else []


class _FakeConn:
    def execute(self, sql: str, params=None):
        text = sql.lower()
        params = params or ()
        if "select id from users where username" in text:
            username = params[0] if params else ""
            row = _MEM_USERS.get(username)
            return _FakeRow({"id": row["id"]} if row else None)
        if "delete from users where username like" in text:
            removed = 0
            for key, user in list(_MEM_USERS.items()):
                if key.startswith("test_"):
                    _MEM_USERS.pop(key, None)
                    removed += 1
            return _FakeRow(rowcount=removed)
        if "delete from users where username =" in text:
            username = params[0] if params else ""
            removed = 1 if _MEM_USERS.pop(username, None) else 0
            return _FakeRow(rowcount=removed)
        return _FakeRow()

    def commit(self):
        return None

    def close(self):
        return None


def _is_production_environment() -> bool:
    return os.getenv("APP_ENV", "development").strip().lower() in _PRODUCTION_ENVIRONMENTS


def _jwt_secret() -> str:
    secret = (
        os.getenv("JWT_SECRET")
        or os.getenv("JWT_SECRET_KEY")
        or _auth_cfg.get("jwt_secret")
        or ""
    ).strip()
    if secret:
        return secret
    if _is_production_environment():
        raise RuntimeError("JWT_SECRET or JWT_SECRET_KEY is required in production")
    return "dev-secret-change-me"


def _bootstrap_admin_credentials() -> tuple[str, str]:
    username = os.getenv("AUTH_USERNAME", "").strip()
    password_hash = os.getenv("AUTH_PASSWORD_HASH", "").strip()
    if _is_production_environment():
        if not username:
            raise RuntimeError(
                "AUTH_USERNAME is required in production: it names the first administrator account"
            )
        if not password_hash:
            raise RuntimeError(
                "AUTH_PASSWORD_HASH is required in production: it is the credential of the first "
                "administrator account (see deploy/README.server.md)"
            )
    if not username:
        username = "admin"
    if not password_hash:
        password_hash = bcrypt.hashpw("admin123".encode(), bcrypt.gensalt()).decode()
    return username, password_hash


if _is_production_environment():
    _jwt_secret()


def _load_memory_admin():
    username, password_hash = _bootstrap_admin_credentials()
    _MEM_USERS[username] = {
        "id": 1,
        "username": username,
        "password_hash": password_hash,
        "role": "admin",
        "department": _bootstrap_admin_department(),
    }


def _using_memory_store() -> bool:
    return psycopg is None or not _db_ready


def user_storage_state() -> dict:
    """Name the user store this process authenticates against."""
    if psycopg is not None and _db_ready:
        return {
            "storage_mode": "postgres",
            "durable": True,
            "shared_across_processes": True,
            "protection": "none",
            "detail": "users table served by PostgreSQL",
        }
    reason = (
        "psycopg driver is unavailable"
        if psycopg is None
        else "PostgreSQL is not reachable, users live in the process-local table"
    )
    return {
        "storage_mode": "unavailable" if _is_production_environment() else "memory",
        "durable": False,
        "shared_across_processes": False,
        "protection": "refuse_start" if _is_production_environment() else "none",
        "detail": reason,
    }


_last_ready_probe_at: float | None = None


def _retry_readiness_probe() -> bool:
    """在"拒绝"落下来之前，给这个进程一次重新确认用户库是不是真的不通的机会。

    为什么必须长在这一支（R230 的病，形状是修前的）：修前 `_db_ready` 只有两处置真——import 期
    探针与 `_get_conn()`，而后者那一枚长在 `if not _db_ready` 里，要走到它必须先过开头的
    `if _using_memory_store(): return _FakeConn()`，后者恰在 `_db_ready` 为假时为真 ⇒ 那一格
    恒不可达（R246 已把这段死码连同 `global` 删掉：今天运行期只有本函数一处置真）。生产里
    `_memory_store_denied` 又抢在 `_get_conn()` 之前挡住鉴权入口（R230 当年 7 枚，R290 起 8 枚），于是
    "PG 还在恢复"那一刻起每一发鉴权都被拒且没有重探通路，直到有人重启进程——这一枚就是缺的那条通路。

    三条硬约束，逐条有钉（`tests/test_r230_db_ready_selfheal.py`）：
    (a) 有界：两次重探之间至少隔 `_READY_PROBE_INTERVAL_SECONDS`，且"本窗口已探过"
        由开头那枚时间戳**先落地再握手**保证，所以同一窗口里撞进来的并发登录只有一枚
        会真去建连，其余照旧直接拒。
    (b) 复用：建连走 `_connect_for_request`，也就是 R229 那套 `connect_timeout` / 退避
        / 预算；本函数自己不带任何时延参数、不睡人、不加池。
    (c) 安静：探不通就 `return False`，调用方落原来那条 ERROR、给原来那个拒答，对外
        可见结果一个字节都不变。default-deny 不放宽，内存表永远不是一条放行的路。

    代价，写清楚了才许用：
    1. 撞上门的那一发请求替全场付一次握手。最坏情况是"黑洞式失败"（每一发都跑满
       `connect_timeout` 才红）：实测 2.001 s，界是 R229 的 `_RETRY_BUDGET_SECONDS`
       = 3.0 s（慢死时预算装不下第二次尝试，所以一枚探测只吃一次 connect，拿不到第三
       次）。这条路跑在事件循环上（`app/main.py:246` 的 `async def dispatch` 直调同步
       `get_user`），这 2 s 是全场的，不是这一个用户的。
    2. 占空比由节流兜住：一个窗口只发生一枚探测（实测 200 发登录在窗口内共多花
       0.003 s，建连仍为 3 次）。快速失败（PG 容器还没起来 = connection refused，现网
       最常见）一枚探测 = 3 次尝试 + 50 ms + 100 ms 退避 = 实测 0.151 s，摊到 15 s
       窗口 = 1.00% 的事件循环；只有黑洞式失败才到 13.33%。窗口内其余请求各付
       实测 22 µs（一次单调钟比较 + 原来那条 ERROR）。
    3. 治好那一发多花一枚建连（探测一枚 + 它自己的查询一枚），此后稳态仍是"每请求
       一枚连接"；不加池 ⇒ 不新增常驻连接。
    4. `psycopg is None`（驱动缺失）直接不探：那不是抖动，重启之外没有恢复通路，
       探一次都是白付钱。开发环境同样不探——它不被这一支挡着，本单不动它的语义。
    5. 就绪判据与 import 探针同源（`_connect_for_request` + `_create_schema`），所以
       生产形态下它只读两句 SELECT（`to_regclass` + `COUNT`），零 DDL、零 commit；
       表空时与探针同形地 seed 第一枚管理员——那是探针本来就有的写点，不是本单新增。
    6. 只把 `_db_ready` 从 False 翻到 True，永不反向：本文件之外另有 7 处读者，各一枚（alerts
       / chat / catalog / profile / registry / pending_approvals / states），把它们一起翻正是本单要的效果
       效果，而翻回假是本单不该有的副作用。
    """
    global _db_ready, _last_ready_probe_at

    if psycopg is None or _db_ready or not _is_production_environment():
        return False
    now = time.monotonic()
    if (
        _last_ready_probe_at is not None
        and now - _last_ready_probe_at < _READY_PROBE_INTERVAL_SECONDS
    ):
        return False
    _last_ready_probe_at = now

    try:
        conn = _connect_for_request("production user store")
    except Exception as exc:  # noqa: BLE001 - 探不通 = 照旧拒绝，不许把错递给调用方
        logger.debug(f"[Auth] R230 重探未连上用户库，维持拒绝: {type(exc).__name__}: {exc}")
        return False

    ready = False
    try:
        _create_schema(conn)
        ready = True
    except Exception as exc:  # noqa: BLE001 - 连上了但用户表不可用，同样是拒绝
        logger.debug(f"[Auth] R230 重探连上但用户表不可用，维持拒绝: {type(exc).__name__}: {exc}")
    finally:
        try:
            conn.close()
        except Exception:  # noqa: BLE001 - 关不掉交给 GC，不影响就绪判定
            pass

    if not ready:
        return False
    _db_ready = True
    logger.info("[Auth] R230 生产用户库在启动探针失败后重新可用，鉴权不再需要重启进程")
    return True


def _memory_store_denied(operation: str) -> bool:
    """Refuse to authenticate against a process-local user table in production.

    Login is a write path (user creation, SSO sync, password change), so there is no
    read-only form of this store: two workers would disagree about who exists. Every
    caller keeps its previous default-deny behaviour when this returns True.

    R230 puts one rate-limited re-probe *ahead* of the refusal and changes nothing
    about the refusal itself. Before this, a deployment whose import-time probe blipped
    denied every login until somebody restarted the process, because the only runtime
    code able to set ``_db_ready`` sat behind this very check. When the probe fails,
    the ERROR below and the caller's default-deny answer are byte-for-byte what they
    always were: an unreachable user store still refuses, it never falls back to the
    process-local table.
    """
    if not (_is_production_environment() and _using_memory_store()):
        return False
    if _retry_readiness_probe():
        return False
    logger.error(
        f"[Auth] production user store is not durable; refused {operation} "
        "(set DATABASE_URL and run migrations)"
    )
    return True


def _raw_conn():
    if psycopg is None:
        raise RuntimeError("psycopg unavailable")
    return psycopg.connect(_PG_URL, row_factory=dict_row, **_connect_kwargs())


# `connect_timeout` 在 libpq 里是 URI 的查询参数（?connect_timeout=2），也认
# 空格式 conninfo（connect_timeout=2），两种都认下来，才谈得上"不覆盖它"。
_DSN_CONNECT_TIMEOUT = re.compile(r"(?:[?&;]|\s)connect_timeout\s*=")


def _connect_kwargs() -> dict:
    """给这枚 connect 补上 `connect_timeout`，除非 DSN 自己已经写了。

    今天这枚 connect 是没有任何超时的：解析卡住时归 OS 解析器说了算，glibc 默认能
    拖到 5s 以上还会自己叠重发。本单不加池、不改连接归属，只把"最坏情况无上限"换成
    "最坏情况有上限"，这一条比下面那枚重试更值钱。

    不覆盖 DSN 里已有的 `connect_timeout` 是有意的：`tests/conftest.py:51` 把测试 DSN
    钉成 `127.0.0.1:1` 并断言串里带着 `connect_timeout=1`，那是"探活必须快"的测试口径，
    本单不许把它改成 2s。库上真写了超时就以库上的读数为准。
    """
    if _DSN_CONNECT_TIMEOUT.search(_PG_URL or ""):
        return {}
    return {"connect_timeout": _CONNECT_TIMEOUT_SECONDS}


def _transient_connect_errors() -> tuple:
    """只有 `OperationalError` 够格重试；连这枚类都拿不到时，一律不重试。

    现网那枚 `failed to resolve host` 就是 `psycopg.OperationalError`，实测 psycopg
    3.3.5 里 `ConnectionTimeout` / `CannotConnectNow` / `TooManyConnections` 也都挂在
    它下面，所以一枚 `OperationalError` 就盖住了"服务端还没受理这条语句"的整类失败。
    `ProgrammingError`、`UniqueViolation` 这类"语句已经到达服务端"的错不在名单里：
    宁可少吸一次抖动，也不许把一条可能已经落盘的写语句重放。

    返回空元组的意思是"不重试"，不是"什么都重试"。`tests/test_auth_database.py:90`
    会把 `auth.psycopg` 换成一个 `object()`，那时代码里根本取不到异常类，必须安静地
    退回今天"失败即抛"的行为，而不是拿一个不存在的类去做 `except`。
    """
    operational = getattr(psycopg, "OperationalError", None) if psycopg is not None else None
    if isinstance(operational, type) and issubclass(operational, BaseException):
        return (operational,)
    return ()


def _connect_for_request(operation: str):
    """新建一条鉴权连接，只把"连接尚未建立"这一段失败收敛成有界重试。

    为什么是乙（有界重试）而不是甲（连接池）——先把数出来账摆平：
    `_raw_conn()` 的直接调用点全仓 **2 枚**（本文件 import 探针 `_c = _raw_conn()`
    与 `_get_conn()` 里的 `conn = _raw_conn()`），`_get_conn()` 的调用点 **7 枚**
    （verify_password / list_users / create_user / get_user / upsert_sso_user /
    delete_user / change_password）。而一发已登录请求在热路径上只走 `get_user`
    一处（`app/main.py:277`；`_authorize_queue_task` 用的是 middleware 已经塞进
    `request.state.principal` 的对象，不再查库），即"每请求 1 条新连接"。
    频率读数：run7 相 1 整窗 0 次，今晨 78 发 /queue/status 里 1 次（约 1.3%）。

    也就是说：看到的是解析器抖了一下，不是连接被用光。池能把 78 次握手压成个位数，
    但它消不掉同一个依赖——池补到 min_size、或回收一条被服务端掐死的连接时，照样
    得现场做一次 DNS + 解析，抖动那一下它一样红，只是红的次数少些。而它的代价是立刻
    落在账面上的：`app/agents/orchestrator.py:174` 已经在同进程里开了枚
    min_size=5/max_size=50 的池（findings.md:377 记的就是这笔"replicas x 50 必须小于
    max_connections"的账），本文件又被 backend / worker / mcp_server 三方各自 import，
    第二枚池意味着每个进程再多常驻 min_size 条连接，而 `deploy/docker-compose.server.yml:22`
    把 PG 上限定成 `POSTGRES_MAX_CONNECTIONS:-200`。实测 app/** 里 auth.py 之外还有 14 处
    `psycopg.connect`（其中 7 处连 `connect_timeout` 都没有），池只治得到鉴权这一棵，治不到整体连接数。

    结论：先按症状下刀（超时 + 有界重试），把池留给总控当"全仓一处连接边界"来定，
    而不是在这里偷偷加第二枚常驻池、还要为它背一层"池坏了不能把鉴权打死"的回退码。

    代价，写清楚了才许用：
    1. 抖动是拿"最坏情况更慢"换的。今天失败立刻抛；现在最坏要多掏一次退避。上界由
       `_RETRY_BUDGET_SECONDS` 与下面那句"剩下的预算装不下一次完整尝试就放手"共同兜住。
    2. 重试只发生在"连接还没建立"这一格：`_raw_conn()` 除了 connect 什么都不做，
       抛出来就意味一条语句也没递上去，所以不可能重放写。`_create_schema()` 与
       `upsert_sso_user` 的 commit 全在拿到连接之后，一次尝试都不多给。
    3. 快速失败才吃得到 3 次机会，慢死（每发都跑到超时）只吃 1 次——多等不如快失败。
       这也是为什么预算用"装得下一次完整尝试"来卡，而不是"只要还剩一秒就再试"。
    4. 退避是定死的指数（50ms -> 100ms，封顶 200ms），没加 jitter。失败同批醒来这个
       风险今天不存在（每请求一条连接，没有共享资源可争），量级上去再说。
    5. HTTP 鉴权把同步账号查询交给线程池。连接超时和退避仍受上述限制，
       避免一次数据库故障长时间占用鉴权线程。
    """
    transient = _transient_connect_errors()
    started = time.monotonic()
    for attempt in range(1, _CONNECT_ATTEMPTS + 1):
        try:
            return _raw_conn()
        except transient as exc:
            elapsed = time.monotonic() - started
            backoff = min(
                _RETRY_BACKOFF_BASE_SECONDS * (2 ** (attempt - 1)),
                _RETRY_BACKOFF_CAP_SECONDS,
            )
            fits = elapsed + backoff + _CONNECT_TIMEOUT_SECONDS <= _RETRY_BUDGET_SECONDS
            if attempt >= _CONNECT_ATTEMPTS or not fits:
                logger.warning(
                    f"[Auth] {operation} 建连失败，不再重试"
                    f"（第 {attempt}/{_CONNECT_ATTEMPTS} 次，已耗 {elapsed:.3f}s，"
                    f"预算 {_RETRY_BUDGET_SECONDS}s）: {type(exc).__name__}: {exc}"
                )
                raise
            logger.warning(
                f"[Auth] {operation} 建连失败，{backoff * 1000:.0f}ms 后重连"
                f"（第 {attempt}/{_CONNECT_ATTEMPTS} 次）: {type(exc).__name__}: {exc}"
            )
            time.sleep(backoff)
    raise RuntimeError("unreachable: _connect_for_request used up its attempts")


def _create_schema(conn):
    if _is_production_environment():
        row = conn.execute("SELECT to_regclass('public.users') AS table_name").fetchone()
        if not row or row["table_name"] is None:
            raise RuntimeError("users table is required in production; run migrations first")
        _seed_bootstrap_admin(conn)
        return

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id SERIAL PRIMARY KEY,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT (NOW() AT TIME ZONE 'Asia/Shanghai')::text
        )
        """
    )
    conn.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS department TEXT")
    conn.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS role TEXT DEFAULT 'staff'")
    conn.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS auth_version INTEGER NOT NULL DEFAULT 0")
    conn.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS must_change_password BOOLEAN NOT NULL DEFAULT FALSE")
    conn.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'active' "
                 "CONSTRAINT users_account_status CHECK (status IN ('active', 'disabled'))")
    conn.commit()
    _seed_bootstrap_admin(conn)


def _bootstrap_admin_department() -> str:
    """The department the first administrator owns, when the operator names one.

    Signing in and managing users works without a department, but a writer has to own
    one: both the dataset and the artifact registry refuse a principal with no
    department scope, so a departmentless administrator cannot upload data or produce
    a chart. Naming it here is what makes the account usable on a fresh install.
    """
    return os.getenv("AUTH_DEPARTMENT", "").strip()


def _seed_bootstrap_admin(conn) -> None:
    """Give an empty user table the administrator named in the environment.

    ``migrations/0003`` creates ``users`` with no rows, and every route that can add a
    user already requires a session, so a production deployment started against a fresh
    database had no account to sign in with and no way to create one. The seed only runs
    while the table is empty, and ``ON CONFLICT`` stops the backend, worker and scheduler
    - which each probe the database at import time - from losing a race against each
    other. A deleted operator account is therefore never resurrected.
    """
    if conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]:
        return
    username, password_hash = _bootstrap_admin_credentials()
    conn.execute(
        "INSERT INTO users (username, password_hash, role, department) "
        "VALUES (%s, %s, %s, %s) ON CONFLICT (username) DO NOTHING",
        (username, password_hash, "admin", _bootstrap_admin_department() or None),
    )
    conn.commit()
    logger.info("[Security] Initial admin account created from configured bootstrap credentials")


_db_ready = False
if psycopg is not None:
    try:
        # 这枚 import 期探针刻意不走 `_connect_for_request`：启动时还没有人在等答复，
        # 把重试放在这里只会把"PG 没起来"换成"容器多停几秒"，拖住健康检查与重启循环。
        # 探针失败只记一条 warning，请求路径不补救（`_get_conn()` 不建表）：生产建表归 migrations/0003、探针只校验 + 播种，红过之后生产侧由 R230 重探再校验，非生产侧不自愈，直到进程重启。
        # 同理，`_connect_kwargs()` 对这枚探针也有效：DSN 没写超时时，它不再能无限期挂住 import。
        _c = _raw_conn()
        _create_schema(_c)
        _c.close()
        _db_ready = True
    except Exception as exc:
        logger.warning(
            "[Auth] Postgres 探针失败：本进程改用进程内内存表管理员，请求路径不建表也不自愈；"
            "生产侧由 `_retry_readiness_probe()`（R230）重探再校验后恢复（建表归 migrations/0003），"
            f"非生产侧要到进程重启才恢复: {exc}"
        )
        _load_memory_admin()
else:
    _load_memory_admin()


def _get_conn():
    # R246：请求路径不建表。生产建表归 `migrations/0003_legacy_runtime_tables.sql`，本文件的探针只做
    # "表在不在 + 空表播种"；原先跟在连接后面的 `if not _db_ready: _create_schema(conn)` 恒不可达（要走到
    # 它必须先过下面那枚 return），已连同那行 `global _db_ready` 一并删掉，行为零变化。
    if _using_memory_store():
        return _FakeConn()
    return _connect_for_request("user store access")


def verify_password(username: str, password: str) -> bool:
    if _memory_store_denied("password verification"):
        return False
    if _using_memory_store():
        row = _MEM_USERS.get(username)
        return bool(row and bcrypt.checkpw(password.encode(), row["password_hash"].encode()))
    with _get_conn() as conn:
        row = conn.execute("SELECT password_hash FROM users WHERE username = %s", (username,)).fetchone()
    if not row:
        return False
    return bcrypt.checkpw(password.encode(), row["password_hash"].encode())


def create_token(username: str, *, user: dict | None = None) -> str:
    user = get_user(username) if user is None else user
    payload = {
        "sub": username,
        "auth_version": int((user or {}).get("auth_version") or 0),
        "iat": datetime.now(_tz),
        "exp": datetime.now(_tz) + timedelta(hours=_EXPIRE_HOURS),
    }
    return jwt.encode(payload, _jwt_secret(), algorithm="HS256")


def verify_token(token: str) -> dict | None:
    try:
        return jwt.decode(token, _jwt_secret(), algorithms=["HS256"])
    except (jwt.ExpiredSignatureError, jwt.InvalidTokenError):
        return None


def get_token_from_request(request: Request) -> str | None:
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        return auth[7:]
    return None


# R357 的真源 import——这一行停在这里不是随手挑的位置：本仓有一枚「按物理行号」记账的尺子
#（tests/test_r238_bare_connect_ratchet.py:855 断言 app/common/auth.py:301 就是那枚真
# 裸 connect 落点）：在它上方多塞一行，那枚落点就会被读成「凭空多了一枚」。
# 那枚文件不在本单写域，所以这一行停在 301 之下、与本单新增的 R356/R357 两格并排
#（口径同 app/main.py:138：中途 import 带 noqa: E402 并在旁边写下理由）。
from app.common.permissions import CREATABLE_ROLES  # noqa: E402 - 理由见上面五行

#: `list_users(denial=...)` 撞上「生产环境 + 进程内内存表」那道闸时的两种形状（R356）。
#: 用两枚具名常量而不是布尔开关：读代码的人要在场名上看见"这张脸长什么样"，而
#: `tests/test_r356_users_refusal_face.py` 里那把形状尺子按名字判"生产代码里唯一的
#: 一处调用必须选 `DENIAL_RAISES`"。默认那枚仍然把拒答读成空名册，那是 R229/R230/
#: 部署守卫三枚外来钉逐字钉住的 default-deny 读数，本单不越域去摘（见 `list_users` docstring）。
DENIAL_LEGACY_EMPTY_ROSTER = "legacy_empty_roster"
DENIAL_RAISES = "raises"
_DENIAL_SHAPES = (DENIAL_LEGACY_EMPTY_ROSTER, DENIAL_RAISES)


class UserStoreUnavailable(RuntimeError):
    """The user store refused to answer; that is not the same claim as "nobody is here".

    R356：`_memory_store_denied()` 的 docstring 自己写着"Every caller keeps its previous
    default-deny behaviour"。写侧那几张脸确实保留了——`create_user` / `upsert_sso_user` /
    `change_password` 答的是 `production_user_store_unavailable`，那是实话；而读侧把同一个
    事实翻译成 `[]`，声称的是"这家公司没有用户"。同一个事实两张脸，其中一张是假话。
    本枚异常只干一件事：让读侧也能说实话。
    """

    def __init__(self, operation: str) -> None:
        super().__init__(f"production user store refused {operation}")
        self.operation = operation


def list_users(*, denial: str = DENIAL_LEGACY_EMPTY_ROSTER) -> list[dict]:
    """读出名册；撞上「存储拒答」那一格时对外说什么，由 `denial` 决定（R356）。

    两种脸必须分开，这是本单存在的全部理由，两枚各自有钉，共用一句措辞都不许：
      · 干净的库（名册真的零行）→ 200 `{"users": []}`；
      · 生产环境 + 进程内内存表（`_memory_store_denied("user listing")` 为真）→ 路由答
        503 `storage_unavailable`，靠的就是 `denial=DENIAL_RAISES` 这一格抛出的异常。

    `denial` 的默认值为什么还是遗留那一枚（本单最该写清楚的一格，别读成"开关可以随便传"）：
    `auth.list_users()` 无参调用返回 `[]` 今天是三枚外来钉逐字钉住的读数——
    `tests/test_r229_auth_semantics.py:88`、`tests/test_deployment_guards.py:288`、
    `tests/test_r230_db_ready_selfheal.py:54`（后者 `:577` 还按 `type(result) is type([])`
    判，所以任何"看着像空的哨兵"都过不了它，那枚钉本身就在反对伪装）。摘那三枚钉等于改
    别的单写下的断言，越出本单写域，交总控落笔。本单先把对外那张脸接对，并留下尺子：
    `app/**` 里任何一处 `list_users()` 调用都必须显式选 `DENIAL_RAISES`，新长一处没选就红。

    传错形状不当成"退回旧行为"处理：直接 `ValueError`。把未知值静默读成空名册，正是本单
    要杀掉的那件事，不能靠新增它的另一种写法来收尾。
    """
    if denial not in _DENIAL_SHAPES:
        raise ValueError(f"未知的 denial 形状: {denial!r}，只认 {_DENIAL_SHAPES}")
    if _memory_store_denied("user listing"):
        if denial == DENIAL_RAISES:
            raise UserStoreUnavailable("user listing")
        return []
    if _using_memory_store():
        return [
            {"id": user["id"], "username": user["username"], "role": user["role"], "department": user["department"], "created_at": "",
             "must_change_password": bool(user.get('must_change_password')), "status": user.get('status', 'active')}
            for user in sorted(_MEM_USERS.values(), key=lambda item: item["id"])
        ]
    with _get_conn() as conn:
        rows = conn.execute("SELECT id, username, role, department, created_at, must_change_password, status FROM users ORDER BY id").fetchall()
        return [dict(r) for r in rows]


def create_user(username: str, password: str, role: str = "staff", department: str | None = None,
                *, job_role_id: str | None = None, actor=None) -> tuple[bool, str]:
    if not username or not password:
        return False, "用户名和密码不能为空"
    if len(password) < 6:
        return False, "密码至少 6 位"
    if not job_role_id and role not in CREATABLE_ROLES:  # R357：真源在 app/common/permissions.py，本处只 import
        return False, f"非法角色: {role}"

    if job_role_id and _using_memory_store():
        raise UserStoreUnavailable('job role assignment')
    if _memory_store_denied("user creation"):
        return False, "production_user_store_unavailable"
    if _using_memory_store():
        if username in _MEM_USERS:
            return False, f"用户 '{username}' 已存在"
        _MEM_USERS[username] = {
            "id": max((u["id"] for u in _MEM_USERS.values()), default=0) + 1,
            "username": username,
            "password_hash": bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode(),
            "role": role,
            "department": department or "",
        }
        return True, "创建成功"

    try:
        with _get_conn() as conn:
            hsh = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
            if job_role_id:
                from app.common import job_roles

                conn.execute('LOCK TABLE users IN SHARE ROW EXCLUSIVE MODE')
                job_roles.verify_actor(conn, actor)
                role = job_roles.role_in_connection(conn, job_role_id)['role']
                job_roles.require_department(role, department)
                conn.execute('INSERT INTO users (username, password_hash, role, department, job_role_id) '
                             'VALUES (%s, %s, %s, %s, %s)', (username, hsh, role, department, job_role_id))
                return True, '创建成功'
            conn.execute(
                "INSERT INTO users (username, password_hash, role, department) VALUES (%s, %s, %s, %s)",
                (username, hsh, role, department),
            )
            conn.commit()
            return True, "创建成功"
    except psycopg.errors.UniqueViolation:
        return False, f"用户 '{username}' 已存在"


#: R495 · 查人这句 SELECT 交出哪些列，从此是一枚**声明**，不是巧合。
#: `app/agents/contracts.py::Principal.from_user` 取的是
#: `user.get("id") or user.get("username")`，所以这枚列名声明一列一列地决定了
#: `principal.user_id` 到底属于哪套键；而会话台账（`app/storage/sessions.py`
#: 的 `SESSION_OWNER_NAMESPACE`）声明的归属键是**用户名**，全仓唯一的算式是
#: `session_owner_key()`。两边一旦各说各话，`GET /api/v1/sessions` 会对全员回
#: 200 + `[]`，所以这条对账由 `tests/test_r495_session_owner_namespace_is_declared.py`
#: 拿这里的真源现读着盯：要补 `id`，必须与台账迁移、`SESSION_OWNER_NAMESPACE` 改值
#: 同单进行，否则写腿当场抛 `SessionOwnerNamespaceError`、常驻钉当场红。
USER_LOOKUP_COLUMNS: tuple[str, ...] = ("username", "role", "department", "auth_version", "must_change_password", "status", "department_ids")
USER_LOOKUP_SQL = (
    "SELECT " + ", ".join(USER_LOOKUP_COLUMNS) + " FROM users WHERE username = %s"
)


def _project_user_row(row) -> dict | None:
    """把查人的结果收敛到 `USER_LOOKUP_COLUMNS` 声明的那几列：内存表与 PG 两支共用一把尺。

    R495 之前两支各写各的字面（PG 支交给 `dict(row)`，内存支手抄三列），于是「归属键今天
    等于用户名」纯由那句 SQL 的形状决定。现在两支都只认这一枚列名声明：库里多出一列也不会
    悄悄改掉主体的身份，要改就得改声明，而声明是要与台账命名空间对账的那一枚。
    """
    if row is None:
        return None
    record = dict(row)
    defaults = {'auth_version': 0, 'must_change_password': False, 'status': 'active', 'department_ids': []}
    return {column: record.get(column, defaults.get(column)) for column in USER_LOOKUP_COLUMNS}


def get_user(username: str) -> dict | None:
    if _memory_store_denied("user lookup"):
        return None
    if _using_memory_store():
        return _project_user_row(_MEM_USERS.get(username))
    with _get_conn() as conn:
        row = conn.execute(
            USER_LOOKUP_SQL,
            (username,),
        ).fetchone()
    return _project_user_row(row)


def upsert_sso_user(username: str, role: str = "staff", department: str | None = None) -> tuple[bool, str]:
    if not username:
        return False, "用户名不能为空"
    if role not in CREATABLE_ROLES:  # R357：与 create_user 共用同一枚真源，不是两份名单
        role = "staff"

    if _memory_store_denied("SSO user sync"):
        return False, "production_user_store_unavailable"
    if _using_memory_store():
        if username in _MEM_USERS:
            try:
                with _MEM_ACCOUNT_LOCK:
                    _guard_last_administrator(_MEM_USERS[username], role=role)
                    _MEM_USERS[username]["role"] = role
                    _MEM_USERS[username]["department"] = department or ""
            except LastAdministratorError as exc:
                return False, str(exc)
        else:
            _MEM_USERS[username] = {
                "id": max((u["id"] for u in _MEM_USERS.values()), default=0) + 1,
                "username": username,
                "password_hash": bcrypt.hashpw(secrets.token_urlsafe(24).encode(), bcrypt.gensalt()).decode(),
                "role": role,
                "department": department or "",
            }
        return True, "SSO 用户已同步"

    try:
        with _get_conn() as conn:
            conn.execute('LOCK TABLE users IN SHARE ROW EXCLUSIVE MODE')
            row = conn.execute('SELECT username, role, status, department, job_role_id FROM users WHERE username = %s',
                               (username,)).fetchone()
            if row:
                if row['job_role_id'] is None:
                    _guard_last_administrator(row, conn, role=role)
                    if row['role'] != role or (row['department'] or '') != (department or ''):
                        conn.execute('UPDATE users SET role = %s, department = %s, auth_version = auth_version + 1 '
                                     'WHERE username = %s', (role, department, username))
            else:
                placeholder = bcrypt.hashpw(secrets.token_urlsafe(24).encode(), bcrypt.gensalt()).decode()
                conn.execute(
                    "INSERT INTO users (username, password_hash, role, department) VALUES (%s, %s, %s, %s)",
                    (username, placeholder, role, department),
                )
            conn.commit()
        return True, "SSO 用户已同步"
    except Exception as exc:
        return False, f"SSO 用户同步失败: {exc}"


def delete_user(user_id: int) -> bool:
    if _memory_store_denied("user deletion"):
        return False
    if _using_memory_store():
        with _MEM_ACCOUNT_LOCK:
            for key, user in list(_MEM_USERS.items()):
                if user["id"] == user_id:
                    _guard_last_administrator(user, status='disabled')
                    _MEM_USERS.pop(key, None)
                    return True
        return False
    with _get_conn() as conn:
        conn.execute('LOCK TABLE users IN SHARE ROW EXCLUSIVE MODE')
        row = conn.execute('SELECT username, role, status FROM users WHERE id=%s', (user_id,)).fetchone()
        _guard_last_administrator(row, conn, status='disabled')
        cur = conn.execute("DELETE FROM users WHERE id = %s", (user_id,))
        conn.commit()
        return cur.rowcount > 0


def authenticate_user(username: str, password: str) -> dict | None:
    """Bind the issued credential version to the same row whose password was checked."""
    if _memory_store_denied("password verification"):
        return None
    if _using_memory_store():
        row = dict(_MEM_USERS.get(username) or {})
    else:
        with _get_conn() as conn:
            row = conn.execute("SELECT " + ', '.join(USER_LOOKUP_COLUMNS) +
                ", password_hash FROM users WHERE username=%s", (username,)).fetchone()
    if not row:
        return None
    try:
        valid = bcrypt.checkpw(password.encode(), row['password_hash'].encode())
    except ValueError:
        return None
    return _project_user_row(row) if valid else None


def token_matches_user(payload: dict, user: dict) -> bool:
    # Tokens predating the migration belong to version zero only.
    version = payload.get('auth_version', 0)
    return type(version) is int and version == int(user.get('auth_version') or 0)


def principal_current_reason(principal) -> str:
    """Fail closed while distinguishing an authorization change from a store outage."""
    storage_mode = user_storage_state().get('storage_mode')
    if storage_mode == 'memory':
        return ''  # Explicit development fallback; production refuses this mode.
    if storage_mode != 'postgres':
        return 'storage_unavailable'
    try:
        from app.agents.contracts import Principal
        if isinstance(principal, dict):
            principal = Principal.model_validate(principal)
        if not isinstance(principal, Principal) or not principal.username:
            return 'permission_denied'
    except Exception:
        return 'permission_denied'
    try:
        user = get_user(principal.username)
    except Exception:
        return 'storage_unavailable'
    if not user:
        return 'permission_denied'
    try:
        fresh = Principal.from_user(user)
        fields = ('user_id','username','roles','permissions','department','department_ids',
                  'clearance','status','auth_version','is_system')
        if fresh.status == 'active' and all(getattr(principal,k) == getattr(fresh,k) for k in fields):
            return ''
    except Exception:
        pass
    return 'permission_denied'


def principal_is_current(principal) -> bool:
    """An in-flight task may continue only with the same current authorization."""
    return not principal_current_reason(principal)


def _password_error(password: str) -> str:
    if len(password) < 6:
        return "新密码至少 6 位"
    if len(password.encode('utf-8')) > 72:
        return "密码不能超过72个UTF-8字节"
    return ''


def reset_password(username: str, new_password: str) -> tuple[bool, str]:
    error = _password_error(new_password)
    if error:
        return False, error
    if _memory_store_denied("password reset"):
        raise UserStoreUnavailable("password reset")
    hsh = bcrypt.hashpw(new_password.encode(), bcrypt.gensalt()).decode()
    if _using_memory_store():
        row = _MEM_USERS.get(username)
        if row is None:
            return False, USER_NOT_FOUND
        row.update(password_hash=hsh, must_change_password=True,
                   auth_version=int(row.get('auth_version') or 0) + 1)
    else:
        with _get_conn() as conn:
            changed = conn.execute("UPDATE users SET password_hash=%s, must_change_password=TRUE, "
                "auth_version=auth_version+1 WHERE username=%s", (hsh, username))
            if not changed.rowcount:
                return False, USER_NOT_FOUND
    return True, "密码已重置，原登录已失效"


def change_password(username: str, old_password: str, new_password: str) -> tuple[bool, str]:
    error = _password_error(new_password)
    if error:
        return False, error
    if old_password == new_password:
        return False, "新密码不能与当前密码相同"
    if _memory_store_denied("password change"):
        return False, "production_user_store_unavailable"
    if _using_memory_store():
        if not verify_password(username, old_password):
            return False, "原密码错误"
        row = _MEM_USERS[username]
        row.update(password_hash=bcrypt.hashpw(new_password.encode(), bcrypt.gensalt()).decode(),
                   must_change_password=False, auth_version=int(row.get('auth_version') or 0) + 1)
        return True, "密码已更新，请重新登录"
    with _get_conn() as conn:
        row = conn.execute("SELECT password_hash FROM users WHERE username=%s FOR UPDATE", (username,)).fetchone()
        try:
            valid = bool(row and bcrypt.checkpw(old_password.encode(), row['password_hash'].encode()))
        except ValueError:
            valid = False
        if not valid:
            return False, "原密码错误"
        hsh = bcrypt.hashpw(new_password.encode(), bcrypt.gensalt()).decode()
        conn.execute("UPDATE users SET password_hash=%s, must_change_password=FALSE, "
                     "auth_version=auth_version+1 WHERE username=%s", (hsh, username))
        conn.commit()
    return True, "密码已更新，请重新登录"


USER_NOT_FOUND = "用户不存在"


class LastAdministratorError(ValueError):
    def __init__(self):
        super().__init__('至少保留一个可用管理员，不能停用、删除或降低其角色。')


def _guard_last_administrator(row, connection=None, *, role=None, status=None):
    """Call under the account table lock, also shared by delete and role changes."""
    if not row or row.get('role') != 'admin' or row.get('status', 'active') != 'active':
        return
    if (role or row['role']) == 'admin' and (status or row.get('status', 'active')) == 'active':
        return
    if connection is None:
        others = any(user['username'] != row['username'] and user.get('role') == 'admin'
            and user.get('status', 'active') == 'active' for user in _MEM_USERS.values())
    else:
        others = connection.execute("SELECT COUNT(*) AS c FROM users WHERE role='admin' "
            "AND status='active' AND username<>%s", (row['username'],)).fetchone()['c'] > 0
    if not others:
        raise LastAdministratorError()


def update_account_status(username: str, status: str) -> dict | None:
    if status not in {'active', 'disabled'}:
        raise ValueError('账号状态无效')
    if _memory_store_denied('account status change'):
        raise UserStoreUnavailable('account status change')
    if _using_memory_store():
        with _MEM_ACCOUNT_LOCK:
            row = _MEM_USERS.get(username)
            if row is None:
                return None
            _guard_last_administrator(row, status=status)
            changed = row.get('status', 'active') != status
            if changed:
                row.update(status=status, auth_version=int(row.get('auth_version') or 0) + 1)
    else:
        with _get_conn() as conn:
            conn.execute('LOCK TABLE users IN SHARE ROW EXCLUSIVE MODE')
            row = conn.execute('SELECT username, role, status FROM users WHERE username=%s', (username,)).fetchone()
            if row is None:
                return None
            _guard_last_administrator(row, conn, status=status)
            changed = row['status'] != status
            if changed:
                conn.execute('UPDATE users SET status=%s, auth_version=auth_version+1 WHERE username=%s', (status, username))
    return {'username': username, 'account_status': status, 'changed': changed}


def update_department(username: str, department: str | None) -> tuple[bool, str]:
    """Move one account to ``department``; ``None`` clears the 归属.

    与 ``create_user`` 同一口径，两条都是现取的，不是抄来的：

    * ``department=None`` 在 PG 里落 **NULL**（``migrations/0003_legacy_runtime_tables.sql:10``
      的 ``department TEXT`` 既可空也无默认），``create_user`` 那支也写 ``data.department or
      None``（``app/api/v1/auth.py:98``）；内存表没有 NULL，落空串，两边读出来是同一件事。
    * 读侧把 NULL 与 "" 一律读成空串（``app/agents/contracts.py:38``），所以"无归属"只有
      一种表现，不需要本函数再区分。

    本函数**只按 username 定位单行**，不提供任何批量形状：R20 从测试里删掉的 ``LIKE``
    扫荡不许从生产侧长回来（``tests/test_auth.py:382`` 还钉着那一句）。
    """
    if not username:
        return False, "用户名不能为空"
    if _memory_store_denied("department change"):
        return False, "production_user_store_unavailable"
    if _using_memory_store():
        row = _MEM_USERS.get(username)
        if row is None:
            return False, USER_NOT_FOUND
        row["department"] = department or ""
        return True, "部门已更新"
    with _get_conn() as conn:
        row = conn.execute('SELECT department, role, job_role_id, department_ids FROM users WHERE username = %s FOR UPDATE',
                           (username,)).fetchone()
        if row is None:
            return False, USER_NOT_FOUND
        if row['department_ids'] and not str(department or '').strip():
            return False, '请先取消兼任部门，再清除主部门。'
        if row['job_role_id'] and row['role'] == 'manager' and not str(department or '').strip():
            return False, '部门负责人需要先分配部门。'
        cur = conn.execute('UPDATE users SET department = %s, auth_version = auth_version + %s, '
                           'department_ids = array_remove(department_ids, %s) WHERE username = %s',
                           (department, int((row['department'] or '') != (department or '')), department, username))
        conn.commit()
        if cur.rowcount == 0:
            return False, USER_NOT_FOUND
    return True, "部门已更新"


def update_role(username: str, role: str) -> tuple[bool, str]:
    """Change one account's role inside the existing four-role roster.

    There is no fifth role and no free-form permission editor. The next protected
    request reads ``users`` again (``app/main.py`` rebuilds the principal from the
    account row on every call), so a role change takes effect immediately instead of
    waiting for a token to expire.
    """
    if not username:
        return False, "用户名不能为空"
    if role not in CREATABLE_ROLES:
        return False, "invalid_role"
    if _memory_store_denied("role change"):
        return False, "production_user_store_unavailable"
    if _using_memory_store():
        with _MEM_ACCOUNT_LOCK:
            row = _MEM_USERS.get(username)
            if row is None:
                return False, USER_NOT_FOUND
            _guard_last_administrator(row, role=role)
            row["role"] = role
        return True, "角色已更新"
    with _get_conn() as conn:
        conn.execute('LOCK TABLE users IN SHARE ROW EXCLUSIVE MODE')
        row = conn.execute('SELECT username, role, status FROM users WHERE username=%s', (username,)).fetchone()
        _guard_last_administrator(row, conn, role=role)
        cur = conn.execute(
            'UPDATE users SET role = %s, auth_version = auth_version + CASE WHEN role = %s AND job_role_id IS NULL THEN 0 ELSE 1 END, '
            'job_role_id = NULL WHERE username = %s', (role, role, username),
        )
        conn.commit()
        if cur.rowcount == 0:
            return False, USER_NOT_FOUND
    return True, "角色已更新"
