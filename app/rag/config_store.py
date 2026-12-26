"""Versioned runtime configuration for HNSW candidate width."""
import os
from contextlib import contextmanager
from contextvars import ContextVar

from app.db.connection import ConnectPolicy, connect_with_policy

MIN_VALUE = 1
MAX_VALUE = 1000
PINNED_CONFIG: ContextVar[dict | None] = ContextVar("pinned_retrieval_config", default=None)
_COLUMNS = "revision,value,previous_revision,previous_value,action,source_revision,actor,created_at"
_TABLE = "retrieval_config_revisions"


class ConfigUnavailable(Exception):
    pass


class ConfigConflict(Exception):
    pass


class ConfigRevisionMissing(Exception):
    pass


def _baseline():
    from app.rag.pg_store import ENV_HNSW_EF_SEARCH, configured_hnsw_ef_search

    value = configured_hnsw_ef_search(os.environ)
    raw = os.environ.get(ENV_HNSW_EF_SEARCH, "")
    try:
        source = "environment" if int(raw) == value else "default"
    except ValueError:
        source = "default"
    return {"revision": 0, "value": value, "source": source}


@contextmanager
def _connection():
    import psycopg

    url = os.getenv("DATABASE_URL", "").strip()
    if not url:
        raise ConfigUnavailable("retrieval_config_store_unavailable")
    try:
        with connect_with_policy(url, policy=ConnectPolicy(connect_timeout=2)) as connection:
            yield connection
    except (psycopg.Error, ImportError) as exc:
        raise ConfigUnavailable("retrieval_config_store_unavailable") from exc


def _recent(connection, limit):
    result = connection.execute(
        f"SELECT {_COLUMNS} FROM {_TABLE} ORDER BY revision DESC LIMIT %s", (limit,),
    ).fetchall()
    return [dict(zip(_COLUMNS.split(","), row)) for row in result]


def _effective(rows, baseline):
    if not rows:
        return baseline
    current = rows[0]
    return {"revision": current["revision"], "value": current["value"], "source": current["action"]}


def snapshot():
    pinned = PINNED_CONFIG.get()
    if pinned is not None:
        return pinned
    baseline = _baseline()
    if not os.getenv("DATABASE_URL", "").strip():
        return baseline
    try:
        with _connection() as connection:
            return _effective(_recent(connection, 1), baseline)
    except ConfigUnavailable:
        return {**baseline, "source": "environment_fallback"}


@contextmanager
def pin_retrieval_config(value=None):
    token = PINNED_CONFIG.set(snapshot() if value is None else value)
    try:
        yield PINNED_CONFIG.get()
    finally:
        PINNED_CONFIG.reset(token)


def read_config():
    with _connection() as connection:
        history = _recent(connection, None)
    return {"active": _effective(history, _baseline()), "history": history, "min": MIN_VALUE, "max": MAX_VALUE}


def change_config(*, expected_revision, actor, value=None, target_revision=None):
    with _connection() as connection:
        connection.execute(f"LOCK TABLE {_TABLE} IN SHARE ROW EXCLUSIVE MODE")
        current = _effective(_recent(connection, 1), _baseline())
        if current["revision"] != expected_revision:
            raise ConfigConflict("retrieval_config_revision_changed")
        action = "publish"
        if target_revision is not None:
            action = "rollback"
            if target_revision == 0:
                row = connection.execute(
                    f"SELECT previous_value FROM {_TABLE} ORDER BY revision LIMIT 1",
                ).fetchone()
            else:
                row = connection.execute(
                    f"SELECT value FROM {_TABLE} WHERE revision = %s", (target_revision,),
                ).fetchone()
            if not row:
                raise ConfigRevisionMissing("retrieval_config_revision_not_found")
            value = row[0]
        if type(value) is not int or not MIN_VALUE <= value <= MAX_VALUE:
            raise ValueError("retrieval_config_value_out_of_range")
        revision = connection.execute(
            f"INSERT INTO {_TABLE} (value,previous_revision,previous_value,action,source_revision,actor) "
            "VALUES (%s,%s,%s,%s,%s,%s) RETURNING revision",
            (value, current["revision"], current["value"], action, target_revision, actor),
        ).fetchone()[0]
    return {"revision": revision, "value": value, "source": action}
