"""Real isolated admin API. Never run against an arbitrary deployment."""
import os
import requests
import pytest


def client(user):
    if os.getenv("EB_UC_LAB") != "isolated":
        pytest.skip("requires the isolated connection lab")
    s = requests.Session()
    s.trust_env = False
    url = "http://127.0.0.1:18861/api/v1/"
    r = s.post(url+"login", json={"username":user,"password":os.environ["UC_"+user]},timeout=15)
    r.raise_for_status()
    s.headers["Authorization"] = "Bearer " + r.json()["token"]
    return s, url


def test_employee_cannot_list_connections():
    s,url=client("ucfinance")
    assert s.get(url+"apps/connections",timeout=10).status_code == 403


def test_draft_redaction_and_stale_revision():
    s,url=client("deliveryadmin")
    app=next(x for x in s.get(url+"apps",timeout=10).json()["applications"] if x["app_name"]=="财务客服")
    endpoint=url+"apps/connections"
    d=dict(kind="ticket",name="凭据隔离校验",department="财务部",app_id=app["app_id"],
           target="https://10.213.21.10",credential="synthetic-input-redaction",expected_revision=0)
    r=s.post(endpoint,json=d,timeout=10)
    assert r.status_code == 200
    assert d["credential"] not in r.text
    item=r.json()
    assert item["state"]=="draft" and item["has_credential"]
    assert d["credential"] not in s.get(endpoint,timeout=10).text
    assert s.patch(endpoint+"/"+item["binding_id"],json=d,timeout=10).status_code==409
    assert s.post(endpoint+"/"+item["binding_id"]+"/activate",json={"expected_revision":1},timeout=10).status_code==409
