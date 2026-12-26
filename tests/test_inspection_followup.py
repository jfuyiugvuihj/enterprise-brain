from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.insights.alert_evidence import observation_update
from app.insights import alert_followup as flow


def test_claim_handoff_return_and_close_only_by_the_current_actor():
    owner, peer = [SimpleNamespace(username=name, user_id=name+'-id') for name in ('lead', 'peer')]
    row = dict(id=13, status='open', finding_key='order-1', evidence={'version_id': 'v1', 'breached': True})

    def decide(actor, action, target=None, note='', revision=None):
        request = flow.Decision(action=action, target=target.username if target else '', note=note,
                                revision=revision or flow.version(row))
        return flow.transition(row, actor, request, target, '2026-12-16')

    first = flow.version(row)
    row.update(decide(owner, 'claim'))
    assert decide(owner, 'claim', revision=first) is None
    with pytest.raises(HTTPException, match='409'):
        decide(peer, 'claim', revision=first)
    row.update(decide(owner, 'transfer', peer))
    assert not flow.notice(row, owner.username, owner.user_id)
    assert not flow.notice(row, peer.username, 'recreated')
    with pytest.raises(HTTPException, match='400'):
        decide(peer, 'submit', peer, '自行复核')
    row.update(decide(peer, 'submit', owner, '已跟进'))
    assert not flow.notice(row, peer.username, peer.user_id)
    assert flow.notice(row, owner.username, owner.user_id)[0].endswith('复核')
    with pytest.raises(HTTPException, match='409'):
        decide(peer, 'close', note='越权')
    with pytest.raises(HTTPException, match='400'):
        decide(owner, 'return', note=' ')
    row.update(decide(owner, 'return', note='补日期'))
    before = flow.version(row)
    row = observation_update(row, {'version_id':'v2', 'breached':False}, '2026-12-17')
    assert flow.stage(row) == 'returned'
    assert len(flow.workflow(row)['events']) == 4
    with pytest.raises(HTTPException, match='409'):
        decide(peer, 'submit', owner, '旧数据', before)
    row.update(decide(peer, 'submit', owner, '已补齐'))
    row.update(decide(owner, 'close', note='已核实'))
    assert flow.stage(row) == 'closed' and row['closed_by'] == owner.username
    assert flow.notice(row, peer.username, peer.user_id)[0].endswith('关闭')
    with pytest.raises(HTTPException, match='409'):
        decide(peer, 'transfer', owner)



def test_lost_access_reassign_and_replace_reviewer_without_losing_submission():
    admin, lead, temp = [SimpleNamespace(username=n, user_id=n+'-id') for n in ('admin', 'lead', 'temp')]
    row = dict(id=47, status='open', finding_key='alert', evidence={'version_id': 'v1'})
    active = {'admin', 'lead', 'temp'}

    def decide(actor, action, target=None, note='', revision=None):
        rescue = flow.recovery(row, actor, lambda name, uid: name in active, admin=actor == admin)
        request = flow.Decision(action=action, target=target.username if target else '', note=note,
                                revision=revision or flow.version(row))
        row.update(flow.transition(row, actor, request, target, '2026-12-16', rescue=rescue))

    decide(admin, 'claim')
    decide(admin, 'transfer', temp)
    old = flow.version(row)
    with pytest.raises(HTTPException, match='409'):
        decide(admin, 'replace_owner', lead, '在职')
    active.remove('temp')
    with pytest.raises(HTTPException, match='409'):
        decide(lead, 'replace_owner', lead, '越权')
    with pytest.raises(HTTPException, match='400'):
        decide(admin, 'replace_owner', lead)
    decide(admin, 'replace_owner', lead, '离岗')
    with pytest.raises(HTTPException, match='409'):
        decide(admin, 'replace_owner', admin, '旧窗口', old)
    active.add('temp')
    decide(lead, 'submit', temp, '已核对')
    active.remove('temp')
    with pytest.raises(HTTPException, match='400'):
        decide(lead, 'replace_reviewer', lead, '自审')
    active.add('temp')
    with pytest.raises(HTTPException, match='409'):
        decide(lead, 'replace_reviewer', admin, '已恢复')
    active.remove('temp')
    decide(lead, 'replace_reviewer', admin, '原复核人离岗')
    assert flow.workflow(row)['events'][-2]['note'] == '已核对'
    decide(admin, 'close', note='同意')
    assert flow.stage(row) == 'closed' and flow.owner(row) == 'lead'
