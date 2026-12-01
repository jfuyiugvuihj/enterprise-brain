# -*- coding: utf-8 -*-
"""PGVector zero-row degradation preserves scope and distinguishes backend failures."""

import pytest

from app.rag import indexing
from app.rag import pg_store
from app.rag import retriever as rt
from app.rag.retriever import DocumentRetriever

DIM = 4
QUERY = [0.5] * DIM
WHERE_ADMIN = {"classification": {"$in": [1, 2, 3]}}

BODY_A = "住宿费标准是每晚500元。"
BODY_B = "年假按工龄计算。"


def _row(vector_id, *, content, filename, chunk_index, classification, department,
         distance=1.0):
    return (vector_id, content, filename, chunk_index, classification, department,
            "private", None, None, distance)


ROWS_TWO = [
    _row("a.txt_0", content=BODY_A, filename="a.txt", chunk_index=0,
         classification=2, department="研发中心"),
    _row("b.txt_1", content=BODY_B, filename="b.txt", chunk_index=1,
         classification=None, department=""),
]


class _Result:
    def __init__(self, rows=None, scalar=None):
        self._rows = list(rows or [])
        self._scalar = scalar

    def fetchall(self):
        return self._rows

    def fetchone(self):
        return self._scalar


class _PgDouble:
    """探测两条 + 读一条。尊重 LIMIT：k=0 与谓词落空都得真的交回 0 行。"""

    def __init__(self, rows=None, *, distance_function="l2"):
        configured = indexing.configured_embedding_scope()
        self.scope_row = (configured.embedding_model, int(configured.dimension),
                          distance_function)
        self.column_type = ("vector(%d)" % int(configured.dimension),)
        self.rows = ROWS_TWO if rows is None else rows
        self.statements = []
        self.commits = 0
        self.closes = 0

    def execute(self, sql, params=None):
        statement = str(sql)
        if params is not None and statement.count("%s") != len(params):
            raise AssertionError("占位符 %d 个、绑定值 %d 个：%s"
                                 % (statement.count("%s"), len(params), statement))
        self.statements.append((statement, params))
        if statement == pg_store._APPLY_HNSW_EF_SEARCH_SQL:
            # R386：读腿在排名 SQL 之前，会在同一笔事务里把 HNSW 候选宽度定一次。本假件只登记、
            # 不解读——这行该不该发、发在事务内还是事务外、值取自哪一枚真源，全部由
            # tests/test_r386_hnsw_ef_search_is_set_before_the_ranking_sql.py 钉住；在这儿再判
            # 一遍就是 R380 那族"防线只有一处"的病。
            return _Result(scalar="")
        if "vector_scope" in statement:
            return _Result(scalar=self.scope_row)
        if "pg_attribute" in statement:
            return _Result(scalar=self.column_type)
        if "ORDER BY embedding" in statement:
            matching = self._scoped_rows(self.rows, statement, params)
            return _Result(rows=matching[:params[-1]])
        if "ORDER BY vector_id OFFSET" in statement:
            corpus = [
                _row("visible", content=BODY_B, filename="leave.txt", chunk_index=0,
                     classification=1, department="hr"),
                _row("restricted", content=BODY_B, filename="private.txt", chunk_index=0,
                     classification=5, department="hr"),
            ]
            matching = self._scoped_rows(corpus, statement, params)
            return _Result(rows=[
                (*row[:6], row[8], row[6], row[7]) for row in matching[params[-1]:]
            ])
        raise AssertionError("假连接收到没准备好的语句：" + statement)

    @staticmethod
    def _scoped_rows(rows, statement, params):
        if "classification = ANY" not in statement:
            return list(rows)
        permitted = next(value for value in params if isinstance(value, list))
        return [row for row in rows if row[4] in permitted]

    def keyword_statements(self):
        return [item for item in self.statements if "ORDER BY vector_id OFFSET" in item[0]]

    def search_statements(self):
        return [item for item in self.statements if "ORDER BY embedding" in item[0]]

    def commit(self):
        self.commits += 1

    def rollback(self):
        pass

    def close(self):
        self.closes += 1


@pytest.fixture
def switched(request, monkeypatch):
    double = _PgDouble(rows=getattr(request, "param", ROWS_TWO))
    monkeypatch.setattr(pg_store, "_connect", lambda url, factory: double)
    monkeypatch.delenv(indexing.INDEX_BACKEND_ENV, raising=False)
    pg_store.reset_vector_read_diagnostics()
    pg_store.reset_vector_corpus_diagnostics()
    rt.reset_search_shape()
    instance = DocumentRetriever(activity_prior=lambda: {}, engagement_prior=lambda: {})
    monkeypatch.setattr(instance.embedding, "embed_query", lambda text: list(QUERY))
    return instance, double


def _shape():
    return rt.search_shape_diagnostics()["last"]


# ------------------------------------------------------------------ ②(a) 0 行即降级


@pytest.mark.parametrize("switched", [[]], indirect=True)
def test_zero_rows_from_the_pg_leg_degrade_instead_of_answering_empty(switched):
    """判据②(a) 正身：0 行不再是"库说没有"，而是一次带稳定码的降级。

    把 `_pgvector_hits` 里 `if not rows:` 那一支删掉，这条立刻红：交回来的会是空列表，
    而 `answered_by` 会停在 pgvector——用户拿空上下文，日志上一切正常。
    """
    retriever, _ = switched
    hits = retriever.search("年假", k=5, where=WHERE_ADMIN)

    assert [item["source"] for item in hits] == ["leave.txt"]
    assert [item["retrieval_mode"] for item in hits] == ["keyword_fallback"]
    assert hits[0]["retrieval_reason"] == rt.RETRIEVAL_REASON_PG_ZERO_ROWS
    assert retriever.last_search_mode == DocumentRetriever.MODE_KEYWORD
    assert retriever.last_search_reason == rt.RETRIEVAL_REASON_PG_ZERO_ROWS


