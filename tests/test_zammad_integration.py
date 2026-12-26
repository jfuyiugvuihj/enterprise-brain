"""Exercise scope and re-entry controls, plus an opt-in isolated Zammad fixture."""
import json
import os

import pytest
import requests

from app.integrations.connectors import zammad


def test_only_private_https_and_unambiguous_department(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    monkeypatch.setenv("EB_ZAMMAD_CONFIG", str(path))
    item = dict(key="support", name="财务咨询", department="财务部", origin="https://10.9.8.2",
                group_id=1, agent_id=4)
    path.write_text(json.dumps([item]))
    assert zammad.configured()["support"].department == "财务部"
    for bad in ("http://10.9.8.2", "https://127.0.0.1", "https://169.254.169.254",
                "https://8.8.8.8", "https://10.0.0.1@8.8.8.8", "https://10.0.0.1/path"):
        path.write_text(json.dumps([dict(item, origin=bad)]))
        with pytest.raises(zammad.Unavailable):
            zammad.configured()
    path.write_text(json.dumps([item, dict(item, key="sales", department="销售部")]))
    with pytest.raises(zammad.Unavailable):
        zammad.configured()


def test_only_public_questions_from_actual_customer():
    row = dict(sender="Customer", internal=False, created_by_id=5, content_type="text/plain",
               id=10, body="  差旅限额是多少？ ")
    assert zammad._question(5, row) == {"question": "差旅限额是多少？", "article_id": 10}
    for change in (dict(sender="Agent"), dict(sender="System"), dict(internal=True),
                   dict(origin_by_id=6), dict(created_by_id=6), dict(content_type="text/html")):
        with pytest.raises(zammad.Unavailable):
            zammad._question(5, dict(row, **change))


@pytest.mark.skipif(not os.getenv("EB_ZAMMAD_TEST_TICKET"), reason="requires disposable Zammad")
def test_isolated_customer_cannot_see_note():
    spec = zammad.configured()["support"]
    ticket = int(os.environ["EB_ZAMMAD_TEST_TICKET"])
    question = zammad.fetch(spec, ticket)
    article = question["article_id"]
    with pytest.raises(zammad.Unavailable):
        zammad.deliver(spec, ticket, article + 1, "旧建议", "过期待核对")
    args = (spec, ticket, article, "请人工核对同日交通费。", "差旅制度第 2 版")
    first = zammad.deliver(*args)
    assert first["status"] == "written"
    assert zammad.deliver(*args) == dict(first, status="already_written")
    with pytest.raises(zammad.Unavailable):
        zammad.fetch(spec, ticket)
    with requests.Session() as customer:
        customer.trust_env = False
        customer.verify = os.environ["EB_ZAMMAD_TEST_CA"]
        customer.headers["Authorization"] = "Token token=" + os.environ["EB_ZAMMAD_TEST_CUSTOMER"]
        root = spec.origin + "/api/v1/ticket_articles/"
        visible = customer.get(root + f"by_ticket/{ticket}", timeout=10, allow_redirects=False)
        assert visible.status_code == 200
        assert [row["id"] for row in visible.json()] == [article]
        direct = customer.get(root + str(first["article_id"]), timeout=10, allow_redirects=False)
        assert direct.status_code in (403, 404)


@pytest.mark.skipif(not os.getenv("EB_TICKET_TEST_SITE"), reason="requires disposable site and fresh customer ticket")
def test_reviewed_note_reaches_agent_once():
    """Use a dedicated local financial helpdesk and a fresh, disposable customer article."""
    from pathlib import Path

    site = Path(os.environ["EB_TICKET_TEST_SITE"])
    ticket = int(os.environ["EB_TICKET_TEST_ID"])
    root = "http://127.0.0.1:18801/api/v1/"
    with requests.Session() as client:
        client.trust_env = False
        r = client.post(root+"login", json={"username": "deliveryadmin",
                        "password": (site/"pass1").read_text().strip()}, timeout=15)
        r.raise_for_status()
        client.headers["Authorization"] = "Bearer "+r.json()["token"]
        url = root+"apps/flows"
        item = next(x for x in client.get(url, timeout=10).json()["items"]
                    if x["kind"] == "ticket" and x["source"] == "support")
        assert item["enabled"]
        draft = {k: item["config"][k] for k in ("kind", "app_id", "source", "title", "publication")}
        draft["version"] = item["version"]
        res = client.post(url+"/preview", json=dict(draft=draft, ticket_id=ticket), timeout=180)
        res.raise_for_status()
        assert "150" in res.json()["result"]["suggestion"]
        note = dict(trial=res.json()["trial"], ticket_id=ticket)
        target = url+"/"+item["id"]+"/internal-note"
        r = client.post(target, json=note, timeout=30)
        assert r.status_code == 200 and r.json()["status"] == "written"
        assert client.post(target, json=note, timeout=10).status_code == 409
        assert client.post(url+"/preview", json=dict(draft=draft, ticket_id=ticket), timeout=20).status_code == 409
