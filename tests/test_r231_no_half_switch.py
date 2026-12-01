"""R231 判据③：三处读同一份解析 —— 「env 让读路径走 pgvector、版本台账还写着 chroma」这一格堵死。

R59b 把 `INDEX_BACKEND` 从"只是个标签"升成"决定谁答语义检索的开关"，同时留下了两处**裸读**
这枚常量的地方：`PublicationOutcome.as_dict()` 的 `"backend"`（交回给调用方的台账出料）与
`IndexPublisher.publish()` 喂给 `IndexRegistry.create_version()` 的那一枚（落进版本记录的
backend 列）。只给 `read_backend()` 加 env 钩子，就会造出半切换态：读路径已经换引擎，台账
还在盖旧引擎的名字 —— 而那正是召回对照最省事的假读数形状。

所以本件对每一枚输入形状同时读四个数：

1. `read_backend()` —— 读路径的答复；
2. `outcome.as_dict()["backend"]` —— 台账出料（原 `:1076` 那处）；
3. `registry.current(...).backend` —— `create_version` 真正落账的值（原 `:1592` 那处）；
4. 盘上那份 index-versions.json 里的 backend —— 3 的持久化证据，不是内存里的自我确认。

再加一枚 AST 棘轮：`app/rag/indexing.py` 里除了 `read_backend` 自己，谁都不许再裸读那枚常量。

全程不连库、不打模型：发布走 `IndexPublisher(registry, store=None)`，与 R22 那批件同一条路，
镜像那一腿本来就降级为 warning，台账仍然照写。
"""

import ast
import json
from pathlib import Path

import pytest

from app.rag import indexing

REPO_ROOT = Path(__file__).resolve().parents[1]
INDEXING_SOURCE = REPO_ROOT / "app" / "rag" / "indexing.py"

#: (环境值, 历史常量, 预期引擎)。预期引擎为空表示拒绝配置。
SHAPES = [
    (None, None, "pgvector"),
    ("pgvector", None, "pgvector"),
    (None, "chroma", "pgvector"),
    ("pgvector", "chroma", "pgvector"),
    ("chroma", "pgvector", None),
    (" PGVECTOR ", None, "pgvector"),
    ("", None, "pgvector"),
    ("", "chroma", "pgvector"),
    ("pg_vetcor", None, None),
    ("pg_vetcor", "pgvector", None),
    ("pgvector", "pg_vetcor", "pgvector"),
]


def _configure(monkeypatch, env, constant):
    if env is None:
        monkeypatch.delenv(indexing.INDEX_BACKEND_ENV, raising=False)
    else:
        monkeypatch.setenv(indexing.INDEX_BACKEND_ENV, env)
    monkeypatch.setattr(
        indexing, "INDEX_BACKEND",
        indexing.INDEX_BACKEND_DEFAULT if constant is None else constant)



def _publish(metadata_path):
    registry = indexing.IndexRegistry(metadata_path)
    outcome = indexing.IndexPublisher(registry, store=None).publish(
        indexing.DocumentIndexPublication(
            filename="policy.txt", version=1, chunks=("一段正文",)))
    return registry, outcome


def _four_readings(metadata_path):
    switch = indexing.read_backend()
    registry, outcome = _publish(metadata_path)
    record = registry.current(outcome.index_id).backend
    sidecar = json.loads(metadata_path.read_text(encoding="utf-8"))

    return {
        "switch": switch,
        "as_dict": outcome.as_dict()["backend"],
        "create_version": record,
        "sidecar": [row["backend"] for row in sidecar["versions"]],
        "enabled": indexing.pgvector_reads_enabled(),
    }


# ------------------------------------------------------------------ 同值性本体


@pytest.mark.parametrize("env,constant,expected", SHAPES)
def test_the_ledger_and_the_read_path_cannot_be_set_apart(monkeypatch, tmp_path,
                                                          env, constant, expected):
    """判据③的正身：任何输入下四个读数同源，且 `pgvector_reads_enabled()` 跟着一起动。

    把 `as_dict` 或 `create_version` 任一处改回裸常量：带 env 的那几格立刻红（"读路径已
    切、台账仍写旧引擎"就是它要抓的东西）；把优先级反过来：不一致那两格红。
    """
    _configure(monkeypatch, env, constant)
    metadata = tmp_path / "index-versions.json"
    if expected is None:
        with pytest.raises(ValueError, match="请配置 pgvector"):
            indexing.read_backend()
        with pytest.raises(indexing.IndexPublicationError) as exc:
            _publish(metadata)
        assert isinstance(exc.value.__cause__, ValueError)
        assert not metadata.exists()
        return

    readings = _four_readings(metadata)

    assert readings["switch"] == expected
    assert readings["as_dict"] == expected, "台账出料与读路径不同源"
    assert readings["create_version"] == expected, "create_version 落的账与读路径不同源"
    assert readings["sidecar"] == [expected], "写进盘上的版本记录与读路径不同源"
    assert readings["enabled"] is (expected == indexing.PGVECTOR_BACKEND)


