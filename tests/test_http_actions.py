import os
import subprocess
import pytest
from test_connection_registry import client


@pytest.mark.skipif(os.getenv("EB_UC_LAB")!="isolated", reason="real IT policy and certificates in ebuc only")
def test_private_actions_and_vault():
    s,url=client("deliveryadmin")
    rows=s.get(url+"apps/connections",timeout=12).json()["items"]
    origin=next(x for x in rows if x["kind"]=="http" and x["state"]=="active")
    app=origin["app_id"]
    data=dict(app_id=app,department="财务部",kind="http",name="接收方测试",expected_revision=0,
              credential="synthetic-value-absent-from-response")
    for target in ["https://127.0.0.1","http://10.233.61.210","https://10.233.61.210/anything",
                   "https://10.233.61.209","https://10.233.61.210:441"]:
        r=s.post(url+"apps/connections",json=dict(data,target=target),timeout=10)
        assert r.status_code in {403,422} and data["credential"] not in r.text
    invalid=s.post(url+"apps/connections",json=dict(data,target=origin["target"],unregistered=data["credential"]),timeout=10)
    assert invalid.status_code==422 and data["credential"] not in invalid.text
    code="""
import os
from app.integrations.connectors.http_action import request,route
from app.integrations.connections import store
from fastapi import HTTPException
row=store.live(['http'])[0]
key,rev=row['binding_id'],row['revision']
secret=store.get_secret(key,rev)
origin=row['config']['target']
try:
    request(origin,secret,'not-sent',{'ticket_no':'13007','status':'written','answer':'not allowed'})
except HTTPException as err:
    assert err.status_code==403
else:
    raise AssertionError('unexpected fields accepted')
os.environ['EB_CONNECTION_KEY']='/not-mounted/secret'
try:
    store.get_secret(key,rev)
except HTTPException as err:
    assert err.status_code==503
else:
    raise AssertionError('vault bypass')
"""
    r=subprocess.run(["docker","exec","-i","ebuc-api-1","python","-"],input=code,capture_output=True,text=True,timeout=35)
    assert not r.returncode
