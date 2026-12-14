"""Editable labels for stable department keys used by account and resource scopes."""

import os
import unicodedata
from contextlib import contextmanager
from uuid import uuid4

import psycopg

from app.common.departments import department_aliases
from app.db.connection import ConnectPolicy, connect_with_policy


class DirectoryUnavailable(Exception):
    pass


class DepartmentConflict(Exception):
    pass


class DepartmentMissing(Exception):
    pass


@contextmanager
def _connection():
    url = os.getenv("DATABASE_URL", "").strip()
    if not url:
        raise DirectoryUnavailable
    try:
        connection = connect_with_policy(url, policy=ConnectPolicy(connect_timeout=2))
    except (psycopg.Error, ValueError) as exc:
        raise DirectoryUnavailable from exc
    try:
        with connection:
            yield connection
    except psycopg.Error as exc:
        raise DirectoryUnavailable from exc


def _name_token(name):
    return unicodedata.normalize("NFKC", name).strip().casefold()


def _entries(connection):
    legacy = connection.execute("""
        SELECT btrim(department) FROM users WHERE department IS NOT NULL
        UNION
        SELECT btrim(department) FROM documents WHERE department IS NOT NULL
    """).fetchall()
    entries = {key.strip(): key.strip() for (key,) in legacy if key.strip()}
    entries.update({key: key for key in department_aliases().values()})
    entries.update(connection.execute("SELECT scope_key, display_name FROM department_directory").fetchall())
    return entries


def list_departments():
    with _connection() as connection:
        entries = _entries(connection)
        parents = _parent_keys(connection)
    return [
        {"key": key, "name": name, **({"parent_key": parents[key]} if key in parents else {})}
        for key, name in sorted(entries.items(), key=lambda item: (_name_token(item[1]), item[0]))
    ]


def display_names_for(keys):
    try:
        with _connection() as connection:
            rows = connection.execute('SELECT scope_key, display_name FROM department_directory WHERE scope_key = ANY(%s)',
                                      (list(keys),)).fetchall()
    except DirectoryUnavailable:
        rows = []
    names = dict(rows)
    return [{'key': key, 'name': names.get(key, key)} for key in keys]


def display_name_for(key):
    if not key:
        return key
    try:
        with _connection() as connection:
            row = connection.execute(
                "SELECT display_name FROM department_directory WHERE scope_key = %s", (key.strip(),),
            ).fetchone()
    except DirectoryUnavailable:
        return key
    return row[0] if row else key


def save_department(name, *, key=None, expected_name=None):
    name = name.strip()
    token = _name_token(name)
    if not token or any(unicodedata.category(char).startswith("C") for char in name):
        raise ValueError("请输入有效的部门名称。")

    with _connection() as connection:
        # Serialize directory writes, including the first rename of a legacy key.
        connection.execute("LOCK TABLE department_directory IN SHARE ROW EXCLUSIVE MODE")
        entries = _entries(connection)
        if key is not None:
            if key not in entries:
                raise DepartmentMissing("该部门已不在目录中，请刷新后重试。")
            if entries[key] != expected_name:
                raise DepartmentConflict("部门名称已被更新，请刷新后重试。")
            if entries[key] == name:
                return {"key": key, "name": name}

        reserved = (set(entries) | set(department_aliases())) - {key}
        reserved.update(label for other, label in entries.items() if other != key)
        if any(token == _name_token(value) for value in reserved):
            raise DepartmentConflict("该部门名称已存在，请使用其他名称。")
        if key is None:
            key = f"dept-{uuid4().hex}"

        connection.execute("""
            INSERT INTO department_directory (scope_key, display_name, name_token)
            VALUES (%s, %s, %s)
            ON CONFLICT (scope_key) DO UPDATE
            SET display_name = EXCLUDED.display_name, name_token = EXCLUDED.name_token
        """, (key, name, token))
    return {"key": key, "name": name}


class DirectoryActorChanged(PermissionError):
    pass


def _parent_keys(connection):
    return dict(connection.execute('SELECT scope_key, parent_key FROM department_directory WHERE parent_key IS NOT NULL').fetchall())


def _check_parent_chain(parents, key, parent_key):
    ancestors = {key}
    while parent_key is not None:
        if parent_key in ancestors:
            raise DepartmentConflict('上级部门不能是当前部门或它的下属部门。')
        ancestors.add(parent_key)
        parent_key = parents.get(parent_key)


def set_parent(key, parent_key, *, expected_parent_key, actor):
    with _connection() as connection:
        connection.execute('LOCK TABLE department_directory IN SHARE ROW EXCLUSIVE MODE')
        user = connection.execute('SELECT role, status, auth_version, must_change_password FROM users '
                                  'WHERE username = %s FOR SHARE', (actor.username,)).fetchone()
        if not user or user != ('admin', 'active', actor.auth_version, False):
            raise DirectoryActorChanged
        entries = _entries(connection)
        if key not in entries or (parent_key is not None and parent_key not in entries):
            raise DepartmentMissing('部门不存在，请刷新后重试。')
        parents = _parent_keys(connection)
        current_parent = parents.get(key)
        if current_parent != expected_parent_key:
            raise DepartmentConflict('上级部门已变化，请刷新后重试。')
        _check_parent_chain(parents, key, parent_key)
        if current_parent != parent_key:
            for scope_key in (parent_key, key):
                if scope_key is not None:
                    connection.execute('INSERT INTO department_directory (scope_key, display_name) '
                                       'VALUES (%s, %s) ON CONFLICT (scope_key) DO NOTHING',
                                       (scope_key, entries[scope_key]))
            connection.execute('UPDATE department_directory SET parent_key = %s WHERE scope_key = %s',
                               (parent_key, key))
    return {'key': key, 'parent_key': parent_key}, current_parent
