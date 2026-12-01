import asyncio
import os
import re
import time

from pathlib import Path

from test_alert_scan_scope import alert_pg


ROOT = Path(__file__).resolve().parents[1]


def test_list_data_files_filters_formats_and_returns_metadata(tmp_path, monkeypatch, alert_pg):
    from app.agents.contracts import Principal
    from app.api.v1 import data
    from app.storage.datasets import DatasetRegistry, PostgresDatasetTableStore

    registry = DatasetRegistry(tmp_path, store=PostgresDatasetTableStore(connection_factory=alert_pg))
    owner = Principal.from_user({"id": "catalog-owner", "username": "catalog-owner",
                                 "role": "manager", "department": "finance"})

    old_file = tmp_path / "old.csv"
    old_file.write_text("name,value\nold,1\n", encoding="utf-8")
    os.utime(old_file, (time.time() - 10, time.time() - 10))

    new_file = tmp_path / "new.xlsx"
    new_file.write_bytes(b"placeholder")
    ignored = tmp_path / "ignore.txt"
    ignored.write_text("ignore", encoding="utf-8")
    (tmp_path / "unregistered.csv").write_text("name,value\nloose,1\n", encoding="utf-8")
    old, new, _ = (registry.register(path, principal=owner) for path in (old_file, new_file, ignored))

    monkeypatch.setattr(data, "dataset_registry", registry)

    result = asyncio.run(data.list_data_files())

    assert [item["filename"] for item in result["files"]] == ["new.xlsx", "old.csv"]
    assert [item["version_id"] for item in result["files"]] == [new.version_id, old.version_id]
    assert result["files"][0]["extension"] == ".xlsx"
    assert result["files"][0]["size"] > 0
    assert result["files"][0]["size_label"]
    assert result["files"][0]["modified_at"]


def test_list_data_files_returns_empty_list_for_empty_directory(tmp_path, monkeypatch):
    from app.api.v1 import data

    monkeypatch.setattr(data, "DATA_DIR", str(tmp_path))

    assert asyncio.run(data.list_data_files()) == {"files": []}


def test_data_panel_has_file_catalog_and_refreshes_after_upload():
    source = (ROOT / "frontend" / "src" / "components" / "DataPanel.vue").read_text(
        encoding="utf-8"
    )

    assert "dataFiles" in source
    assert "loadDataFiles" in source
    assert "selectDataFile" in source
    assert "暂无数据文件" in source
    assert "await loadDataFiles(file.name)" in source


def test_data_panel_quick_question_includes_selected_filename():
    source = (ROOT / "frontend" / "src" / "components" / "DataPanel.vue").read_text(
        encoding="utf-8"
    )

    ask = re.search(r"function askQuestion\(q\)\s*\{(?P<body>.*?)\n\}", source, re.S)["body"]
    assert "if (!dataFile.value) return" in ask
    assert re.search(r"emit\('ask',\s*\{\s*query:\s*q,\s*filename:\s*dataFile\.value,", ask)
    assert "expectedDataVersionId: previewVersionId.value" in ask


def test_chat_request_forwards_selected_data_filename():
    app_source = (ROOT / "frontend" / "src" / "App.vue").read_text(encoding="utf-8")
    chat_source = (ROOT / "frontend" / "src" / "components" / "ChatPanel.vue").read_text(
        encoding="utf-8"
    )

    assert "nextTick(() =>" in app_source
    assert "window.dispatchEvent(new CustomEvent('chat-ask', { detail: query }))" in app_source
    assert "data_filename: dataFilename" in chat_source
    # 重指向：SSE 读流已收进 lib/sessions.js，非 2xx 判定在那里。
    #   ChatPanel.vue:187  data_filename: dataFilename
    #   lib/sessions.js:625  if (!response.ok) {
    sessions_source = (ROOT / "frontend" / "src" / "lib" / "sessions.js").read_text(encoding="utf-8")
    assert "data_filename: dataFilename" in chat_source
    assert "if (!response.ok) {" in sessions_source


def test_ask_initializes_session_schema_before_writing_messages():
    source = (ROOT / "app" / "api" / "v1" / "chat.py").read_text(encoding="utf-8")

    assert "def _ensure_sessions_table():" in source
    assert "_ensure_sessions_table()" in source


def test_quick_data_question_forces_data_analysis_context():
    source = (ROOT / "app" / "api" / "v1" / "chat.py").read_text(encoding="utf-8")

    assert "请仅使用数据分析工具分析数据文件" in source
    assert "orchestration_msg" in source
