from datetime import date
from decimal import Decimal

import pytest

from app.agents.contracts import Principal
from app.approval import workflow
from app.common import auth, department_directory, job_roles
from test_alert_scan_scope import alert_pg


def test_configure_the_only_expense_flow_and_grant_in_one_save(alert_pg, monkeypatch):
    monkeypatch.setattr(auth, '_using_memory_store', lambda: False)
    monkeypatch.setattr(auth, '_get_conn', alert_pg)
    monkeypatch.setattr(department_directory, 'list_departments',
                        lambda: [{'key': 'sales', 'name': '销售'}, {'key': 'research', 'name': '研发'}])
    people = [('workflow-admin', 'admin', ''), ('employee', 'staff', 'sales'),
              ('sales-reviewer', 'staff', 'sales'), ('finance', 'staff', 'accounting'),
              ('research-reviewer', 'manager', 'research')]
    with alert_pg() as conn:
        for username, role, department in people:
            conn.execute('INSERT INTO users (username,password_hash,role,department) VALUES (%s,%s,%s,%s)',
                         (username, 'fixture', role, department))
    admin, employee, reviewer, finance, outsider = [
        Principal.from_user({'username': username, 'role': role, 'department': department})
        for username, role, department in people
    ]
    assert not workflow.access(reviewer)['can_review']
    workflow.save_department_reviewer(admin, department='sales', approver=reviewer.username,
                                      expected_revision=0, grant_on_save=True)
    with pytest.raises(ValueError, match='部门'):
        workflow.save_department_reviewer(admin, department='sales', approver=outsider.username,
                                          expected_revision=1, grant_on_save=True)
    with pytest.raises(job_roles.Conflict):
        workflow.save_department_reviewer(admin, department='research', approver=outsider.username,
                                          expected_revision=1, grant_on_save=True)
    with pytest.raises(ValueError, match='部门一审'):
        workflow.save_process(admin, mode='central', approver=outsider.username, expected_revision=0, grant_on_save=True)
    with pytest.raises(ValueError, match='另选'):
        workflow.save_process(admin, mode='department', approver=reviewer.username, expected_revision=0, grant_on_save=True)
    assert not workflow.access(outsider)['can_review']
    grants = workflow.configuration(admin)['grants']
    assert grants == [{'username': reviewer.username, 'kind': 'department', 'department': 'sales'}]
    workflow.save_process(admin, mode='department', approver=finance.username, expected_revision=0, grant_on_save=True)
    request, _ = workflow.submit(employee, amount=Decimal('0.01'), expense_type='办公费', expense_date=date(2026, 12, 8),
                                 description='单一流程验收', idempotency_key='single-fixed-approval')
    assert [step['approver'] for step in request['steps']] == [reviewer.username, finance.username]
    assert workflow.decide(reviewer, request['id'], decision='approve', expected_step=1, note='')['current_step'] == 2
    assert workflow.decide(finance, request['id'], decision='approve', expected_step=2, note='')['status'] == 'approved'
