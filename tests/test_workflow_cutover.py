import os
import pytest
from test_connection_registry import client


@pytest.mark.skipif(os.getenv("EB_UC_CUTOVER")!="archivepg",reason="isolated mounted ledger required")
def test_keep_source_id_and_rollback():
    s,url=client("deliveryadmin")
    path=url+"apps/connections/legacy"
    app=next(x for x in s.get(url+"apps",timeout=10).json()["applications"] if x["app_name"]=="财务报表")
    item=next(x for x in s.get(path,timeout=10).json()["items"] if x["key"]=="archivepg")
    assert not item["managed"]
    data=dict(family="ledger",key=item["key"],expected_revision=item["revision"],app_id=app["app_id"],manage=True)
    def read():
        r=s.post(url+"apps/flows/preview",json=dict(draft=dict(kind="ledger",source=item["key"],
                 title="历史台账核对",app_id=app["app_id"]),start="2026-12-01",end="2026-12-23"),timeout=25)
        r.raise_for_status()
        assert r.json()["result"]["total"]=="99.30"
        choices=s.get(url+"apps/flows",timeout=15).json()["choices"]
        assert len([c for c in choices if c["id"]==item["key"]])==1
    read()
    take=s.post(path,json=data,timeout=20)
    take.raise_for_status()
    assert take.json()["managed"]
    read()
    assert s.post(path,json=data,timeout=20).status_code==409
    rollback=s.post(path,json=dict(data,manage=False,expected_revision=take.json()["revision"]),timeout=20)
    rollback.raise_for_status()
    assert not rollback.json()["managed"]
    read()
