# -*- coding: utf-8 -*-
"""Check production PGVector authorization with metadata-only, read-only probes.

Use account roles and labelled scope from the current catalogue. Keep the result
unverified when there is no selectable material; cross-scope hits fail the test.
"""
from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "r387_label_lineage.py"
CONTAINER = "enterprise-brain-postgres-1"
DATABASE = "enterprise_brain"

#: 现读的三格账。列序与下方解析一一对应，改 SQL 必须同改解析。
CENSUS_SQL = """
SET default_transaction_read_only = on;
BEGIN;
SELECT count(*),
       count(*) FILTER (WHERE btrim(coalesce(department, '')) <> ''),
       count(*) FILTER (WHERE coalesce(classification, 1) <> 1),
       count(DISTINCT filename),
       coalesce(string_agg(DISTINCT nullif(btrim(department), ''), ','), ''),
       coalesce(string_agg(DISTINCT classification::text, ','), '')
FROM chunk_vectors;
SELECT count(*),
       count(*) FILTER (WHERE btrim(coalesce(metadata ->> 'department', '')) <> '')
FROM chunks;
SELECT count(*),
       count(*) FILTER (WHERE btrim(coalesce(department, '')) <> ''),
       coalesce(string_agg(DISTINCT nullif(btrim(department), ''), ','), '')
FROM users;
COMMIT;
"""


def _load_tool():
    spec = importlib.util.spec_from_file_location("r387_label_lineage", SCRIPT)
    assert spec and spec.loader, f"无法加载量具：{SCRIPT}"
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


TOOL = _load_tool()


def container_running() -> bool:
    if shutil.which("docker") is None:
        return False
    probe = subprocess.run(
        ["docker", "inspect", "-f", "{{.State.Running}}", CONTAINER],
        capture_output=True, text=True, timeout=30,
    )
    return probe.returncode == 0 and probe.stdout.strip().lower() == "true"


def read_census() -> dict:
    """跑那三条 SELECT，按行序还原成账。任何一步不如预期就 raise，不返回半个猜测。"""
    run = subprocess.run(
        ["docker", "exec", "-i", CONTAINER, "psql", "-U", DATABASE, "-d", DATABASE,
         "-v", "ON_ERROR_STOP=1", "--no-psqlrc", "-tA", "-F", "~", "-f", "-"],
        input=CENSUS_SQL.encode("utf-8"), capture_output=True, timeout=120,
    )
    if run.returncode != 0:
        raise RuntimeError("只读读数失败：" + run.stderr.decode("utf-8", "replace")[:400])
    #: -tA 仍会把 SET / BEGIN / COMMIT 的命令标签打在行里，所以只认带分隔符的那几行。
    rows = [line.split("~") for line in run.stdout.decode("utf-8").splitlines()
            if "~" in line]
    if len(rows) != 3:
        raise RuntimeError(f"只读读数只拿回 {len(rows)} 行，预期 3 行；SQL 或 psql 版本变了")
    vector, chunk_leg, accounts = rows
    return {
        "chunk_vectors_rows": int(vector[0]),
        "chunk_vectors_labelled": int(vector[1]),
        "chunk_vectors_nondefault_classification": int(vector[2]),
        "chunk_vectors_files": int(vector[3]),
        "chunk_vector_departments": tuple(value for value in vector[4].split(",") if value),
        "chunk_vector_classifications": tuple(value for value in vector[5].split(",") if value),
        "chunks_rows": int(chunk_leg[0]),
        "chunks_labelled": int(chunk_leg[1]),
        "users_rows": int(accounts[0]),
        "users_with_department": int(accounts[1]),
        "user_departments": tuple(value for value in accounts[2].split(",") if value),
    }


