"""Live isolated self-service lab. Requires the approved three-system test template."""

import os
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
import requests


@pytest.mark.skipif(
    os.getenv("EB_HTTP_LAB") != "eb25lab", reason="requires private TLS test receivers"
)
def test_duplicate_and_review_boundary():
    base = "http://127.0.0.1:18861/api/v1/"

    def session(name):
        s = requests.Session()
        s.trust_env = False
        token = s.post(
            base + "login",
            json=dict(username=name, password=os.environ["EB_TEST_PASS"]),
            timeout=10,
        ).json()["token"]
        s.headers["Authorization"] = "Bearer " + token
        return s

    owner = session("deliveryadmin")
    reviewer = session("reviewer25")
    root = base + "apps/http"
    home = owner.get(root, timeout=10).json()
    row = next(
        r for r in home["plans"] if r["active"] and r["draft"]["name"] == "订单缺货提醒"
    )
    key = row["id"]
    draft = row["draft"]
    export = owner.post(root + "/templates/export", json=dict(graph=draft), timeout=10)
    assert export.ok and not any(t["id"] in export.text for t in home["targets"])
    assert "财务部" not in export.text and "/api/" not in export.text
    preview = owner.post(
        root + "/templates/import-preview", json={"text": export.text}, timeout=10
    ).json()
    assert len(preview["steps"]) == 3 and all(
        not s["binding_id"] for s in preview["steps"]
    )
    order = "QA-" + uuid4().hex[:8]
    data = dict(number=order, revision=row["active"])

    def submit():
        r = owner.post(root + "/plans/" + key + "/run", json=data, timeout=20)
        assert r.status_code == 200, r.text
        result = r.json()
        assert result["preview"]["writes"][0]["fields"] == {
            "body": {"number": order, "sku": "0018", "shortage": 5}
        }
        return root + "/reviews/" + result["id"]

    url = submit()
    assert owner.post(url + "/confirm", json={}, timeout=20).status_code == 403
    assert (
        reviewer.post(url + "/return", json=dict(reason="核对单位"), timeout=20).json()[
            "state"
        ]
        == "returned"
    )
    url = submit()
    with ThreadPoolExecutor(5) as pool:
        codes = list(
            pool.map(
                lambda _: (
                    reviewer.post(url + "/confirm", json={}, timeout=25).status_code
                ),
                range(10),
            )
        )
    assert sorted(codes) == [200] + [409] * 9
    assert reviewer.get(url, timeout=10).json()["receipts"][0]["result"] == {
        "id": "PO-101"
    }
    other = submit()
    assert (
        reviewer.post(other + "/confirm", json={}, timeout=20).json()["state"]
        == "confirmed"
    )
    assert (
        reviewer.get(other, timeout=10).json()["preview"]["receipts"]["buy"]["id"]
        == "PO-101"
    )
    print("order", order)
