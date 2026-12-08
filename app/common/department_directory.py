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
    return [
        {"key": key, "name": name}
        for key, name in sorted(entries.items(), key=lambda item: (_name_token(item[1]), item[0]))
    ]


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
