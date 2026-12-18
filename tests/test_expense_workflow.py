from datetime import date
from decimal import Decimal
from threading import Barrier
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.agents.contracts import Principal
from app.approval import attachments, workflow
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
    from io import BytesIO
    from PIL import Image
    image = BytesIO()
    Image.new('RGB', (2, 2)).save(image, format='PNG')
    with pytest.raises(ValueError):
        attachments.stage(employee, 'receipt.pdf', image.getvalue())
    ticket = attachments.stage(employee, 'receipt.png', image.getvalue())
    own = [ticket['id']]
    foreign = attachments.stage(outsider, 'private.png', image.getvalue())
    with pytest.raises(ValueError):
        workflow.submit(employee, **values, attachment_ids=own + [foreign['id']])
    assert workflow.list_requests(employee, view='own') == []
    submitted, created = workflow.submit(employee, **values, attachment_ids=own)
    assert created
    assert submitted['status'] == 'pending' and submitted['current_approver'] == first.username
    replay, created = workflow.submit(employee, **values, attachment_ids=own)
    assert not created and replay['id'] == submitted['id']
    with pytest.raises(job_roles.Conflict):
        workflow.submit(employee, **values)
    with pytest.raises(job_roles.Missing):
        attachments.remove(employee, ticket['id'])
    for person in (admin, second, outsider):
        with pytest.raises(job_roles.Missing):
            attachments.read(person, submitted['id'], ticket['id'])
    assert attachments.read(first, submitted['id'], ticket['id'])['content'] == image.getvalue()
    assert workflow.read_submission(employee, values['idempotency_key'])['id'] == submitted['id']
    assert workflow.read_request(employee, submitted['id'])['applicant'] == employee.username
    assert not workflow.read_request(first, submitted['id'])['can_decide']
    with pytest.raises(job_roles.Missing):
        workflow.read_request(outsider, submitted['id'])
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
    with pytest.raises(job_roles.Missing):
        attachments.read(first, submitted['id'], ticket['id'])
    assert attachments.read(second, submitted['id'], ticket['id'])['content'] == image.getvalue()
    assert not workflow.applicant_decisions(outsider, submitted['id'])
    assert workflow.applicant_decisions(employee, submitted['id'])[0]['steps'][0]['note'] == '已核对'
    assert workflow.list_requests(second)[0]['can_decide']
    [processed] = workflow.list_requests(first, view='handled')
    assert processed['id'] == submitted['id'] and processed['status'] == 'pending'
    assert processed['handled_step'] == 1
    assert workflow.list_requests(first, view='handled', expense_type='差旅', search='合成')[0]['id'] == submitted['id']
    assert not workflow.list_requests(first, view='handled', expense_type='其他')
    assert not workflow.list_requests(first, view='handled', search='不存在的用途')
    assert [step['note'] for step in processed['steps']] == ['已核对']
    assert not processed['can_decide'] and not processed['can_withdraw']
    assert processed['current_approver'] is None
    assert workflow.list_requests(second, view='handled') == []
    final = workflow.decide(second, submitted['id'], decision='approve', expected_step=2, note='财务通过')
    assert final['status'] == 'approved' and [step['status'] for step in final['steps']] == ['approved', 'approved']
    assert workflow.list_requests(employee)[0]['status'] == 'approved'
    assert attachments.read(employee, submitted['id']) == [ticket]
    with pytest.raises(job_roles.Missing):
        attachments.read(second, submitted['id'], ticket['id'])

    [processed] = workflow.list_requests(first, view='handled')
    assert processed['status'] == 'approved'
    assert len(processed['steps']) == 1
    assert workflow.list_requests(second, view='handled')[0]['handled_step'] == 2
    withdrawn, _ = workflow.submit(employee, **{**values, 'idempotency_key': 'workflow-withdrawn'})
    workflow.decide(employee, withdrawn['id'], decision='withdraw', expected_step=1, note='')
    declined, _ = workflow.submit(employee, **{**values, 'idempotency_key': 'workflow-declined'})
    workflow.decide(first, declined['id'], decision='reject', expected_step=1, note='缺少用途说明')
    assert [row['id'] for row in workflow.list_requests(first, view='handled')] == [declined['id'], submitted['id']]
    assert workflow.list_requests(first, offset=1, view='handled')[0]['id'] == submitted['id']
    with pytest.raises(workflow.Forbidden):
        workflow.list_requests(outsider, view='handled')

    workflow.save_grant(admin, username=first.username, kind='finance', department='', enabled=True)
    workflow.save_grant(admin, username=first.username, kind='department', department='east', enabled=False)
    assert workflow.access(first)['can_review']
    assert workflow.list_requests(first, view='handled') == []

    with alert_pg() as conn:
        conn.execute('UPDATE users SET department = %s, auth_version = auth_version + 1 WHERE username = %s',
                     ('west', second.username))
    with pytest.raises(workflow.Forbidden):
        workflow.list_requests(second, view='handled')
    transferred = Principal.from_user(auth.get_user(second.username))
    assert workflow.access(transferred)['can_review']
    assert workflow.list_requests(transferred, view='handled') == []
