# -*- coding: utf-8 -*-
"""在实际子进程中回放 PGVector 候选，验证检索宽度、排名先验和诊断。

子进程从环境读取 INDEX_BACKEND。只在网络边界重放已采集的 ANN 候选，并用固定向量
替代模型调用。命中字段、排序和诊断来自产品代码。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest

from test_r525_displacement_on_real_ranks import REAL_WINDOWS, single_carrier_index
from test_r525_real_store_readings import REPO_ROOT, LEG_WIDTHS, signal_on

DRIVER = r'''
import json
import os
import sys

REPO, INPUT, OUTPUT = sys.argv[1:]
sys.path.insert(0, REPO)

from app.rag import indexing, pg_store
from app.rag import retriever as rt
from app.rag.retriever import DocumentRetriever

payload = json.loads(open(INPUT, encoding="utf-8").read())
observed = {"env_index_backend": os.environ.get("INDEX_BACKEND"),
            "read_backend": indexing.read_backend(),
            "pgvector_reads_enabled": indexing.pgvector_reads_enabled()}


class StubEmbedding:
    """常量向量：本单不许打模型，而这一格要验的是名次接线，不是向量算术。"""

    def embed_query(self, text):
        return [0.5] * rt.EMBEDDING_DIM


read_topk_calls = []
corpus_reads = []
_current_rows = []


def replayed_read_topk(**kwargs):
    """顶替那一枚网络出口：交回量具在真库上真跑过的那份 ANN 名次（逐行原样）。"""
    read_topk_calls.append({"k": int(kwargs["k"]), "where": kwargs.get("where")})
    return [dict(row) for row in _current_rows[: int(kwargs["k"])]]


pg_store.read_topk = replayed_read_topk


def unexpected_corpus_read(self, *args, **kwargs):
    corpus_reads.append(True)
    raise AssertionError("语义查询已有候选时，不应扫描关键词语料")


pg_store.PgVectorCollection.get = unexpected_corpus_read


def make_retriever(priors):
    instance = DocumentRetriever(activity_prior=lambda: dict(priors), engagement_prior=lambda: {})
    assert isinstance(instance.collection, pg_store.PgVectorCollection)
    instance.embedding = StubEmbedding()
    return instance


results = {}
for position, width in enumerate(payload["widths"], start=1):
    case = payload["cases"][str(position)]
    _current_rows = case["rows"]
    read_topk_calls.clear()
    corpus_reads.clear()
    instance = make_retriever(case["priors"])
    pg_store.reset_vector_read_diagnostics()
    rt.reset_search_shape()
    hits = instance.search(case["query"], k=int(width))
    last = rt.search_shape_diagnostics()["last"] or {}
    results[str(width)] = {
        "order": [hit["source"] for hit in hits],
        "chunk_indexes": [hit["chunk_index"] for hit in hits],
        "answered_by": last.get("answered_by"),
        "leg": last.get("leg"),
        "rows_returned": last.get("rows_returned"),
        "read_diagnostics": pg_store.vector_read_diagnostics(),
        "read_topk_calls": list(read_topk_calls),
        "corpus_reads": list(corpus_reads),
        "moves": [(hit["source"], hit["chunk_index"],
                   (hit.get("activity_prior") or {}).get("places_moved", 0)) for hit in hits],
    }

open(OUTPUT, "w", encoding="utf-8", newline="\n").write(
    json.dumps({"env": observed, "widths": results}, ensure_ascii=False))
'''


@pytest.fixture(scope="module")
def pgvector_leg_run(tmp_path_factory):
    """跑一趟子进程：三档腿宽共用同一份真库名次与同一枚环境开关。"""
    work = tmp_path_factory.mktemp("r525-pg-leg")
    cases = {}
    expectations = {}
    for position, width in enumerate(LEG_WIDTHS, start=1):
        rows = REAL_WINDOWS[width]
        index = single_carrier_index(rows)
        cases[str(position)] = {"rows": rows, "priors": signal_on(rows, index),
                                "query": "季度营收",
                                "target": [rows[index]["filename"], rows[index]["chunk_index"]]}
        expectations[width] = (index, cases[str(position)]["target"], position)

    input_path = work / "input.json"
    output_path = work / "output.json"
    driver_path = work / "driver.py"
    input_path.write_text(json.dumps({"widths": list(LEG_WIDTHS), "cases": cases},
                                     ensure_ascii=False), encoding="utf-8", newline="\n")
    driver_path.write_text(DRIVER, encoding="utf-8", newline="\n")
    env = {**os.environ, "INDEX_BACKEND": "pgvector", "PYTHONDONTWRITEBYTECODE": "1"}
    env.pop("RAG_ACTIVITY_PRIOR", None)
    proc = subprocess.run([sys.executable, str(driver_path), str(REPO_ROOT), str(input_path),
                           str(output_path)], capture_output=True, text=True,
                          encoding="utf-8", env=env, timeout=600)
    assert proc.returncode == 0, (proc.stdout[-800:], proc.stderr[-1500:])
    assert output_path.exists(), "子进程没交回产物"
    reading = json.loads(output_path.read_text(encoding="utf-8"))
    return reading, expectations


# ==================== 环境那一跳 ====================

def test_the_subprocess_really_read_the_switch_from_its_environment(pgvector_leg_run):
    """🔴 这一跳必须是环境给的：driver 里对 ``INDEX_BACKEND`` 一个 setattr 都没有。"""
    reading, _ = pgvector_leg_run
    env = reading["env"]
    assert env["env_index_backend"] == "pgvector", env
    assert env["read_backend"] == "pgvector", env
    assert env["pgvector_reads_enabled"] is True, env


# ==================== PGVector 语义查询 ====================

@pytest.mark.parametrize("width", LEG_WIDTHS)
def test_the_pgvector_leg_answers_and_chroma_is_never_asked(pgvector_leg_run, width):
    """PGVector 一次回答全部候选，语义命中不触发同库关键词扫描。"""
    reading, _ = pgvector_leg_run
    leg = reading["widths"][str(width)]
    assert leg["answered_by"] == "pgvector", leg
    assert leg["leg"] == "semantic", "换引擎不是降级：腿名必须仍是 semantic"
    assert leg["rows_returned"] == width, leg
    assert leg["read_diagnostics"]["answered"] == 1, leg["read_diagnostics"]
    assert leg["read_topk_calls"] == [{"k": width, "where": None}], leg["read_topk_calls"]
    assert leg["corpus_reads"] == [], leg["corpus_reads"]


# ==================== 先验在这一支上仍然生效 ====================

@pytest.mark.parametrize("width", LEG_WIDTHS)
def test_the_prior_still_moves_ranks_on_the_pgvector_leg(pgvector_leg_run, width):
    """先验把指定候选升一名，位移与最终排名一致，候选集保持不变。"""
    reading, expectations = pgvector_leg_run
    leg = reading["widths"][str(width)]
    index, (target_filename, target_chunk), _ = expectations[width]
    assert leg["order"][index - 1] == target_filename, (width, leg["order"])
    assert leg["chunk_indexes"][index - 1] == target_chunk, (width, leg["chunk_indexes"])
    moved = [(name, chunk, move) for name, chunk, move in leg["moves"] if move]
    assert moved and all(abs(move) == 1 for _, _, move in moved), (width, moved)
    promoted = [row for row in moved if row[2] == 1]
    assert len(promoted) == 1 and promoted[0][0] == target_filename, (width, moved)
    assert sorted(zip(leg["order"], leg["chunk_indexes"])) == sorted(
        (row["filename"], row["chunk_index"]) for row in REAL_WINDOWS[width]), (
        "切读不许多一枚候选或少一枚")
