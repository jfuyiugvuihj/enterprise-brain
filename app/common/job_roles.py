"""Company job names mapped to the existing account permission roles."""

import unicodedata
from contextlib import contextmanager
from uuid import uuid4

import psycopg

from app.common import auth
from app.common.permissions import CREATABLE_ROLES


class Conflict(ValueError):
    pass


class Missing(ValueError):
    pass


class ActorChanged(PermissionError):
    pass


@contextmanager
def connection():
    if auth._using_memory_store():
        raise auth.UserStoreUnavailable('job roles')
    try:
        with auth._get_conn() as conn:
            yield conn
    except psycopg.errors.UniqueViolation as exc:
        raise Conflict('岗位名称已存在。') from exc
    except psycopg.Error as exc:
        raise auth.UserStoreUnavailable('job roles') from exc


def verify_actor(conn, actor):
    if actor is None:
        raise ActorChanged
    row = conn.execute('SELECT role, status, auth_version, must_change_password FROM users '
                       'WHERE username = %s FOR SHARE', (actor.username,)).fetchone()
    if not row or row['role'] != 'admin' or row['status'] != 'active' or row['must_change_password'] or row['auth_version'] != actor.auth_version:
        raise ActorChanged


def role_in_connection(conn, job_role_id):
    row = conn.execute('SELECT id, name, role FROM job_roles WHERE id = %s', (job_role_id,)).fetchone()
    if not row:
        raise Missing('岗位不存在，请刷新后重试。')
    return dict(row)


def _valid_name(name):
    name = name.strip()
    key = unicodedata.normalize('NFKC', name).strip().casefold()
    if not key or any(unicodedata.category(character)[0] == 'C' for character in name):
        raise ValueError('请输入有效的岗位名称。')
    return name, key


def directory():
    with connection() as conn:
        roles = conn.execute('SELECT id, name, role, description FROM job_roles ORDER BY name_key, id').fetchall()
        assigned = conn.execute('SELECT username, job_role_id, auth_version, department, role FROM users ORDER BY username').fetchall()
        return {'job_roles': [dict(row) for row in roles], 'assignments': [dict(row) for row in assigned]}


def name_for(username):
    try:
        with connection() as conn:
            result = conn.execute('SELECT j.name FROM job_roles j JOIN users u ON j.id = u.job_role_id '
                                  'WHERE u.username = %s', (username,)).fetchone()
    except auth.UserStoreUnavailable:
        return None
    return result['name'] if result else None


def create(name, role, actor, *, description=''):
    name, key = _valid_name(name)
    if role not in CREATABLE_ROLES:
        raise ValueError('请选择有效的权限角色。')
    with connection() as conn:
        verify_actor(conn, actor)
        row = conn.execute('INSERT INTO job_roles (id, name, name_key, role, description) VALUES (%s, %s, %s, %s, %s) '
                           'RETURNING id, name, role, description',
                           (f'job-{uuid4().hex}', name, key, role, description.strip())).fetchone()
        return dict(row)


def rename(job_role_id, name, expected_name, actor, *, description=None, expected_description=None):
    name, key = _valid_name(name)
    if description is not None and expected_description is None:
        raise ValueError('请重新读取岗位职责后再保存。')
    with connection() as conn:
        verify_actor(conn, actor)
        row = conn.execute('UPDATE job_roles SET name = %s, name_key = %s, description = COALESCE(%s, description) '
                           'WHERE id = %s AND name = %s AND description = COALESCE(%s, description) '
                           'RETURNING id, name, role, description',
                           (name, key, description.strip() if description is not None else None,
                            job_role_id, expected_name, expected_description)).fetchone()
        if row is None:
            role_in_connection(conn, job_role_id)
            raise Conflict('岗位信息已更新，请重新读取。')
        return dict(row)


def require_department(role, department):
    if role == 'manager' and not str(department or '').strip():
        raise ValueError('部门负责人需要先分配部门。')


def assign(username, job_role_id, expected_auth_version, actor):
    with connection() as conn:
        conn.execute('LOCK TABLE users IN SHARE ROW EXCLUSIVE MODE')
        verify_actor(conn, actor)
        target = conn.execute('SELECT username, role, status, department, job_role_id, auth_version '
                              'FROM users WHERE username = %s', (username,)).fetchone()
        if not target:
            raise Missing('用户不存在。')
        if target['auth_version'] != expected_auth_version:
            raise Conflict('账号权限已变化，请重新读取。')
        role = role_in_connection(conn, job_role_id)['role']
        require_department(role, target['department'])
        auth._guard_last_administrator(target, conn, role=role)
        changed = target['job_role_id'] != job_role_id or target['role'] != role
        if changed:
            conn.execute('UPDATE users SET job_role_id = %s, role = %s, auth_version = auth_version + 1 '
                         'WHERE username = %s', (job_role_id, role, username))
        result = {key: target[key] for key in ('username', 'department', 'auth_version')}
        result.update(job_role_id=job_role_id, role=role, changed=changed, auth_version=target['auth_version'] + changed)
        return result, {'job_role_id': target['job_role_id'], 'role': target['role']}
