from datetime import date
from decimal import Decimal

import pytest

from app.agents.contracts import Principal
from app.approval import workflow
from app.common import auth, department_directory, job_roles
from test_alert_scan_scope import alert_pg


def test_expense_grant_is_independent_and_revocation_blocks_until_admin_reassigns(alert_pg, monkeypatch):
    monkeypatch.setattr(auth, '_using_memory_store', lambda: False)
    monkeypatch.setattr(auth, '_get_conn', alert_pg)
    monkeypatch.setattr(department_directory, 'list_departments', lambda: [{'key': 'sales', 'name': '销售'}])
    users = [('expense-admin', 'admin', ''), ('worker', 'staff', 'sales'), ('lead', 'staff', 'sales'),
             ('replacement', 'staff', 'sales'), ('finance', 'staff', 'accounting'), ('manager', 'manager', 'sales')]
    with alert_pg() as conn:
        for name, role, department in users:
            conn.execute('INSERT INTO users (username,password_hash,role,department) VALUES (%s,%s,%s,%s)',
                         (name, 'fixture', role, department))
    admin, worker, lead, replacement, finance, manager = [
        Principal.from_user({'username': name, 'role': role, 'department': department})
        for name, role, department in users
    ]
    assert workflow.access(manager) == {'can_review': False, 'can_configure': False}
    with pytest.raises(ValueError, match='授权'):
        workflow.save_department_reviewer(admin, department='sales', approver=manager.username, expected_revision=0)
    for user, kind, department in [(lead, 'department', 'sales'), (replacement, 'department', 'sales'), (finance, 'finance', '')]:
        workflow.save_grant(admin, username=user.username, kind=kind, department=department, enabled=True)
    assert workflow.access(lead)['can_review']
    workflow.save_process(admin, mode='department', approver=finance.username, expected_revision=0)
    workflow.save_department_reviewer(admin, department='sales', approver=lead.username, expected_revision=0)
    values = dict(amount=Decimal('10.00'), expense_type='办公', expense_date=date(2026, 12, 8),
                  description='采购办公用品', idempotency_key='expense-authorization')
    request, _ = workflow.submit(worker, **values)
    request_id = request['id']
    assert [row['id'] for row in workflow.list_requests(lead, view='assigned')] == [request_id]
    assert not workflow.list_requests(finance, view='assigned')
    assert not workflow.list_requests(admin, view='own')
    for actor in [admin, manager, finance, worker]:
        with pytest.raises(workflow.Forbidden):
            workflow.decide(actor, request_id, decision='approve', expected_step=1, note='')
    workflow.save_grant(admin, username=lead.username, kind='department', department='sales', enabled=False)
    assert workflow.list_requests(worker, view='own')[0]['blocked']
    assert [row['id'] for row in workflow.list_requests(admin, view='blocked')] == [request_id]
    with pytest.raises(workflow.Forbidden):
        workflow.decide(lead, request_id, decision='approve', expected_step=1, note='')
    with pytest.raises(job_roles.Conflict):
        workflow.reassign(admin, request_id, approver=replacement.username, expected_step=1,
                          expected_approver=finance.username, note='人选有变')
    updated, previous = workflow.reassign(admin, request_id, approver=replacement.username, expected_step=1,
                                          expected_approver=lead.username, note='权限已移交')
    assert previous == lead.username and not updated['blocked']
    assert updated['current_approver'] == replacement.username
    assert workflow.decide(replacement, request_id, decision='approve', expected_step=1, note='')['current_step'] == 2
    assert workflow.decide(finance, request_id, decision='approve', expected_step=2, note='')['status'] == 'approved'
