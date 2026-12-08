from datetime import date
from decimal import Decimal

import pytest

from app.agents.contracts import Principal
from app.approval import workflow
from app.common import auth, department_directory, job_roles
from test_alert_scan_scope import alert_pg


def test_each_department_has_one_reviewer_and_finance_only_acts_after_first_review(alert_pg, monkeypatch):
    monkeypatch.setattr(auth, '_using_memory_store', lambda: False)
    monkeypatch.setattr(auth, '_get_conn', alert_pg)
    monkeypatch.setattr(department_directory, 'list_departments',
                        lambda: [{'key': 'sales', 'name': '业务一组'}, {'key': 'research', 'name': '技术中心'}])
    users = [('process-admin', 'admin', ''), ('sales-applicant', 'staff', 'sales'),
             ('research-applicant', 'staff', 'research'), ('sales-reviewer', 'manager', 'sales'),
             ('research-reviewer', 'manager', 'research'), ('shared-finance', 'manager', 'bookkeeping'),
             ('extra-sales-manager', 'manager', 'sales')]
    with alert_pg() as conn:
        for name, role, department in users:
            conn.execute('INSERT INTO users (username,password_hash,role,department) VALUES (%s,%s,%s,%s)',
                         (name, 'fixture', role, department))
    admin, sales, research, reviewer_sales, reviewer_research, finance, unrelated = [
        Principal.from_user({'username': name, 'role': role, 'department': department})
        for name, role, department in users
    ]
    for user, kind, department in [(reviewer_sales, 'department', 'sales'), (reviewer_research, 'department', 'research'),
                                   (finance, 'finance', ''), (admin, 'central', '')]:
        workflow.save_grant(admin, username=user.username, kind=kind, department=department, enabled=True)
    config = workflow.save_process(admin, mode='department', approver=finance.username, expected_revision=0)
    assert workflow.configuration(admin)['process'] == config
    workflow.save_department_reviewer(admin, department='sales', approver=reviewer_sales.username,
                                      expected_revision=0)
    workflow.save_department_reviewer(admin, department='research', approver=reviewer_research.username,
                                      expected_revision=0)
    values = {'amount': Decimal('0.01'), 'expense_type': '出差', 'expense_date': date(2026, 12, 8),
              'description': '拜访客户', 'idempotency_key': 'company-process'}
    east, _ = workflow.submit(sales, **values)
    west, _ = workflow.submit(research, **values)
    assert [step['approver'] for step in east['steps']] == [reviewer_sales.username, finance.username]
    assert [step['approver'] for step in west['steps']] == [reviewer_research.username, finance.username]
    assert not workflow.list_requests(finance)
    with pytest.raises(job_roles.Conflict):
        workflow.save_process(admin, mode='central', approver=admin.username, expected_revision=0)
    for actor in (admin, unrelated, reviewer_research, finance, sales):
        with pytest.raises(workflow.Forbidden):
            workflow.decide(actor, east['id'], decision='approve', expected_step=1, note='')
    workflow.save_process(admin, mode='central', approver=admin.username, expected_revision=config['revision'])
    assert workflow.decide(reviewer_sales, east['id'], decision='approve', expected_step=1, note='')['status'] == 'pending'
    assert workflow.decide(finance, east['id'], decision='approve', expected_step=2, note='')['status'] == 'approved'
    central, _ = workflow.submit(research, **{**values, 'idempotency_key': 'central-process'})
    assert [step['approver'] for step in central['steps']] == [admin.username]
    with pytest.raises(workflow.Forbidden):
        workflow.decide(reviewer_research, central['id'], decision='approve', expected_step=1, note='')
    assert workflow.decide(admin, central['id'], decision='approve', expected_step=1, note='')['status'] == 'approved'