def _read_probe_rows(statement: str) -> list:
    """Return JSON rows from a bounded read-only probe without logging stored labels."""
    run = subprocess.run(
        ["docker", "exec", "-i", CONTAINER, "psql", "-U", DATABASE, "-d", DATABASE,
         "--no-psqlrc", "-qAt", "-v", "ON_ERROR_STOP=1", "-f", "-"],
        input=("BEGIN READ ONLY; SET LOCAL statement_timeout = '15s';\n" + statement + "\nROLLBACK;").encode("utf-8"),
        capture_output=True, timeout=25,
    )
    if run.returncode:
        raise RuntimeError("PGVector 权限只读探针执行失败")
    return [json.loads(line) for line in run.stdout.decode("utf-8").splitlines() if line.strip()]


def production_available() -> bool:
    if not container_running():
        return False
    try:
        read_census()
    except Exception:
        return False
    return True


LIVE = production_available()
UNAVAILABLE = "未验：本机读不到生产库（容器不在位或 psql 拒连），本件不假装绿"

pytestmark = pytest.mark.skipif(not SCRIPT.is_file(), reason="量具不在位，本件无从判定")


@pytest.fixture(scope="module")
def census() -> dict:
    if not LIVE:
        pytest.skip(UNAVAILABLE)
    return read_census()


@pytest.fixture(scope="module")
def production_arm(census: dict):
    """Read metadata-only top-k using scopes backed by active account roles and departments."""
    if not LIVE:
        pytest.skip(UNAVAILABLE)
    from psycopg.sql import Literal

    from app.agents.contracts import Principal
    from app.rag.filters import resolve_document_retrieval_scope
    from app.rag.pg_store import sql_scope_filter

    cohorts = _read_probe_rows("""
        SELECT json_build_array(u.role, u.department)
        FROM users u
        WHERE u.status = 'active' AND u.role IN ('staff', 'manager')
          AND NULLIF(btrim(u.department), '') IS NOT NULL
        GROUP BY u.role, u.department
        ORDER BY EXISTS(SELECT 1 FROM chunk_vectors v WHERE v.department = u.department) DESC,
                 u.role, u.department
        LIMIT 8;
    """)
    recalled = breaches = 0
    for role, department in cohorts:
        principal = Principal.from_user({"username": "scope-probe", "role": role, "department": department})
        scope = resolve_document_retrieval_scope(principal)
        predicate, parameters = sql_scope_filter(scope.filters)
        clause = predicate % tuple(Literal(value).as_string() for value in parameters)
        rows = _read_probe_rows(f"""
            SELECT row_to_json(hit) FROM (
                SELECT department, classification, visibility FROM chunk_vectors WHERE {clause}
                ORDER BY embedding <-> (
                    SELECT embedding FROM chunk_vectors
                    WHERE NULLIF(btrim(department), '') IS NOT NULL ORDER BY vector_id LIMIT 1
                ) LIMIT 12
            ) AS hit;
            SELECT count(*) FROM chunk_vectors WHERE NOT COALESCE(({clause}), false);
        """)
        hits, outside = rows[:-1], rows[-1]
        recalled += len(hits) if outside else 0
        breaches += sum(not scope.allows(hit) for hit in hits)
    return TOOL.ArmReading(
        name="production-department-leg",
        principal_departments=tuple(sorted({department for _, department in cohorts})),
        principal_clearance=3,
        corpus_labelled_chunks=census["chunk_vectors_labelled"],
        corpus_departments=census["chunk_vector_departments"],
        corpus_classifications=census["chunk_vector_classifications"],
        recalled=recalled,
        breaches=breaches,
    )


def test_acceptance_c_department_leg_passes_on_production(census: dict, production_arm) -> None:
    """The metadata-only PostgreSQL probe must return permitted hits with excluded rows in the corpus."""
    verdict = TOOL.classify_arm(production_arm)
    if verdict["verdict"] == TOOL.UNVERIFIED:
        pytest.skip("现有账号或语料不足以验证部门和密级隔离：" + verdict["reason"])
    assert verdict["verdict"] == TOOL.VERIFIED, (
        "验收 C 的部门腿判词是 " + str(verdict["verdict"]) + "，原因：" + str(verdict["reason"])
        + "。现读：" + str(census["chunk_vectors_labelled"]) + "/"
        + str(census["chunk_vectors_rows"]) + " 枚带非空部门、"
        + str(len(census["chunk_vector_departments"])) + " 枚不同部门、"
        + str(len(census["chunk_vector_classifications"])) + " 档密级、"
        + str(census["users_with_department"]) + "/" + str(census["users_rows"])
        + " 枚账号有部门。")


