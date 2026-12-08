"""Explicit additional department assignments for existing accounts."""

from app.common import department_directory, job_roles
from app.common.departments import canonical_department


def roster():
    with job_roles.connection() as conn:
        rows = conn.execute('SELECT username, department, department_ids, auth_version FROM users ORDER BY username').fetchall()
        return [dict(row) for row in rows]


def assign(username, department_ids, expected_auth_version, actor):
    available = {item['key'] for item in department_directory.list_departments()}
    selected = {key.strip() for key in department_ids}
    if not selected.issubset(available):
        raise ValueError('请选择有效的兼任部门。')
    with job_roles.connection() as conn:
        conn.execute('LOCK TABLE users IN SHARE ROW EXCLUSIVE MODE')
        job_roles.verify_actor(conn, actor)
        row = conn.execute('SELECT username, department, department_ids, auth_version FROM users WHERE username = %s',
                           (username,)).fetchone()
        if not row:
            raise job_roles.Missing('账号不存在。')
        if row['auth_version'] != expected_auth_version:
            raise job_roles.Conflict('账号归属已变化，请重新读取。')
        primary = canonical_department(row['department'])
        if selected and not primary:
            raise ValueError('请先为该账号分配主部门。')
        normalized = sorted({canonical_department(key) for key in selected} - {primary})
        before = list(row['department_ids'])
        result = dict(row)
        if normalized != before:
            updated = conn.execute('UPDATE users SET department_ids = %s, auth_version = auth_version + 1 '
                                   'WHERE username = %s RETURNING auth_version', (normalized, username)).fetchone()
            result.update(department_ids=normalized, auth_version=updated['auth_version'])
        return result, before
