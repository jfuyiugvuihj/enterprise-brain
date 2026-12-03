import json

import pytest

from scripts.sync_dataset_directory import SyncError, make_plan, site_url, sync_directory


def test_plan_updates_only_the_record_previously_imported_from_the_source():
    source = {"new.csv": "new", "same.csv": "same", "updated.csv": "new", "stale.csv": "changed"}
    managed = {
        "same.csv": {"dataset_id": "same", "version_id": "same:v1", "sha256": "same"},
        "updated.csv": {"dataset_id": "updated", "version_id": "updated:v1", "sha256": "old"},
        "stale.csv": {"dataset_id": "stale", "version_id": "stale:v1", "sha256": "old"},
        "missing.csv": {"dataset_id": "missing", "version_id": "missing:v1", "sha256": "old"},
    }
    catalogue = {name: dict(row) for name, row in managed.items()}
    catalogue["stale.csv"]["version_id"] = "stale:v2"
    plan = make_plan(source, managed, catalogue)
    assert {row["filename"]: row["action"] for row in plan} == {
        "missing.csv": "missing", "new.csv": "add", "same.csv": "unchanged",
        "stale.csv": "conflict", "updated.csv": "update",
    }


@pytest.mark.parametrize("url", [
    "http://example.invalid", "https://user:password@example.invalid", "https://example.invalid/api/v1",
])
def test_sync_requires_a_secure_site_address_without_embedded_credentials(url):
    with pytest.raises(SyncError):
        site_url(url)


def test_receipt_records_failed_update_without_replacing_previous_version(tmp_path, monkeypatch, capsys):
    source = tmp_path / "source"
    source.mkdir()
    table = source / "sales.csv"
    table.write_text("amount\n100\n")
    state_path = tmp_path / "state.json"
    catalogue = []

    def call(_client, method, url, **kwargs):
        if url.endswith("/account"):
            return {"username": "fixture", "role": "admin", "department": "sales"}
        if url.endswith("/data-files"):
            return {"files": catalogue}
        if kwargs["data"].get("new_version"):
            raise SyncError("服务暂不可用，请稍后重新扫描。")
        receipt = {"filename": table.name, "dataset_id": "sale", "version_id": "sale:v1"}
        catalogue.append(receipt)
        return receipt

    monkeypatch.setattr("scripts.sync_dataset_directory.call", call)
    args = (None, "http://127.0.0.1", "fixture", source, state_path)

    def apply():
        sync_directory(*args)
        preview_id = capsys.readouterr().out.splitlines()[-1].split()[-1]
        return sync_directory(*args, preview_id)

    assert apply() == 0
    table.write_text("amount\n200\n")
    assert apply() == 2
    state = json.loads(state_path.read_text(encoding="utf-8"))
    receipt = state["last_run"]
    assert receipt["started_at"] <= receipt["finished_at"]
    assert receipt["files"] == [{
        "filename": table.name, "action": "update", "status": "failed",
        "message": "服务暂不可用，请稍后重新扫描。", "previous_version_id": "sale:v1",
    }]
    assert state["files"][table.name]["version_id"] == "sale:v1"
