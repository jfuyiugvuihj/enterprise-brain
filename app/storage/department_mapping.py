"""Published row-to-department assignments for registered dataset versions."""

import hashlib
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import psycopg
from psycopg.rows import tuple_row
from psycopg.types.json import Jsonb


class MappingUnavailable(RuntimeError):
    pass


class MappingConflict(ValueError):
    pass


@contextmanager
def _connection(*, write=False):
    store = _postgres_store()
    if store is None:
        raise MappingUnavailable('部门映射存储未就绪。')
    try:
        connection = store._connect(read=not write)
    except (ValueError, psycopg.Error) as exc:
        raise MappingUnavailable('部门映射存储未就绪。') from exc
    try:
        with connection.transaction(), connection.cursor(row_factory=tuple_row) as cursor:
            yield cursor
    except psycopg.Error as exc:
        raise MappingUnavailable('部门映射读取或保存失败。') from exc
    finally:
        store._close(connection)


def _postgres_store():
    from app.storage.datasets import PostgresDatasetTableStore, dataset_registry

    store = dataset_registry.store
    return store if isinstance(store, PostgresDatasetTableStore) else None


def source_value(value):
    if pd.isna(value):
        return ''
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def inspect_frames(path, column=''):
    """Read all workbook sheets for publication and raw-byte checks."""
    from app.tools.excel import load_excel

    if Path(path).suffix.lower() == '.csv':
        frame = load_excel(str(path), text_columns=(column,)) if column else load_excel(str(path))
        return [str(name) for name in frame.columns], [frame]
    with pd.ExcelFile(path, engine='openpyxl') as workbook:
        frames = []
        for sheet in workbook.sheet_names:
            options = {'keep_default_na': False, 'dtype': {column: object}} if column else {}
            frame = workbook.parse(sheet, **options)
            frame.attrs['sheet_name'] = sheet
            frames.append(frame)
    return list(dict.fromkeys(str(name) for frame in frames for name in frame.columns)), frames


def load_rows(path, *, mapping, query='', text_columns=()):
    from app.tools.excel import load_excel

    if mapping and mapping['column'] not in text_columns:
        text_columns = (*text_columns, mapping['column'])
    options = {'query': query} if query else {}
    if text_columns:
        options['text_columns'] = text_columns
    return load_excel(str(path), **options)


def _record(connection, version_id):
    row = connection.execute('''
        SELECT revision, mapping, published_at FROM dataset_department_mappings
        WHERE dataset_version_id = %s
    ''', (version_id,)).fetchone()
    if row is None:
        return None
    return {**row[1], 'revision': row[0], 'published_at': row[2]}


def read_mapping(version_id):
    with _connection() as connection:
        return _record(connection, version_id)


def mapping_for_path(path, *, version_id=None, enforce_dataset_grant=False):
    """Find the mapping for the actual immutable bytes the caller selected."""
    if _postgres_store() is None:
        return None
    with _connection() as connection:
        rows = connection.execute('''
            SELECT v.dataset_version_id, v.content_sha256, d.department_ids, v.department_ids,
                   EXISTS (SELECT 1 FROM dataset_versions prior
                       JOIN dataset_department_mappings previous USING (dataset_version_id)
                       WHERE prior.dataset_id = v.dataset_id AND prior.version_number < v.version_number)
            FROM dataset_versions v JOIN datasets d USING (dataset_id)
            WHERE v.storage_key = %s AND (%s::text IS NULL OR v.dataset_version_id = %s)
            LIMIT 2
        ''', (str(Path(path).resolve()), version_id, version_id)).fetchall()
        if not rows:
            return {} if version_id else None
        if len(rows) > 1:
            return {}
        matched_version, digest, current_departments, historical_departments, requires_mapping = rows[0]
        entry = _record(connection, matched_version)
    if entry is None:
        return {} if requires_mapping else None
    with open(path, 'rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != digest:
            return {}
    if enforce_dataset_grant and not entry['grant_access']:
        from app.common.departments import canonical_department

        entry['dataset_departments'] = (
            {canonical_department(key) for key in current_departments}
            & {canonical_department(key) for key in historical_departments}
        )
    return {**entry, 'dataset_version_id': matched_version}


def shared_departments(version_id):
    if not version_id or _postgres_store() is None:
        return set()
    try:
        entry = read_mapping(version_id)
    except MappingUnavailable:
        return set()
    return set(entry['values'].values()) if entry and entry['grant_access'] else set()


def rejected_older_output(version_id, created_at):
    if not version_id or _postgres_store() is None:
        return False
    try:
        entry = read_mapping(version_id)
    except MappingUnavailable:
        return True
    if not entry:
        return False

    try:
        timestamp = datetime.fromisoformat(str(created_at))
    except ValueError:
        return True
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)
    return timestamp < entry['published_at']


def observation_allowed(version_id, revision):
    if not version_id or _postgres_store() is None:
        return True
    try:
        entry = read_mapping(version_id)
    except MappingUnavailable:
        return False
    return (entry['revision'] if entry else 0) == (revision or 0)


def save_mapping(record, revision, mapping):
    with _connection(write=True) as connection:
        current = connection.execute('''
            SELECT current_version_id FROM datasets WHERE dataset_id = %s FOR UPDATE
        ''', (record.dataset_id,)).fetchone()
        if not current or current[0] != record.version_id:
            raise MappingConflict('数据文件版本已变化，请刷新后重试。')
        previous = _record(connection, record.version_id)
        if revision != (previous['revision'] if previous else 0):
            raise MappingConflict('部门映射已变化，请刷新后重试。')
        if previous and all(previous.get(key) == value for key, value in mapping.items()):
            return
        connection.execute('''
            INSERT INTO dataset_department_mappings (dataset_version_id, revision, mapping)
            VALUES (%s, %s, %s)
            ON CONFLICT (dataset_version_id) DO UPDATE SET
                revision = EXCLUDED.revision, mapping = EXCLUDED.mapping, published_at = now()
        ''', (record.version_id, revision + 1, Jsonb(mapping)))
