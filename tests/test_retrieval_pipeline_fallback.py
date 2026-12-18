import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock


def test_report_import_does_not_load_document_indexing_or_reranking(tmp_path):
    result = subprocess.run(
        [sys.executable, "-c", """
import sys
from app.api.v1 import chat
from app.rag import retrieval_pipeline

assert 'langchain_text_splitters' not in sys.modules, 'document splitter loaded before indexing'
assert 'sentence_transformers' not in sys.modules, 'reranker package loaded before reranking'
reranker = retrieval_pipeline.CrossEncoderReranker(model_path='missing-local-model')
docs = [{'content': '制度一'}, {'content': '制度二'}]
assert reranker.rerank('制度', docs, top_k=1) == docs[:1]
assert 'sentence_transformers' not in sys.modules, 'offline fallback loaded the reranker package'
"""],
        cwd=Path(__file__).resolve().parents[1],
        env={**os.environ, "DOCUMENTS_DIR": str(tmp_path), "RERANKER_ALLOW_DOWNLOAD": "0",
             "PYTHON_DOTENV_DISABLED": "1"},
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=45,
    )
    assert result.returncode == 0, result.stderr


def test_cross_encoder_missing_does_not_break_pipeline_preload(monkeypatch, tmp_path):
    from app.rag import retrieval_pipeline

    monkeypatch.setattr(retrieval_pipeline, "_cross_encoder_class", lambda: None)
    monkeypatch.setenv("RERANKER_MODEL_DIR", str(tmp_path))

    reranker = retrieval_pipeline.CrossEncoderReranker()
    reranker._load_model()

    assert reranker._model is None
    assert reranker.unavailable_reason == "sentence_transformers_not_installed"
    assert reranker.rerank("查询制度", [{"content": "制度一"}, {"content": "制度二"}], top_k=1) == [
        {"content": "制度一"},
    ]

    pipeline = retrieval_pipeline.RetrievalPipeline()
    monkeypatch.setattr(pipeline.bm25, "build_index", lambda: None)

    pipeline.preload()


def test_cross_encoder_fallback_keeps_top_k_behavior(monkeypatch):
    from app.rag import retrieval_pipeline

    monkeypatch.setattr(retrieval_pipeline, "_cross_encoder_class", lambda: None)

    reranker = retrieval_pipeline.CrossEncoderReranker(model_path="dummy-model")
    docs = [
        {"content": "第一条制度", "source": "a.txt"},
        {"content": "第二条制度", "source": "b.txt"},
    ]

    ranked = reranker.rerank("制度", docs, top_k=1)

    assert ranked == docs[:1]


def test_selected_documents_keep_matching_table_rows_and_approval_details():
    from app.rag import retrieval_pipeline

    question = "核对 PO-1201 和 PO-1202 各自的采用承诺日、实际质检合格入库日及改期审批。"
    rows = "| PO-1201 | 2026-11-21 | 30 套 |\n| PO-1202 | 2026-11-24 | 120 件 |"
    approval = "PO-1201 行 10\n改期至 2026-11-21。\nPO-1202 行 20\n原承诺日 2026-11-20，改期没有批准。"
    hits = [
        {"source": "收货清册", "content": question * 5},
        {"source": "收货清册", "content": rows},
        {"source": "例外审批", "content": approval},
    ]
    passages = retrieval_pipeline._selection_passages(question, hits, ("收货清册", "例外审批"), 800)
    assert [passage["content"] for passage in passages] == [rows, approval]


class _BoomEncoder:
    """代表一次会失败的模型加载：容器里没有外网时就是这种结果。"""

    calls: list = []

    def __init__(self, model_path, device=None):
        type(self).calls.append(model_path)
        raise OSError("huggingface.co unreachable")


def _reset_calls():
    _BoomEncoder.calls = []


def test_reranker_load_failure_degrades_instead_of_raising(monkeypatch):
    """预加载曾经直接把进程打死：缺模型必须退回 RRF，而不是抛到 startup。"""
    from app.rag import retrieval_pipeline

    _reset_calls()
    monkeypatch.setattr(retrieval_pipeline, "_cross_encoder_class", lambda: _BoomEncoder)
    monkeypatch.setenv("RERANKER_ALLOW_DOWNLOAD", "1")

    reranker = retrieval_pipeline.CrossEncoderReranker(model_path="BAAI/bge-reranker-base")
    reranker._load_model()

    assert reranker._model is None
    assert reranker.unavailable_reason.startswith("reranker_load_failed:")
    docs = [{"content": "第一条"}, {"content": "第二条"}]
    assert reranker.rerank("制度", docs, top_k=1) == docs[:1]

    # 失败被锁存：后续请求不再重复付出一次超时代价
    reranker._load_model()
    assert len(_BoomEncoder.calls) == 1


def test_reranker_does_not_touch_the_network_by_default(monkeypatch):
    """私有化部署的默认必须是离线：没有本地模型就不构造 CrossEncoder。"""
    from app.rag import retrieval_pipeline

    encoder_class = Mock(return_value=_BoomEncoder)
    monkeypatch.setattr(retrieval_pipeline, "_cross_encoder_class", encoder_class)
    monkeypatch.delenv("RERANKER_ALLOW_DOWNLOAD", raising=False)

    reranker = retrieval_pipeline.CrossEncoderReranker(model_path="BAAI/bge-reranker-base")
    reranker._load_model()

    encoder_class.assert_not_called()
    assert reranker.unavailable_reason == "reranker_model_not_local"
    assert reranker._model is None


def test_reranker_uses_a_mounted_model_dir(monkeypatch, tmp_path):
    """挂载卷里的模型目录通过 RERANKER_MODEL_DIR 指定。"""
    from app.rag import retrieval_pipeline

    model_dir = tmp_path / "bge-reranker-base"
    model_dir.mkdir()
    monkeypatch.setenv("RERANKER_MODEL_DIR", str(model_dir))

    seen = []

    class _OkEncoder:
        def __init__(self, model_path, device=None):
            seen.append((model_path, device))
            self.model_path = model_path

    monkeypatch.setattr(retrieval_pipeline, "_cross_encoder_class", lambda: _OkEncoder)

    reranker = retrieval_pipeline.CrossEncoderReranker()

    assert reranker.model_path == str(model_dir)
    reranker._load_model()
    assert seen == [(str(model_dir), "cpu")]
    assert reranker.unavailable_reason == ""
