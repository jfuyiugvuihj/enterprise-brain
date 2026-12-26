import json
from pathlib import Path

import pytest
from fastapi import HTTPException

from app.integrations.connectors import http_action


def configure(tmp_path, monkeypatch, entry):
    ca=tmp_path/'ca.pem'
    ca.write_text('approved test trust root')
    origin='https://10.233.61.211'
    policy={origin:str(ca),'actions':{origin:entry}}
    path=tmp_path/'policy.json'
    path.write_text(json.dumps(policy))
    monkeypatch.setenv('EB_CONNECTION_POLICY',str(path))
    monkeypatch.setattr(http_action,'trust',lambda kind,target:str(ca))
    return origin


def valid():
    return {'send':dict(label='登记状态',method='POST',path='/v2/cases/update',
        verify_path='/v2/cases/receipt',health_path='/health',
        fields={'case_id':'number','state':'status'},
        response={'case_id':'number','state':'status'})}


def test_policy_describes_only_approved_private_operations(tmp_path,monkeypatch):
    origin=configure(tmp_path,monkeypatch,valid())
    item=http_action.describe(origin)[0]
    assert (item['id'],item['method'])==('send','POST')
    assert item['fields']=={'case_id':'number','state':'status'}


@pytest.mark.parametrize('change',[
    lambda op:op.update(method='DELETE'),
    lambda op:op.update(path='https://elsewhere.invalid/write'),
    lambda op:op.update(path='/v2/cases/../write'),
    lambda op:op.update(fields={'body':'customer_text'}),
    lambda op:op.update(response={'secret':'status'}),
])
def test_policy_rejects_unsafe_method_path_or_fields(tmp_path,monkeypatch,change):
    entry=valid();change(entry['send'])
    origin=configure(tmp_path,monkeypatch,entry)
    with pytest.raises(HTTPException):
        http_action.operations(origin)


def test_legacy_fixed_status_contract_remains_compatible(tmp_path,monkeypatch):
    origin=configure(tmp_path,monkeypatch,'/office/status')
    assert http_action.route(origin)[0]=='/office/status'
    assert http_action.describe(origin)[0]['id']=='record_status'


def test_receipt_uses_only_approved_path_and_record_number():
    from app.integrations.workflows.http_pipeline import receipt_link

    origin = "https://erp.internal"
    path = "/orders/{id}"
    assert receipt_link(origin, path, {"number": "PO-42"}) == origin + "/orders/PO-42"
    for value in ("https://other.invalid/1", "//other.invalid", "../1", "1?redirect=x", ""):
        assert receipt_link(origin, path, {"number": value}) is None
    for wrong_path in ("//other.invalid/{id}", "https://other.invalid/{id}", "/{id}/{number}"):
        assert receipt_link(origin, wrong_path, {"number": "PO-42"}) is None
