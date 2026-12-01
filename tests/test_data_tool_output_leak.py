"""The data tool feeds the answer that a caller sees when no model is available."""

from app.agents.tools import _analyze_data
from test_alert_scan_scope import alert_pg


def _config():
    return {"configurable": {"user_id": "7", "username": "tester", "role": "manager", "department": "finance"}}


def test_data_tool_output_carries_data_only(tmp_path, monkeypatch, alert_pg):
    from app.agents.contracts import Principal
    from app.storage import calculations, datasets
    from app.storage.calculations import CalculationStorage
    from app.storage.datasets import DatasetRegistry, PostgresDatasetTableStore
    from app.storage.persistence import PostgresPersistenceAdapter

    frame_file = tmp_path / "sales.csv"
    frame_file.write_text("小组,金额\n华东,1100\n华南,900\n", encoding="utf-8")
    config = _config()
    principal = Principal.from_user(config["configurable"])
    registry = DatasetRegistry(root=tmp_path, metadata_path=tmp_path / "datasets.json",
                               store=PostgresDatasetTableStore(connection_factory=alert_pg))
    dataset = registry.register(frame_file, principal=principal, classification="internal")
    monkeypatch.setattr(datasets, "dataset_registry", registry)
    monkeypatch.setattr(calculations, "calculation_storage", CalculationStorage(PostgresPersistenceAdapter(alert_pg)))
    answer = _analyze_data("按小组汇总金额", config)

    with alert_pg() as connection:
        assert connection.execute(
            "SELECT status FROM calculation_runs WHERE dataset_version_id = %s", (dataset.version_id,),
        ).fetchone()["status"] == "completed"

    assert "数据分析结果:" in answer
    assert "华东" in answer, answer
    for scaffolding in ("用户查询:", "图表生成时直接使用", "上述数据样本"):
        assert scaffolding not in answer, f"internal instruction leaked into the answer: {scaffolding}"
