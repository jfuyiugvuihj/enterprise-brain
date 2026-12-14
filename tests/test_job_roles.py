import pytest
from fastapi import HTTPException
from types import SimpleNamespace
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from app.api.v1 import auth as api
from app.common import auth
from app.common import job_roles
from app.common.identity import Principal
from test_alert_scan_scope import alert_pg


def test_posting_job_role_requires_account_management(monkeypatch):
    def deny(*args, **kwargs):
        raise HTTPException(status_code=403)

    monkeypatch.setattr(api, 'authorize_request', deny)
    body = api.JobRoleCreate(name='店长', role='manager')
    with pytest.raises(HTTPException) as error:
        api.create_job_role(body, SimpleNamespace())
    assert error.value.status_code == 403


def test_create_account_accepts_the_directory_role_key(monkeypatch):
    monkeypatch.setattr(api, 'authorize_request', lambda *args, **kwargs: None)
    monkeypatch.setattr(api, 'principal_from_request', lambda request: 'actor')
    monkeypatch.setattr(api.audit_log, 'record_audit', lambda *args, **kwargs: None)
    calls = []

    def create(username, password, **options):
        calls.append((username, password, options))
        return True, '创建成功'

    monkeypatch.setattr(auth, 'create_user', create)
    body = api.CreateUserRequest(username='test-manager', password='secret0', department='sales',
                                 job_role_id='job-store-manager')
    assert api.create_user(body, SimpleNamespace())['status'] == 'ok'
    assert calls[0][2]['job_role_id'] == 'job-store-manager'
    assert calls[0][2]['department'] == 'sales'


def test_concurrent_job_assignments_keep_one_administrator(alert_pg, monkeypatch):
    monkeypatch.setattr(auth, '_using_memory_store', lambda: False)
    monkeypatch.setattr(auth, '_get_conn', alert_pg)
    names = ('job-test-admin-east', 'job-test-admin-west')
    with alert_pg() as connection:
        for name in names:
            connection.execute('INSERT INTO users (username,password_hash,role,department) '
                               'VALUES (%s,%s,%s,%s)', (name, 'fixture', 'admin', name))
    actors = [Principal.from_user({'username': name, 'department': name, 'role': 'admin'}) for name in names]
    job = job_roles.create('Store Manager Race Fixture', 'manager', actors[0])
    start = Barrier(2, timeout=10)

    def demote(actor):
        start.wait()
        try:
            updated, previous = job_roles.assign(actor.username, job['id'], 0, actor)
            return updated['auth_version'] == 1 and previous['role'] == 'admin'
        except auth.LastAdministratorError:
            return False

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(demote, actors))
        assert sorted(outcomes) == [False, True]
        with alert_pg() as connection:
            rows = connection.execute('SELECT role,auth_version FROM users WHERE username = ANY(%s)',
                                      (list(names),)).fetchall()
        assert sorted((row['role'], row['auth_version']) for row in rows) == [('admin', 0), ('manager', 1)]
    finally:
        with alert_pg() as connection:
            connection.execute('DELETE FROM users WHERE username = ANY(%s)', (list(names),))
            connection.execute('DELETE FROM job_roles WHERE id = %s', (job['id'],))
