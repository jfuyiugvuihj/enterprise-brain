"""Fault injection restricted to disposable ebuc containers."""
import os
import subprocess
import time
import pytest
from test_connection_registry import client


@pytest.mark.skipif(os.getenv("EB_UC_FAULT_LAB")!="ebuc",reason="dedicated PG and Redis only")
def test_queued_pause_and_recovery():
    s,url=client("deliveryadmin")
    docker=lambda *args:subprocess.run(["docker",*args],check=True,capture_output=True,timeout=45,text=True).stdout
    for service in ["cache","workflows","pg","api"]:
        container="ebuc-"+service+"-1"
        assert docker("inspect",container,"--format",'{{index .Config.Labels "com.docker.compose.project"}}').strip()=="ebuc"
        assert docker("inspect",container,"--format","{{.State.Running}}").strip()=="true"
    def post(path,data):
        r=s.post(url+path,json=data,timeout=35)
        r.raise_for_status()
        return r.json()
    path="apps/workflows"
    graph=next(x for x in s.get(url+path,timeout=15).json()["items"] if x["graph"]["name"]=="财务收支复核")
    row=post(path,dict(graph=dict(graph["graph"],name="暂停与恢复核验"),draft_revision=0,layout=graph["layout"]))
    prefix=path+"/"+row["id"]+"/"
    dates=dict(start="2026-12-01",end="2026-12-23")
    proof=post(prefix+"preview",dict(dates,draft_revision=1))
    post(prefix+"publish",dict(draft_revision=1,trial_id=proof["trial_id"]))
    def status(job):
        return s.get(url+"apps/runs/"+job["id"],timeout=15).json()
    docker("stop","ebuc-workflows-1")
    try:
        blocked=post(prefix+"run",dict(dates,version=1))
        post(prefix+"pause",dict(version=1))
        assert status(blocked)["state"]=="queued"
        docker("stop","ebuc-cache-1")
        try:
            live=post(path+"/"+graph["id"]+"/run",dict(dates,version=graph["active"]))
            assert status(live)["state"]=="queued"
        finally:
            docker("start","ebuc-cache-1")
    finally:
        docker("start","ebuc-workflows-1")
    until=time.monotonic()+60
    while time.monotonic()<until:
        first,second=status(blocked),status(live)
        if first["state"]=="blocked" and second["state"]=="done":
            break
        time.sleep(1)
    assert first["state"]=="blocked" and not first.get("result")
    assert second["state"]=="done" and second["result"]["total"]=="99.30"
    assert [x["state"] for x in second["steps"]]==["queued","working","done"]
