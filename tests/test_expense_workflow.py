from datetime import date
from decimal import Decimal
from threading import Barrier
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.agents.contracts import Principal
from app.approval import workflow
from app.common import auth, department_directory, job_roles
from test_alert_scan_scope import alert_pg


def test_two_level_expense_is_private_and_only_the_current_reviewer_can_decide(alert_pg, monkeypatch):
    monkeypatch.setattr(auth, '_using_memory_store', lambda: False)
    monkeypatch.setattr(auth, '_get_conn', alert_pg)
    monkeypatch.setattr(department_directory, 'list_departments', lambda: [{'key': 'east', 'name': '东区'}])
    users = [('admin-workflow', 'admin', 'east'), ('applicant', 'staff', 'east'),
             ('reviewer-one', 'manager', 'east'), ('reviewer-two', 'manager', 'finance'),
             ('outsider', 'manager', 'east')]
    with alert_pg() as conn:
        for username, role, department in users:
            conn.execute('INSERT INTO users (username,password_hash,role,department) VALUES (%s,%s,%s,%s)',
                         (username, 'fixture', role, department))
    admin, employee, first, second, outsider = [Principal.from_user({'username': username, 'role': role, 'department': department})
                                                for username, role, department in users]
    workflow.save_grant(admin, username=first.username, kind='department', department='east', enabled=True)
    workflow.save_grant(admin, username=second.username, kind='finance', department='', enabled=True)
    workflow.save_process(admin, mode='department', approver=second.username, expected_revision=0)
    rule = workflow.save_department_reviewer(admin, department='east', approver=first.username, expected_revision=0)
    assert rule['revision'] == 1
    values = {'amount': Decimal('150.00'), 'expense_type': '差旅', 'expense_date': date(2026, 12, 8),
              'description': '验收合成用', 'idempotency_key': 'workflow-150'}
    submitted, created = workflow.submit(employee, **values)
    assert created
    assert submitted['status'] == 'pending' and submitted['current_approver'] == first.username
    replay, created = workflow.submit(employee, **values)
    assert not created and replay['id'] == submitted['id']
    assert workflow.read_submission(employee, values['idempotency_key'])['id'] == submitted['id']
    with pytest.raises(job_roles.Missing):
        workflow.read_submission(outsider, values['idempotency_key'])
    assert not workflow.list_requests(second)
    assert not workflow.list_requests(outsider)
    with pytest.raises(workflow.Forbidden):
        workflow.decide(second, submitted['id'], decision='approve', expected_step=1, note='')
    start = Barrier(2, timeout=5)

    def approve_first(_):
        start.wait()
        try:
            return workflow.decide(first, submitted['id'], decision='approve', expected_step=1, note='已核对')
        except (workflow.Forbidden, job_roles.Conflict):
            return None

    with ThreadPoolExecutor(2) as pool:
        successful = [result for result in pool.map(approve_first, range(2)) if result is not None]
    assert len(successful) == 1 and successful[0]['current_step'] == 2
    assert workflow.list_requests(second)[0]['can_decide']
    final = workflow.decide(second, submitted['id'], decision='approve', expected_step=2, note='财务通过')
    assert final['status'] == 'approved' and [step['status'] for step in final['steps']] == ['approved', 'approved']
    assert workflow.list_requests(employee)[0]['status'] == 'approved'
