"""Explicit persistence adapters for resource metadata and execution traces.

The local adapter is intentionally atomic and suitable for offline development. The
PostgreSQL adapter is selected explicitly through ``PERSISTENCE_BACKEND=postgres`` and
surfaces write errors instead of silently falling back after a configured database
fails.

R84 cross-process scope, residual limit included: ``JsonPersistenceAdapter`` wraps its
whole read-modify-write in a host-local advisory lock, so two API processes on one
machine can no longer rewrite the document from stale views and silently drop each
other's records. Advisory locks are unreliable on shared filesystems -- NFS and
SMB/CIFS servers may hand the same lock to two clients at once -- so this guard is
host-local and is not cross-machine safe; a journal placed on a network share still
needs the PostgreSQL backend.
"""
from __future__ import annotations

from collections.abc import Mapping
from contextlib import closing, contextmanager, ExitStack
from contextvars import ContextVar
from dataclasses import dataclass, replace
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile
from threading import RLock
import time
from typing import Any, Callable


class PersistenceWriteError(RuntimeError):
    """A configured persistence backend failed to store a record."""


def _json_value(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)


DEFAULT_LOCK_TIMEOUT_SECONDS = 5.0
#: One byte is enough for an advisory lock; the region is never read or written.
_LOCK_REGION_BYTES = 1

try:  # pragma: no cover - the leg chosen by the interpreter's platform
    import msvcrt
except ImportError:  # pragma: no cover - POSIX hosts have no msvcrt
    msvcrt = None  # type: ignore[assignment]

try:  # pragma: no cover - the leg chosen by the interpreter's platform
    import fcntl
except ImportError:  # pragma: no cover - Windows hosts have no fcntl
    fcntl = None  # type: ignore[assignment]


def _acquire_region(handle: Any) -> None:
    """Take an exclusive OS lock on an open lock-file handle, failing fast if held.

    ``OSError`` when somebody else already holds the region, which is exactly what the
    bounded retry loop in :meth:`_AdvisoryFileLock.acquire` polls on.
    """
    handle.seek(0)
    if msvcrt is not None:  # pragma: no cover - Windows leg
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, _LOCK_REGION_BYTES)
        return
    if fcntl is not None:  # pragma: no cover - POSIX leg
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return
    raise PersistenceWriteError("no supported advisory locking primitive on this platform")


def _release_region(handle: Any) -> None:
    """Undo :func:`_acquire_region` for the same byte region."""
    handle.seek(0)
    if msvcrt is not None:  # pragma: no cover - Windows leg
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, _LOCK_REGION_BYTES)
        return
    if fcntl is not None:  # pragma: no cover - POSIX leg
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        return
    raise PersistenceWriteError("no supported advisory locking primitive on this platform")


