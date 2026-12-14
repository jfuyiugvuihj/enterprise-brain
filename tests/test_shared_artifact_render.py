from pathlib import Path
from types import SimpleNamespace

from app.common import cache
from app.common.identity import Principal
from app.storage.artifacts import ArtifactRegistry
from test_alert_scan_scope import alert_pg


def test_verified_render_reuses_bytes_with_a_new_owner_and_can_be_replaced(monkeypatch, tmp_path):
    from app.semantics.render_cache import remember_render, render_key, reserve_render

    monkeypatch.setattr(cache, "_redis", cache._MemoryRedis())
    registry = ArtifactRegistry(tmp_path)
    scope = dict(roles=["staff"], department="财务部", clearance=2, status="active",
                 permissions=frozenset({"resource:analyze", "resource:export"}))
    author = Principal(user_id="a", username="a", **scope)
    recipient = Principal(user_id="b", username="b", **scope)
    other_dept = Principal(user_id="c", username="c", **{**scope, "department": "销售部"})
    source = SimpleNamespace(dataset_id="expenses", version_id="expenses:v1", content_sha256="source-sha")
    spec = {"title": "费用分布", "values": [50, 150]}
    key = render_key("chart", source, author, spec)
    assert key and render_key("chart", source, recipient, spec) == key
    assert render_key("chart", source, other_dept, spec) != key
    assert render_key("report", source, recipient, spec) != key
    assert render_key("chart", SimpleNamespace(**{**vars(source), "version_id": "expenses:v2"}), recipient, spec) != key

    first_slot, first_copy = reserve_render(key, "chart", source.version_id, registry=registry)
    assert first_slot and first_copy is None
    original_path = tmp_path / "expenses.png"
    original_path.write_bytes(b"original chart")
    original = registry.register(original_path, artifact_type="chart", principal=author, source_version_id=source.version_id)
    remember_render(first_slot, original)

    hit_slot, copied = reserve_render(key, "chart", source.version_id, registry=registry)
    assert hit_slot == first_slot
    assert Path(copied).read_bytes() == original_path.read_bytes()
    assert Path(copied) != original_path
    own_result = registry.register(copied, artifact_type="chart", principal=recipient, source_version_id=source.version_id)
    assert own_result.owner_id == "b" and own_result.artifact_id != original.artifact_id
    assert not own_result.metadata.get("source_artifact_ids")

    next_slot, bypass = reserve_render(key, "chart", source.version_id, regenerate=True, registry=registry)
    assert next_slot != first_slot and bypass is None
    remember_render(first_slot, original)
    assert reserve_render(key, "chart", source.version_id, registry=registry) == (next_slot, None)
    new_path = tmp_path / "new.png"
    new_path.write_bytes(b"corrected chart")
    newer = registry.register(new_path, artifact_type="chart", principal=recipient, source_version_id=source.version_id)
    remember_render(next_slot, newer)
    _, new_copy = reserve_render(key, "chart", source.version_id, registry=registry)
    assert Path(new_copy).read_bytes() == b"corrected chart"

    new_path.write_bytes(b"corrupted file")
    assert reserve_render(key, "chart", source.version_id, registry=registry) == (next_slot, None)


