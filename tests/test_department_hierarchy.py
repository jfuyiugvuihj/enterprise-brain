from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from app.common import department_directory
from app.common.identity import Principal
from test_alert_scan_scope import alert_pg


def test_concurrent_parent_changes_cannot_make_a_cycle(alert_pg, monkeypatch):
    from psycopg.rows import tuple_row

    def connect():
        connection = alert_pg()
        connection.row_factory = tuple_row
        return connection

    monkeypatch.setattr(department_directory, '_connection', connect)
    manager = Principal.from_user({'username': 'hierarchy-test-admin', 'role': 'admin'})
    with alert_pg() as connection:
        connection.execute('INSERT INTO users (username,password_hash,role) VALUES (%s,%s,%s)',
                           (manager.username, 'fixture', 'admin'))
    parent = department_directory.save_department('集团试例')['key']
    child = department_directory.save_department('门店试例')['key']
    start = Barrier(2, timeout=10)

    def reparent(keys):
        start.wait()
        try:
            department_directory.set_parent(*keys, expected_parent_key=None, actor=manager)
        except department_directory.DepartmentConflict:
            return False
        return True

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(reparent, [(parent, child), (child, parent)])) == [False, True]
    entries = {item['key']: item for item in department_directory.list_departments()}
    assigned = next(key for key in (parent, child) if entries[key].get('parent_key'))
    other = entries[assigned]['parent_key']
    assert not entries[other].get('parent_key')
    with pytest.raises(department_directory.DepartmentConflict):
        department_directory.set_parent(assigned, None, expected_parent_key=None, actor=manager)
    assert department_directory.set_parent(assigned, None, expected_parent_key=other, actor=manager)[0]['parent_key'] is None