class _AdvisoryFileLock:
    """Host-local exclusive lock on a sidecar file, released by the OS when we die.

    ``msvcrt.locking`` (Windows) and ``fcntl.flock`` with ``LOCK_EX`` (POSIX) are both
    owned by the process that took them, so a holder that is killed leaves nothing to
    reap -- the reason this is preferred over an ``O_EXCL`` sentinel file, where every
    crash site has to be cleaned up by somebody else.

    Honest limits: the lock is advisory, so a writer that never takes it (a hand-edited
    file, another tool) is not kept out, and advisory locking is unreliable on shared
    filesystems such as NFS and SMB/CIFS, where the server can grant the same lock to
    two clients at once. It serializes processes on one host and is not cross-machine
    safe.
    """

    def __init__(self, path: str | Path, timeout: float = DEFAULT_LOCK_TIMEOUT_SECONDS):
        self.path = Path(path)
        self.timeout = max(0.0, float(timeout))
        self._handle: Any = None

    @property
    def locked(self) -> bool:
        return self._handle is not None

    def acquire(self, timeout: float | None = None) -> None:
        """Wait at most ``timeout`` seconds, then fail as ``PersistenceWriteError``.

        There is no unbounded silent wait: giving up raises the same error class every
        other persistence write failure in this module raises.
        """
        if self._handle is not None:
            raise PersistenceWriteError("advisory lock is already held by this instance")
        if msvcrt is None and fcntl is None:
            # Fail before opening anything, so an unsupported platform leaks no handle and
            # does not get the misleading "another process holds it" report below.
            raise PersistenceWriteError("no supported advisory locking primitive on this platform")
        budget = self.timeout if timeout is None else max(0.0, float(timeout))
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            handle = open(self.path, "a+b")
        except OSError as exc:
            raise PersistenceWriteError(f"cannot open persistence lock file: {exc}") from exc
        self._handle = handle
        deadline = time.monotonic() + budget
        delay = 0.001
        while True:
            try:
                _acquire_region(handle)
                return
            except OSError as exc:
                if time.monotonic() >= deadline:
                    self.release()
                    raise PersistenceWriteError(
                        "cannot lock persistence file for writing: another process holds "
                        f"the lock for more than {budget:.3f}s ({exc})"
                    ) from exc
                time.sleep(delay)
                delay = min(delay * 2, 0.02)

    def release(self) -> None:
        """Drop the lock; closing the handle releases it even if the unlock call fails."""
        handle, self._handle = self._handle, None
        if handle is None:
            return
        try:
            _release_region(handle)
        except OSError:  # pragma: no cover - close() below is the backstop
            pass
        finally:
            try:
                handle.close()
            except OSError:  # pragma: no cover - nothing left to clean up
                pass

    def __enter__(self) -> "_AdvisoryFileLock":
        self.acquire()
        return self

    def __exit__(self, *_exc_info: Any) -> bool:
        self.release()
        return False


def _replace_document(source: str, target: Path) -> None:
    """Swap the finished temp file onto the document with one atomic rename.

    Windows refuses ``os.replace`` with ``PermissionError`` for as long as any other
    handle still has the target open -- which is ordinary on the shipped multi-process
    topology (``deploy/start_workers.ps1`` starts ``-Workers 3``), and also what a file
    scanner does to the document a previous replace just created. The rename either
    happened or it did not, so a short bounded retry cannot duplicate or interleave a
    write: the swap stays atomic and the bytes on disk stay exactly as ``_write``
    produced them. A vanished source means the rename did land, which is success.
    """
    delay = 0.005
    for attempt in range(6):
        try:
            os.replace(source, target)
            return
        except PermissionError:
            if not os.path.exists(source):
                return
            if attempt == 5:
                raise
            time.sleep(delay)
            delay = min(delay * 2, 0.05)