def test_same_verified_chart_and_report_get_separate_artifacts(alert_pg, monkeypatch, tmp_path):
    import pytest
    from fastapi import HTTPException
    from app.api.v1 import calculations as calculations_api, data
    from app.agents import tools
    from app.agents.evidence import new_evidence_bag
    from app.storage import artifacts, calculations, datasets
    from app.storage.persistence import PostgresPersistenceAdapter
    from app.tools import chart, export

    data_dir = tmp_path / "data"
    data_dir.mkdir()
    output_dir = tmp_path / "output"
    output_dir.mkdir()
    dataset_registry = datasets.DatasetRegistry(
        data_dir, store=datasets.PostgresDatasetTableStore(connection_factory=alert_pg),
    )
    history = calculations.CalculationStorage(PostgresPersistenceAdapter(alert_pg))
    registry = ArtifactRegistry(output_dir)
    monkeypatch.setattr(datasets, "dataset_registry", dataset_registry)
    monkeypatch.setattr(calculations, "dataset_registry", dataset_registry)
    monkeypatch.setattr(calculations, "calculation_storage", history)
    monkeypatch.setattr(calculations_api, "calculation_storage", history)
    monkeypatch.setattr(data, "dataset_registry", dataset_registry)
    monkeypatch.setattr(artifacts, "artifact_registry", registry)
    monkeypatch.setattr(cache, "_redis", cache._MemoryRedis())
    monkeypatch.setattr(chart, "STATIC_DIR", str(output_dir))
    monkeypatch.setattr(export, "EXPORT_DIR", str(output_dir))
    people = [Principal.from_user({"id": name, "username": name, "role": "staff", "department": "finance"})
              for name in ("alpha", "beta", "gamma")]
    table = data_dir / "expense-fixture.csv"
    table.write_text("发生日期,金额（元）,部门,类型\n2026-10-01,50,finance,交通\n2026-10-02,150,finance,住宿\n2026-11-01,999,finance,住宿\n",
                     encoding="utf-8")
    source = dataset_registry.register(table, principal=people[0], classification="public", visibility="enterprise")
    renders = []

    def observe(renderer, kind):
        def run(*args, **kwargs):
            renders.append(kind)
            return renderer(*args, **kwargs)
        return run

    monkeypatch.setattr(chart, "bar_chart", observe(chart.bar_chart, "chart"))
    monkeypatch.setattr(export, "generate_pdf_report", observe(export.generate_pdf_report, "report"))
    for case in ("chart", "report", "report_with_chart"):
        kind = "chart" if case == "chart" else "report"
        before = renders.count(kind)
        seen = []
        for index, (owner, refresh) in enumerate(zip((people[0], people[1], people[1], people[2]), (False, False, True, False))):
            question = {
                "chart": "2026年10月按类型统计金额合计并画柱状图",
                "report": "统计2026年10月金额合计，生成一份PDF，不生成图表",
                "report_with_chart": "2026年10月按类型统计金额合计，生成一份含图PDF报告",
            }[case]
            request_id = f"{case}-{index}"
            config = {"configurable": {"principal": owner, "thread_id": owner.user_id, "request_id": request_id,
                      "data_filename": source.filename, "data_question": question, "evidence_bag": new_evidence_bag(),
                      "report_chart_ids": [],
                      "data_context": {"filename": source.filename, "version_id": source.version_id,
                                       "sha256": source.content_sha256, "regenerate": refresh}}}
            if kind == "chart":
                assert "error_code=" not in tools._analyze_data(question, config)
                response = tools._generate_chart("bar", config)
            else:
                response = tools._export_report("费用简报", "[]", config)
            assert "/api/v1/artifacts/" in response, response
            record = registry.list_active(owner_id=owner.user_id, artifact_type=kind)[0]
            assert record.source_version_id == source.version_id and record.request_id == request_id
            assert record.metadata["calculation_run_ids"]
            assert artifacts.artifact_sources_allowed(record, owner)
            seen.append(record)
        assert len({item.artifact_id for item in seen}) == 4
        assert len({item.storage_key for item in seen}) == 4
        assert seen[0].content_sha256 == seen[1].content_sha256
        assert seen[2].content_sha256 == seen[3].content_sha256
        assert renders.count(kind) - before == 2
        if case == "report_with_chart":
            from pypdf import PdfReader
            assert any(page.images for page in PdfReader(seen[1].storage_path).pages)
        replay = seen[0].metadata["calculation_run_ids"][0]
        from starlette.requests import Request
        request = Request({"type": "http", "headers": [], "state": {"principal": people[0]}})
        assert calculations_api.prepare_render_regeneration(
            replay, request, people[0], session_id=people[0].user_id, question=question,
        ).version_id == source.version_id
        with pytest.raises(HTTPException) as refused:
            calculations_api.prepare_render_regeneration(
                replay, request, people[1], session_id=people[1].user_id, question=question,
            )
        assert refused.value.status_code == 403

def test_embedded_chart_fingerprint_uses_bytes_and_position(tmp_path):
    from app.semantics.render_cache import pdf_render_spec

    first = tmp_path / "first.png"
    copy = tmp_path / "another-name.png"
    other = tmp_path / "other.png"
    first.write_bytes(b"chart one")
    copy.write_bytes(b"chart one")
    other.write_bytes(b"chart two")
    lead = {"type": "text", "content": "verified numbers"}
    section = {"type": "chart", "caption": "费用"}
    def spec(path, extra=()):
        return pdf_render_spec("经营简报", [lead, {**section, "path": str(path)}], extra)

    assert spec(first) == spec(copy)
    assert spec(first) != spec(other)
    assert spec(first, [str(other)]) != spec(first)
    assert pdf_render_spec("经营简报", [{**section, "path": str(first)}, lead], ()) != spec(first)
    assert spec(tmp_path / "missing.png") is None
