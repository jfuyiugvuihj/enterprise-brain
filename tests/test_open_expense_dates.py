"""Signed expense previews against the real local catalog, without a vector index."""
import json
import time

import pytest
from fastapi.testclient import TestClient

from app.common.open_platform import build_request_signature, register_application, revoke_application
from app.documents import catalog
from app.main import app

POLICY = "市内交通费制度.txt"
OLD = "适用日期：2026-01-01至2026-12-22。市内交通费每天最高80元。"
NEW = "自2026年12月23日起生效。市内交通费每天最高150元。"


@pytest.fixture
def preview(tmp_path, monkeypatch):
    monkeypatch.setenv("OPEN_PLATFORM_APP_STORE_PATH", str(tmp_path / "registry.json"))
    monkeypatch.setenv("DOCUMENTS_DIR", str(tmp_path))
    monkeypatch.setattr(catalog, "DOCUMENTS_DIR", str(tmp_path))
    issued = register_application("费用预审", allowed_actions=["approval"], allowed_departments=["finance"])
    client = TestClient(app)

    def post(**data):
        body = json.dumps({"amount": "160.00", "expense_type": "市内交通费", **data}, ensure_ascii=False)
        timestamp = str(int(time.time()))
        signature = build_request_signature(issued["app_id"], issued["secret"], body, timestamp)
        return client.post("/api/v1/open/approval/preview", content=body, headers={
            "Content-Type": "application/json", "X-Open-App-Id": issued["app_id"],
            "X-Open-Signature": signature, "X-Open-Timestamp": timestamp, "X-Open-User": "admin",
        })

    post.app_id = issued["app_id"]
    return post


def publish(root, version, content, name=POLICY, department="finance", clearance=1):
    path = root / catalog.build_storage_name(name, version)
    path.write_text(content, encoding="utf-8")
    catalog.record_local_document_version(
        name, clearance, department, str(path), version=version,
        owner_id="issuer", parse_status="ready", index_status="indexed",
    )


def test_legacy_explicit_limit_cannot_be_supplied_to_dated_preview(preview):
    explicit = dict(standard_source="explicit", standard="900", evidence=["外部申报"])
    assert preview(**explicit, expense_date="2026-12-23").status_code == 400
    assert preview(standard="900", policy_mode="effective_date").status_code == 400
    legacy = preview(**explicit).json()
    assert legacy["standard"] == "900"
    assert legacy["policy_date_status"] == "not_checked"


def test_local_day_boundary_uses_each_edition_without_recall_and_preserves_cents(preview, tmp_path):
    publish(tmp_path, 1, OLD)
    publish(tmp_path, 2, NEW)
    publish(tmp_path, 1, NEW, name="他部交通费制度.md", department="sales")
    publish(tmp_path, 1, NEW, name="受限交通费制度.md", clearance=2)
    for day, version, limit, excess in [("22", 1, "80", "80.01"), ("23", 2, "150", "10.01")]:
        result = preview(amount="160.01", expense_date=f"2026-12-{day}", policy_mode="effective_date").json()
        assert result["policy_versions"] == [{"filename": POLICY, "version": version}]
        assert result["standard"] == limit and result["excess_amount"] == excess
        assert result["approved"] is False and result["manual_review"] is False
        assert result["department"] == "finance" and "他部" not in str(result) and "受限" not in str(result)
    assert preview(department="sales", expense_date="2026-12-23").status_code == 403


def assert_manual(result):
    assert result["manual_review"] and result["reason"]
    assert not result["approved"] and result["standard"] is result["excess_amount"] is None
    assert not result["policy_versions"] and not result["standard_evidence"]


@pytest.mark.parametrize("day", [None, "", "2026-02-29", "20261223", "2026-12-23T00:00:00Z", "2025-12-23"])
def test_missing_invalid_or_uncovered_day_never_falls_back_to_the_latest(preview, tmp_path, day):
    publish(tmp_path, 1, NEW)
    data = {"expense_date": day} if day is not None else {}
    assert_manual(preview(policy_mode="effective_date", **data).json())


@pytest.mark.parametrize("second", [NEW, NEW.replace("150", "200")])
def test_overlapping_versions_even_with_the_same_limit_are_ambiguous(preview, tmp_path, second):
    publish(tmp_path, 1, NEW)
    publish(tmp_path, 2, second)
    result = preview(expense_date="2026-12-23").json()
    assert_manual(result)
    assert "重叠" in result["reason"]


def test_an_unretrieved_older_rule_still_conflicts_with_another_current_document(preview, tmp_path):
    publish(tmp_path, 1, OLD)
    publish(tmp_path, 2, "新版本仅保留住宿规定。")
    assert preview(expense_date="2026-12-22").json()["standard"] == "80"
    publish(tmp_path, 1, OLD.replace("80", "90"), name="差旅规定.md")
    assert_manual(preview(expense_date="2026-12-22").json())


def test_current_and_historical_permissions_both_apply_and_app_revocation_blocks_preview(preview, tmp_path):
    publish(tmp_path, 1, OLD)
    publish(tmp_path, 2, NEW, department="sales")
    publish(tmp_path, 1, OLD, name="差旅规定.md", clearance=2)
    publish(tmp_path, 2, NEW, name="差旅规定.md")
    result = preview(expense_date="2026-12-22").json()
    assert_manual(result)
    assert POLICY not in str(result) and "差旅规定.md" not in str(result)
    revoke_application(preview.app_id)
    assert preview(expense_date="2026-12-23").status_code == 401


@pytest.mark.parametrize("case", ["window", "missing", "pdf", "unclear_date"])
def test_incomplete_history_cannot_make_another_rule_look_unique(preview, tmp_path, case):
    publish(tmp_path, 1, NEW)
    if case == "window":
        for version in range(1, 22):
            publish(tmp_path, version, NEW if version == 1 else OLD, name="差旅标准.md")
    elif case == "pdf":
        publish(tmp_path, 2, OLD, name="交通费制度.pdf")
    elif case == "unclear_date":
        publish(tmp_path, 1, "市内交通费每天最高80元。", name="差旅标准.md")
    else:
        publish(tmp_path, 2, OLD, name="差旅标准.md")
    assert_manual(preview(expense_date="2026-12-23").json())


def test_unsupported_unit_category_currency_and_invalid_amount(preview, tmp_path):
    publish(tmp_path, 1, NEW.replace("每天", "每月"))
    for extra in ({}, {"currency": "USD"}, {"expense_type": "机票"}):
        assert_manual(preview(expense_date="2026-12-23", **extra).json())
    for amount in ["NaN", "Infinity", "-1", "0.001", "1e999"]:
        assert preview(amount=amount, expense_date="2026-12-23").status_code == 400


def test_operator_scoped_policies_still_require_every_listed_file(preview, tmp_path, monkeypatch):
    publish(tmp_path, 1, NEW)
    publish(tmp_path, 1, "年度交通费用核对", name="费用统计.xlsx")
    monkeypatch.setenv("EXPENSE_POLICY_FILENAMES_JSON", json.dumps([POLICY]))
    assert preview(expense_date="2026-12-23").json()["standard"] == "150"
    for config in (json.dumps([POLICY, "其他制度.md"]), "[]", "invalid"):
        monkeypatch.setenv("EXPENSE_POLICY_FILENAMES_JSON", config)
        assert_manual(preview(expense_date="2026-12-23").json())