class JsonPersistenceAdapter:
    """Atomic JSON persistence used when PostgreSQL is intentionally unavailable.

    ``upsert`` is the only method that changes the disk, so it is the only method that
    takes the cross-process advisory lock; ``get`` and ``list`` read one atomic snapshot
    each and never create the sidecar. The lock is host-local: see the module docstring
    for the NFS/SMB limit, which this class does not pretend to solve.
    """

    _OWNER_REQUIRED = {
        "datasets",
        "dataset_versions",
        "artifacts",
        "agent_runs",
        "agent_steps",
        "tool_calls",
        "model_calls",
        "retrieval_traces",
    }

    def __init__(self, path: str | Path, lock_timeout_seconds: float = DEFAULT_LOCK_TIMEOUT_SECONDS):
        """``lock_timeout_seconds`` bounds how long a writer queues behind another process."""
        self.path = Path(path).resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock_path = self.path.parent / f".{self.path.name}.lock"
        self.lock_timeout_seconds = max(0.0, float(lock_timeout_seconds))
        self._lock = RLock()

    def _read(self) -> dict[str, dict[str, dict[str, Any]]]:
        if not self.path.exists():
            return {}
        try:
            value = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
            raise PersistenceWriteError(f"cannot read persistence file: {exc}") from exc
        if not isinstance(value, dict):
            raise PersistenceWriteError("persistence file must contain an object")
        return value

    def _write(self, payload: dict[str, Any]) -> None:
        fd, temporary = tempfile.mkstemp(
            prefix=f".{self.path.name}.",
            suffix=".tmp",
            dir=self.path.parent,
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, sort_keys=True)
                handle.flush()
                os.fsync(handle.fileno())
            _replace_document(temporary, self.path)
        except OSError as exc:
            raise PersistenceWriteError(f"cannot write persistence file: {exc}") from exc
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    def upsert(self, collection: str, record_id: str, record: dict[str, Any]) -> dict[str, Any]:
        collection = str(collection or "").strip()
        record_id = str(record_id or "").strip()
        if not collection or not record_id or not isinstance(record, dict):
            raise ValueError("collection, record_id and record are required")
        if collection in self._OWNER_REQUIRED and not str(record.get("owner_id") or "").strip():
            raise ValueError("owner_id is required for protected records")
        with self._lock:
            with _AdvisoryFileLock(self.lock_path, self.lock_timeout_seconds):
                payload = self._read()
                bucket = payload.setdefault(collection, {})
                if not isinstance(bucket, dict):
                    raise PersistenceWriteError(f"persistence collection is invalid: {collection}")
                bucket[record_id] = dict(record)
                self._write(payload)
        return dict(record)

    def get(self, collection: str, record_id: str) -> dict[str, Any] | None:
        with self._lock:
            value = self._read().get(collection, {}).get(record_id)
            return dict(value) if isinstance(value, dict) else None

    def list(self, collection: str) -> list[dict[str, Any]]:
        with self._lock:
            bucket = self._read().get(collection, {})
            if not isinstance(bucket, dict):
                return []
            return [dict(value) for value in bucket.values() if isinstance(value, dict)]


@dataclass(frozen=True)
class _PostgresTable:
    table: str
    id_column: str
    columns: tuple[str, ...]
    order_column: str = "created_at"


_TABLES = {
    "datasets": _PostgresTable(
        "datasets",
        "dataset_id",
        (
            "dataset_id",
            "owner_id",
            "filename",
            "department_ids",
            "classification",
            "visibility",
            "storage_key",
            "content_sha256",
            "status",
            "current_version_id",
            "created_at",
            "metadata",
        ),
    ),
    "artifacts": _PostgresTable(
        "artifacts",
        "artifact_id",
        (
            "artifact_id",
            "owner_id",
            "resource_type",
            "resource_id",
            "source_version_id",
            "storage_key",
            "content_sha256",
            "status",
            "expires_at",
            "deleted_at",
            "created_at",
            "metadata",
            "session_id",
            "request_id",
        ),
    ),
    "trace_events": _PostgresTable(
        "trace_events",
        "event_id",
        (
            "event_id",
            "trace_id",
            "request_id",
            "task_id",
            "sequence",
            "event_type",
            "status",
            "owner_id",
            "payload",
            "created_at",
        ),
    ),
    "agent_runs": _PostgresTable(
        "agent_runs",
        "agent_run_id",
        (
            "agent_run_id",
            "owner_id",
            "request_id",
            "trace_id",
            "task_id",
            "session_id",
            "worker",
            "status",
            "started_at",
            "completed_at",
            "error_code",
            "metadata",
        ),
    ),
    "agent_steps": _PostgresTable(
        "agent_steps",
        "agent_step_id",
        (
            "agent_step_id",
            "agent_run_id",
            "owner_id",
            "step_id",
            "worker",
            "status",
            "sequence",
            "started_at",
            "completed_at",
            "error_code",
            "input_summary",
            "output_summary",
        ),
    ),
    "tool_calls": _PostgresTable(
        "tool_calls",
        "tool_call_id",
        (
            "tool_call_id",
            "agent_run_id",
            "agent_step_id",
            "owner_id",
            "tool_name",
            "status",
            "request_id",
            "started_at",
            "completed_at",
            "error_code",
            "arguments",
            "result_summary",
        ),
    ),
    "model_calls": _PostgresTable(
        "model_calls",
        "model_call_id",
        (
            "model_call_id",
            "agent_run_id",
            "agent_step_id",
            "owner_id",
            "provider",
            "model_name",
            "status",
            "request_id",
            "started_at",
            "first_token_at",
            "completed_at",
            "queue_wait_ms",
            "duration_ms",
            "input_tokens",
            "output_tokens",
            "error_code",
            "metadata",
            "cached_tokens",
        ),
    ),
    "retrieval_traces": _PostgresTable(
        "retrieval_traces",
        "retrieval_trace_id",
        (
            "retrieval_trace_id",
            "agent_run_id",
            "owner_id",
            "request_id",
            "trace_id",
            "query_hash",
            "index_version_id",
            "filter_snapshot",
            "result_summary",
            "status",
            "created_at",
        ),
    ),
    "audit_events": _PostgresTable(
        "audit_events",
        "event_id",
        (
            "event_id",
            "request_id",
            "actor_username",
            "actor_role",
            "owner_id",
            "action",
            "resource",
            "resource_scope",
            "outcome",
            "reason_code",
            "policy_version",
            "before_summary",
            "after_summary",
            "payload",
            "retention_days",
            "expires_at",
            "created_at",
        ),
    ),
}