def test_the_blocker_is_recorded_and_moves_with_the_data(census: dict, production_arm) -> None:
    """把今天的堵点登记下来：它一挪开（标签回填），这条钉就红，逼人来改判据而不是悄悄放行。"""
    verdict = TOOL.classify_arm(production_arm)
    if census["chunk_vectors_labelled"] == 0:
        assert verdict["reason"] == TOOL.REASON_NO_LABELLED_CHUNK, verdict
    else:
        assert verdict["reason"] != TOOL.REASON_NO_LABELLED_CHUNK, (
            "标签已经非空，判词却仍说空集：量具或读数坏了一处")


# ---------------------------------------------------------------------- 两本账对照

def test_the_two_vector_ledgers_are_empty_together(census: dict) -> None:
    """`chunk_vectors`（镜像）与 `chunks`（发布账）必须一致地空。

    两本账一致地空 ⇒ 病灶在派生上游（第 2/4 跳），不在镜像复制那一跳（第 11 跳）。
    若哪天只有镜像空、发布账不空，第 11 跳的复制口径就真的坏了，这条钉当场红。
    """
    assert census["chunk_vectors_rows"] == census["chunks_rows"], (
        f"两本账枚数不等：chunk_vectors={census['chunk_vectors_rows']} chunks={census['chunks_rows']}，"
        "本件的对照前提（同一批 chunk）已不成立")
    assert census["chunk_vectors_labelled"] == census["chunks_labelled"], (
        f"非空枚数不等：chunk_vectors={census['chunk_vectors_labelled']} "
        f"chunks={census['chunks_labelled']} —— 镜像与发布账对部门的口径分叉了")


def test_the_account_side_is_the_only_source_and_it_is_thin(census: dict) -> None:
    """量一句「主体侧有料吗」：账号里有部门的枚数，就是文档部门唯一可能的来源。

    这条读数同时是判据③ 的代价表依据 —— 它决定了"回填"到底是改配置还是改数据。
    """
    assert census["users_rows"] > 0, "users 表读不出行，本件无从判定"
    rate = census["users_with_department"] / census["users_rows"]
    print(f"[R387] 账号侧有部门的比例 = {census['users_with_department']}/{census['users_rows']} = {rate:.2f}")
    if rate == 0:
        pytest.fail("账号侧一枚部门都没有：文档部门的唯一入口本身就是空的，判据② 的"
                    "「源头就没有」这一桶要重量")


# ---------------------------------------------------------------------- 报数钉

def test_production_label_rate_is_reported(census: dict) -> None:
    """常驻报数：谁跑本件都能看到那三个数，不用再去翻容器。"""
    total = census["chunk_vectors_rows"]
    rate = (census["chunk_vectors_labelled"] / total) if total else 0.0
    print(
        "[R387 生产标签非空率] chunk_vectors labelled="
        f"{census['chunk_vectors_labelled']}/{total} = {rate:.4f} | "
        f"departments={list(census['chunk_vector_departments']) or '<ALL EMPTY>'} | "
        f"classifications={list(census['chunk_vector_classifications'])} | "
        f"nondefault_classification={census['chunk_vectors_nondefault_classification']} | "
        f"files={census['chunk_vectors_files']} | "
        f"publishing_ledger_labelled={census['chunks_labelled']}/{census['chunks_rows']} | "
        f"accounts_with_department={census['users_with_department']}/{census['users_rows']}"
    )
    assert total, "chunk_vectors 读出行数为 0：这不是「标签为空」，这是库没连对"
    if not LIVE:
        pytest.skip(UNAVAILABLE)