@pytest.mark.parametrize("env,constant,expected", SHAPES)
def test_the_published_record_survives_a_reload_with_the_same_backend(
        monkeypatch, tmp_path, env, constant, expected):
    """账要同值得跨进程成立：另开一枚 registry 重读盘上那份，backend 不许在重读时改写。

    这条防的是另一类半切换 —— 落账时写对了，读台账时又按"当前开关"现算一遍，于是历史
    记录会跟着开关一起变色。盘上那一行是当时的事实，`as_dict()` 才是现在的事实。
    """
    metadata = tmp_path / "index-versions.json"
    _configure(monkeypatch, None, None)
    _publish(metadata)
    _configure(monkeypatch, env, constant)

    reopened = indexing.IndexRegistry(metadata)

    assert [row.backend for row in reopened._versions.values()] == ["pgvector"]
    assert reopened.current(indexing.document_index_id("policy.txt")).backend == "pgvector"


# ------------------------------------------------------------------ AST 棘轮


class _BackendReader(ast.NodeVisitor):
    """记下每个作用域里对裸 `INDEX_BACKEND` 的读，以及对 `read_backend()` 的调用。"""

    def __init__(self):
        self.stack = []
        self.raw_reads = []
        self.resolver_calls = {}

    def _enter(self, node):
        self.stack.append(node.name)
        self.generic_visit(node)
        self.stack.pop()

    visit_FunctionDef = _enter
    visit_AsyncFunctionDef = _enter
    visit_ClassDef = _enter

    def visit_Name(self, node):
        if node.id == "INDEX_BACKEND" and isinstance(node.ctx, ast.Load):
            self.raw_reads.append(tuple(self.stack))

    def visit_Call(self, node):
        called = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
        if called == "read_backend":
            self.resolver_calls.setdefault(tuple(self.stack), 0)
            self.resolver_calls[tuple(self.stack)] += 1
        self.generic_visit(node)


def _scan():
    visitor = _BackendReader()
    visitor.visit(ast.parse(INDEXING_SOURCE.read_text(encoding="utf-8")))
    return visitor


def test_only_the_resolver_reads_the_bare_constant():
    """`app/rag/indexing.py` 里裸读 `INDEX_BACKEND` 的作用域必须只剩 `read_backend` 一枚。

    这是判据③的"永远"那一半：同值性用例证今日，这枚棘轮证明天 —— 谁再往任何地方写
    `INDEX_BACKEND` 当读点，这条当场红，而不是等到某次排窗才发现台账在骗人。
    它也防"钩子被整个摘掉"：钩子一没，`read_backend` 里就没有读了，集合变空照样红。
    """
    scopes = {name[-1] if name else "<module>" for name in _scan().raw_reads}

    assert not scopes, sorted(scopes)


def test_the_two_ledger_sites_ask_the_resolver():
    """两处台账读点必须**真的在调用** `read_backend()`，而不是被删成字面量后蒙过上一条。"""
    calls = _scan().resolver_calls
    holders = {name[-1] for name, count in calls.items() if count}

    assert {"as_dict", "publish"} <= holders, sorted(holders)


# ------------------------------------------------- R231 记下的那一格：R236 已按交回单改掉


def test_the_hot_index_scope_key_follows_the_resolver_not_the_constant(monkeypatch):
    """R231 钉"现状"、R236 改成钉"应该"：热集首轴必须与 `read_backend()` 同源。

    R231 交回单记下一处分歧（写域禁改 `app/rag/hot_index.py`）：`current_scope_key()` 的首轴
    裸读常量 `INDEX_BACKEND`（app/rag/hot_index.py:675、:678），而 env 钩子只长在
    `read_backend()` 上，两者可以不同值 —— env=pgvector 时读路径答 pgvector、热集键仍写
    chroma。R236 按总控**预授权**把那枚断言翻成修完的真值（首轴 == `read_backend()`），
    输入形状一字未动：还是 env=pgvector + 常量=默认这对最容易分裂的组合。

    它防的两件事都还在：谁把首轴改回裸常量，这格红；`read_backend()` 被摘掉 env 钩子，
    上一行那枚形状断言红。今天热集在切读态下仍整层让路（`retriever._hot_hits` 在
    app/rag/retriever.py:1129 直接 return None），所以这格改的是"将来重新服务时不许带旧引擎名"。
    """
    from app.rag import hot_index

    monkeypatch.setenv(indexing.INDEX_BACKEND_ENV, "pgvector")
    monkeypatch.setattr(indexing, "INDEX_BACKEND", indexing.INDEX_BACKEND_DEFAULT)

    assert indexing.read_backend() == "pgvector"
    assert hot_index.current_scope_key()[0] == indexing.read_backend() == "pgvector"