# The execution ledger records timing on started_at rather than created_at.
for _name in ("agent_runs", "agent_steps", "tool_calls", "model_calls"):
    _TABLES[_name] = replace(_TABLES[_name], order_column="started_at")


_readers: ContextVar[dict | None] = ContextVar("persistence_readers", default=None)


@contextmanager
def persistence_read_scope():
    """Reuse a connection per store for one synchronous listing, never its results."""
    with ExitStack() as stack:
        token = _readers.set({"stack": stack, "connections": {}})
        try:
            yield
        finally:
            _readers.reset(token)


@contextmanager
def read_connection(factory):
    scope = _readers.get()
    if scope is None:
        connection = factory()
        try:
            yield connection
        finally:
            if hasattr(connection, "close"):
                connection.close()
        return
    connections = scope["connections"]
    if factory not in connections:
        connection = scope["stack"].enter_context(closing(factory()))
        connection.autocommit = True  # each permission check sees current committed data
        connections[factory] = connection
    yield connections[factory]


class PostgresPersistenceAdapter:
    """Small DB-API adapter with deterministic SQL and explicit error propagation."""

    def __init__(self, connection_factory: Callable[[], Any]):
        self.connection_factory = connection_factory

    def _prepare(
        self, collection: str, record_id: str, record: dict[str, Any]
    ) -> tuple[_PostgresTable, dict[str, Any]]:
        """Resolve one write against the table contract, without touching the database.

        Shared by :meth:`upsert` and :meth:`insert_if_absent` on purpose: the two statements
        differ only in what happens when the key is already there, so every other rule -- the
        column set, the owner requirement on protected records, the timestamp defaults -- is
        literally the same code for both. A write that can be refused must not also be a write
        that can skip a check.
        """
        definition = _TABLES.get(collection)
        if definition is None:
            raise ValueError(f"unsupported PostgreSQL collection: {collection}")
        values = dict(record)
        values[definition.id_column] = record_id
        if collection in {
            "datasets",
            "artifacts",
            "trace_events",
            "agent_runs",
            "agent_steps",
            "tool_calls",
            "model_calls",
            "retrieval_traces",
        } and not str(
            values.get("owner_id") or ""
        ).strip():
            raise ValueError("owner_id is required for protected records")
        now = datetime.now(timezone.utc)
        for timestamp_field in ("created_at", "started_at"):
            if timestamp_field in definition.columns and values.get(timestamp_field) is None:
                values[timestamp_field] = now
        return definition, values

    def _statement(
        self, definition: _PostgresTable, values: dict[str, Any], *, overwrite: bool
    ) -> tuple[str, tuple[Any, ...]]:
        """The INSERT and its parameters, with the conflict clause the caller asked for.

        ``overwrite=True`` is the statement this adapter has always built, byte for byte: a key
        that is already there is *updated*, which is how a run's ``agent_runs`` row advances its
        status. ``overwrite=False`` asks the key a different question -- was this row written by
        this call -- which is the only question an append-only row deserves.
        """
        columns = definition.columns
        placeholders = ", ".join(["%s"] * len(columns))
        if not overwrite:
            # The conflict target is named rather than left out on purpose: this table has more
            # than one unique key, and a bare ``ON CONFLICT DO NOTHING`` would swallow a
            # collision on the other one. A second key refusing this row is a different fact,
            # and the caller has to hear it as an error rather than as "already there".
            conflict = f"ON CONFLICT ({definition.id_column}) DO NOTHING"
        else:
            assignments = ", ".join(
                f"{column} = EXCLUDED.{column}"
                for column in columns
                if column != definition.id_column
            )
            conflict = f"ON CONFLICT ({definition.id_column}) DO UPDATE SET {assignments}"
        sql = (
            f"INSERT INTO {definition.table} ({', '.join(columns)}) "
            f"VALUES ({placeholders}) {conflict}"
        )
        params = tuple(
            _json_value(values.get(column, {}))
            if column in {
                "department_ids",
                "metadata",
                "payload",
                "input_summary",
                "output_summary",
                "arguments",
                "result_summary",
                "filter_snapshot",
                "resource_scope",
                "before_summary",
                "after_summary",
            }
            else values.get(column)
            for column in columns
        )
        return sql, params

    def _execute(self, collection: str, sql: str, params: tuple[Any, ...] | list[tuple[Any, ...]],
                 *, batch: bool = False) -> Any:
        """Run a write on one connection and commit only after it succeeds."""
        connection = None
        try:
            connection = self.connection_factory()
            if batch:
                with connection.cursor() as cursor:
                    cursor.executemany(sql, params)
            else:
                cursor = connection.execute(sql, params)
            if hasattr(connection, "commit"):
                connection.commit()
            return cursor
        except Exception as exc:
            if connection is not None and hasattr(connection, "rollback"):
                try:
                    connection.rollback()
                except Exception:
                    pass
            raise PersistenceWriteError(f"{collection} write failed: {exc}") from exc
        finally:
            if connection is not None and hasattr(connection, "close"):
                connection.close()

    def upsert(self, collection: str, record_id: str, record: dict[str, Any]) -> dict[str, Any]:
        definition, values = self._prepare(collection, record_id, record)
        sql, params = self._statement(definition, values, overwrite=True)
        self._execute(collection, sql, params)
        return dict(record)

    def upsert_many(self, collection: str, records: list[tuple[str, dict[str, Any]]]) -> None:
        if not records:
            return
        statements = [self._statement(*self._prepare(collection, key, record), overwrite=True)
                      for key, record in records]
        self._execute(collection, statements[0][0], [params for _, params in statements], batch=True)

    def insert_if_absent(self, collection: str, record_id: str, record: dict[str, Any]) -> bool:
        """Write one row, and answer whether *this call* is what put it there.

        ``upsert`` is neither changed nor retired by this method: for ``agent_runs``,
        ``agent_steps``, ``tool_calls``, ``model_calls`` and the rest, a row that already exists
        is a row being legitimately updated, and that is the only way a status can advance. This
        exists for the one table where overwriting is a lie: ``trace_events``, whose primary key
        is an event address, ``{trace_id}:{sequence}``, and whose rows are append-only. Two
        processes that read ``MAX(sequence)`` before either inserts reach the same address, and
        ``ON CONFLICT (event_id) DO UPDATE`` reads that as a replacement -- the later writer
        swaps the earlier event's body out, and both of them hear "success" (R272). The refusal
        cannot come from a read either: the read and the insert are two moments, and a rival fits
        between them. So it comes from the key. ``ON CONFLICT (event_id) DO NOTHING`` writes the
        row when the address is free and reports no rows affected when it is not.

        ``True`` means this row is in the table because of this call. ``False`` means the key
        already held a row, and the caller decides what that was -- the same event replayed, or
        another event standing in the way. A table that does not answer at all is still a
        ``PersistenceWriteError`` and never a ``False``: "not written" has to mean the key spoke,
        not that the connection was down.
        """
        definition, values = self._prepare(collection, record_id, record)
        sql, params = self._statement(definition, values, overwrite=False)
        cursor = self._execute(collection, sql, params)
        return int(getattr(cursor, "rowcount", 0) or 0) > 0

    @staticmethod
    def _as_record(definition: _PostgresTable, row: Any) -> dict[str, Any]:
        """Key a driver row by the declared column order instead of assuming dict rows."""
        if isinstance(row, Mapping):
            return dict(row)
        return dict(zip(definition.columns, row))

    def get(self, collection: str, record_id: str) -> dict[str, Any] | None:
        definition = _TABLES.get(collection)
        if definition is None:
            raise ValueError(f"unsupported PostgreSQL collection: {collection}")
        try:
            with read_connection(self.connection_factory) as connection:
                row = connection.execute(
                    f"SELECT {', '.join(definition.columns)} FROM {definition.table} WHERE {definition.id_column} = %s",
                    (record_id,),
                ).fetchone()
                return self._as_record(definition, row) if row else None
        except Exception as exc:
            raise PersistenceWriteError(f"{collection} read failed: {exc}") from exc

    def audit_page(self, *, fields, category, start, end, keyword, department, alert_id, limit, offset,
                   oldest, trace_id="", confirmation="", document=""):
        """Search the retained journal. Only read event payloads for the requested page."""
        conditions, args = [], []

        def add(sql, *values):
            conditions.append(sql)
            args.extend(values)

        for name, column in (("username", "actor_username"), ("action", "action"),
                             ("outcome", "outcome"), ("resource", "resource")):
            if name in fields:
                add(column + " = %s", fields[name])
        if start:
            add("created_at >= %s", start)
        if end:
            add("created_at < %s", end)
        categories = {
            "catalog": "after_summary->>'origin' = 'catalog_filter'",
            "exclude_catalog": "after_summary->>'origin' IS DISTINCT FROM 'catalog_filter'",
            "expense": "starts_with(reason_code, 'expense_approval_')",
            "assistant": "starts_with(reason_code, 'operation_')",
            "alert": "resource = 'alert_disposal'",
        }
        if category == "risk":
            from app.common.audit_review import TITLES
            add("""outcome IN ('allowed','completed','succeeded') AND (
                (action='users:manage' AND reason_code=ANY(%s)) OR
                (action='resource:delete' AND after_summary->>'deleted'='true' AND
                  (after_summary ? 'versions_before' OR reason_code='dataset_deleted')) OR
                (action='resource:download' AND (EXISTS (
                  SELECT 1 FROM audit_events r WHERE r.action='audit:review'
                  AND r.resource=audit_events.event_id) OR (SELECT count(DISTINCT d.resource)
                  FROM audit_events d WHERE d.actor_username=audit_events.actor_username
                  AND d.action='resource:download' AND d.outcome='allowed' AND d.resource<>''
                  AND d.created_at BETWEEN audit_events.created_at - interval '10 minutes'
                  AND audit_events.created_at) >= 3)))""", list(TITLES))
        elif category == "reviews":
            add("action='audit:review'")
        elif category:
            add(categories[category])
        if trace_id:
            add("starts_with(reason_code, 'operation_') AND after_summary->>'trace_id' = %s", trace_id)
        if confirmation:
            add("starts_with(reason_code, 'operation_') AND after_summary->>'approval_id' = %s", confirmation)
        if document:
            add("resource = %s AND resource_scope->>'resource_type' = 'document'", document)
        if alert_id:
            add("resource = 'alert_disposal' AND after_summary->>'alert_id' = %s", alert_id)
        if department:
            add("""(payload->'actor_departments' ? %s OR payload->'actor_departments' ?| ARRAY(
                SELECT scope_key FROM department_directory WHERE display_name = %s))""", department, department)
        if keyword:
            add("""(strpos(lower(concat_ws(' ', actor_username, resource, event_id,
                        after_summary->>'name', before_summary->>'name',
                        after_summary->>'filename', before_summary->>'filename',
                        after_summary->>'username', before_summary->>'username',
                        CASE WHEN action='audit:review' THEN concat_ws(' ', after_summary->>'title',
                            after_summary->>'note', CASE after_summary->>'status'
                            WHEN 'pending' THEN '待核实' WHEN 'normal' THEN '已核实正常'
                            WHEN 'resolved' THEN '已处理' END) END,
                        CASE WHEN resource='alert_disposal' THEN '异常提醒 ' || (after_summary->>'alert_id') END)), %s)>0
                    OR payload->'actor_departments' ?| ARRAY(
                        SELECT scope_key FROM department_directory WHERE strpos(lower(display_name), %s)>0)
                    OR EXISTS (SELECT 1 FROM jsonb_array_elements_text(
                        CASE WHEN jsonb_typeof(payload->'actor_departments')='array'
                        THEN payload->'actor_departments' ELSE '[]'::jsonb END) AS dept(name)
                        WHERE NOT starts_with(name, 'dept-') AND strpos(lower(name), %s)>0))""",
                keyword.lower(), keyword.lower(), keyword.lower())
        where = " WHERE " + " AND ".join(conditions) if conditions else ""
        order = "ASC" if oldest else "DESC"
        definition = _TABLES["audit_events"]
        connection = self.connection_factory()
        try:
            connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            recorded, earliest, latest = connection.execute(
                "SELECT count(*), min(created_at), max(created_at) FROM audit_events"
            ).fetchone()
            total = connection.execute("SELECT count(*) FROM audit_events" + where, tuple(args)).fetchone()[0] if where else recorded
            offset = min(offset, max(0, (total - 1) // limit * limit))
            rows = connection.execute(
                f"SELECT {', '.join(definition.columns)} FROM audit_events{where} "
                f"ORDER BY created_at {order}, event_id {order} LIMIT %s OFFSET %s",
                (*args, limit, offset),
            ).fetchall()
            return dict(rows=[self._as_record(definition, row) for row in rows], total=total,
                        recorded=recorded, earliest=earliest, latest=latest, offset=offset)
        except Exception as exc:
            raise PersistenceWriteError("audit history search failed") from exc
        finally:
            connection.close()

    def list(self, collection: str, *, limit: int | None = None) -> list[dict[str, Any]]:
        definition = _TABLES.get(collection)
        if definition is None:
            raise ValueError(f"unsupported PostgreSQL collection: {collection}")
        try:
            with read_connection(self.connection_factory) as connection:
                query = f"SELECT {', '.join(definition.columns)} FROM {definition.table} ORDER BY {definition.order_column} DESC"
                if limit is None:
                    rows = connection.execute(query).fetchall()
                else:
                    rows = connection.execute(f"{query}, {definition.id_column} DESC LIMIT %s", (limit,)).fetchall()
                return [self._as_record(definition, row) for row in rows]
        except Exception as exc:
            raise PersistenceWriteError(f"{collection} list failed: {exc}") from exc


def build_persistence_adapter(
    *,
    backend: str | None = None,
    database_url: str | None = None,
    fallback_path: str | Path | None = None,
):
    selected = (backend or os.getenv("PERSISTENCE_BACKEND", "json")).strip().lower()
    if selected == "postgres":
        url = (database_url or os.getenv("DATABASE_URL") or "").strip()
        if not url:
            raise ValueError("DATABASE_URL is required for PostgreSQL persistence")
        import psycopg

        return PostgresPersistenceAdapter(
            lambda: psycopg.connect(url, connect_timeout=2)
        )
    if selected not in {"json", "local"}:
        raise ValueError(f"unsupported persistence backend: {selected}")
    return JsonPersistenceAdapter(
        fallback_path
        or os.getenv("PERSISTENCE_FALLBACK_PATH", "./data/.persistence.json")
    )