@pytest.mark.parametrize("switched", [[]], indirect=True)
def test_the_degraded_answer_says_which_leg_it_came_from(switched):
    """判据④（R21 那条"看得见"）的延续：稳定码必须有文案，答案侧不许退化成"未记录原因"。"""
    retriever, _ = switched
    hits = retriever.search("年假", k=5, where=WHERE_ADMIN)

    notice = rt.retrieval_degradation_notice(hits)
    assert notice
    assert "未记录原因" not in notice, "新降级码忘了进 EMBEDDING_REASON_LABELS"
    assert "关键词" in notice


@pytest.mark.parametrize("switched", [[]], indirect=True)
def test_the_degradation_never_asks_the_retiring_ann(switched):
    retriever, double = switched
    hits = retriever.search("年假", k=5, where=WHERE_ADMIN)

    assert [item["source"] for item in hits] == ["leave.txt"]
    assert len(double.search_statements()) == len(double.keyword_statements()) == 1
    statement, params = double.keyword_statements()[0]
    assert "classification = ANY" in statement and params[0] == [1, 2, 3]


@pytest.mark.parametrize("switched", [[]], indirect=True)
def test_the_empty_search_and_the_empty_leg_are_two_different_readings(switched):
    """空结果口径（判据②c 第二处）逐条裁定：0 行的这一问记在关键词腿，PG 腿另记一笔 0。

    裁定写在这里，不写"应一致"：一次问只记一笔 search_shape（与 R158 同规），那一笔说的是
    "谁答了用户"＝关键词腿；"PG 腿答了几行"记在 pg_store 自己的账上。两本账分开的理由是
    它们回答两件事——一件是客户为什么没看到来源，一件是切读合闸后有没有静默退回。
    """
    retriever, _ = switched
    hits = retriever.search("年假", k=5, where=WHERE_ADMIN)

    reading = _shape()
    assert reading["answered_by"] == rt.RETRIEVAL_SERVER_KEYWORD_STORE
    assert reading["leg"] == DocumentRetriever.MODE_KEYWORD
    assert reading["degradation_reason"] == rt.RETRIEVAL_REASON_PG_ZERO_ROWS
    assert reading["outcome"] == rt.RETRIEVAL_OUTCOME_ANSWERED
    assert reading["rows_returned"] == len(hits) == reading["hits_built"]
    leg = pg_store.vector_read_diagnostics()
    assert leg["answered"] == 1 and leg["rows"] == 0
    assert leg["last_bypass"] is None, "0 行是答复，不是拒答：不许把两件事记成同一枚码"


def test_a_pg_leg_that_answers_rows_is_not_a_degradation(switched):
    """反向半句：答出行时腿标注仍是 semantic、retrieval_reason 仍是空串——换引擎不是降级。"""
    retriever, double = switched
    hits = retriever.search("住宿费", k=5, where=WHERE_ADMIN)

    assert hits and all(item["retrieval_mode"] == "semantic" for item in hits)
    assert all(item["retrieval_reason"] == "" for item in hits)
    assert _shape()["answered_by"] == rt.RETRIEVAL_SERVER_PGVECTOR
    assert len(double.search_statements()) == 1 and not double.keyword_statements()


@pytest.mark.parametrize("switched", [[]], indirect=True)
def test_k_zero_still_invents_no_hits(switched):
    """k=0 与真库答 0 行不能长成同一张脸，但两者都不许多给命中。"""
    retriever, double = switched
    hits = retriever.search("年假", k=0, where=WHERE_ADMIN)

    assert hits == []
    assert _shape()["outcome"] == rt.RETRIEVAL_OUTCOME_ZERO_ROWS
    assert _shape()["degradation_reason"] == rt.RETRIEVAL_REASON_PG_ZERO_ROWS
    assert not double.keyword_statements()


def test_a_refused_pg_leg_does_not_degrade_to_a_keyword_scan(switched, monkeypatch):
    retriever, double = switched

    def refuse(url, factory):
        raise pg_store.VectorReadRejectedError("database unavailable",
                                               reason=pg_store.REASON_VECTOR_READ_FAILED)

    monkeypatch.setattr(pg_store, "_connect", refuse)

    with pytest.raises(pg_store.VectorReadRejectedError):
        retriever.search("住宿费", k=5, where=WHERE_ADMIN)

    assert double.keyword_statements() == []
    assert _shape()["outcome"] == rt.RETRIEVAL_OUTCOME_STORE_FAILED
    assert _shape()["answered_by"] == rt.RETRIEVAL_SERVER_PGVECTOR
    assert pg_store.vector_read_diagnostics()["last_bypass"]["reason"] == pg_store.REASON_VECTOR_READ_FAILED


def test_default_queries_pgvector_without_an_explicit_switch(switched):
    retriever, double = switched

    hits = retriever.search("住宿费", k=5, where=WHERE_ADMIN)

    assert [hit["source"] for hit in hits] == ["a.txt"]
    assert _shape()["answered_by"] == rt.RETRIEVAL_SERVER_PGVECTOR
    assert len(double.search_statements()) == 1


@pytest.mark.parametrize("old_backend", ["chroma", "pg_vetcor"])
def test_invalid_backend_refuses_before_querying_the_store(switched, monkeypatch, old_backend):
    retriever, double = switched
    monkeypatch.setenv(indexing.INDEX_BACKEND_ENV, old_backend)

    with pytest.raises(ValueError, match="pgvector"):
        retriever.search("住宿费", k=5, where=WHERE_ADMIN)

    assert double.statements == []
