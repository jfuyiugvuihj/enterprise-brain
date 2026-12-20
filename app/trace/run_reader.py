"""Read a trace back out of the six PostgreSQL tables.

R250's read path, and the reason the local journal stopped being the source of truth: a
second API process, a worker, or a restarted container could not see what another process
appended. Everything here reads the tables the migrations created, through the *same*
connection factory the write path uses, so there is no second database to misconfigure --
``app.storage.persistence.PostgresPersistenceAdapter`` owns the credentials, this module
only asks it for connections.

Two rules hold the boundary:

* every column list comes from ``app.trace.schema``, and every name is checked as an
  identifier before it reaches SQL text -- there is no user-controlled identifier here, and
  that stays true;
* a database that cannot answer raises ``TraceDatabaseUnavailable``. A caller that then
  reads the fallback journal has to say so (``app.trace.durability``), because "empty" and
  "unreachable" are different answers to an operator's question.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timezone
from typing import Any, Callable

from app.trace.schema import (
    TRACE_ID_COLUMNS,
    TRACE_RUN_CHILD_TABLES,
    TRACE_TABLE_COLUMNS,
    declared_columns,
    is_identifier,
)


#: How one table's rows are ordered inside a readout. Deterministic, so two reads of the
#: same run return the same document.
_ORDERINGS: dict[str, str] = {
    "trace_events": "sequence ASC",
    "agent_runs": "started_at ASC",
    "agent_steps": "sequence ASC",
    "tool_calls": "started_at ASC, tool_call_id ASC",
    "model_calls": "started_at ASC, model_call_id ASC",
    "retrieval_traces": "created_at ASC, retrieval_trace_id ASC",
}


#: The only predicate shape this module builds: one identifier column compared to a bind
#: parameter. No value, and no caller-supplied fragment, ever reaches SQL text.
_WHERE = re.compile(r"^[a-z_][a-z0-9_]* = %s$")


class TraceDatabaseUnavailable(RuntimeError):
    """PostgreSQL could not answer; anything read after this came from the fallback."""

    def __init__(self, message: str, *, reason: str = "postgres_read_failed"):
        super().__init__(message)
        self.reason = reason


def database_for(adapter: Any) -> "TraceDatabase | None":
    """Wrap an adapter's PostgreSQL connection factory, when it has one.

    Only ``PostgresPersistenceAdapter`` exposes ``connection_factory``. A JSON adapter
    deliberately returns ``None`` here: it is a durable journal on one host, not the six
    tables, and pretending otherwise would let a notebook box report "trace is in
    PostgreSQL".
    """
    factory = getattr(adapter, "connection_factory", None)
    if not callable(factory):
        return None
    return TraceDatabase(factory)


def _normalized(value: Any) -> Any:
    """Keep the readout in the same shapes the trace events already use."""
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return value


def _select(table: str, where: str) -> str:
    columns = declared_columns(table)
    if not all(is_identifier(column) for column in columns) or not is_identifier(table):
        raise TraceDatabaseUnavailable(f"{table} is not a safe identifier", reason="unsafe_identifier")
    if not _WHERE.match(str(where or "")):
        # Every predicate this module builds is "<column> = %s"; anything else is either a
        # bug or an injection attempt, and neither belongs in SQL text.
        raise TraceDatabaseUnavailable(f"{where!r} is not a safe predicate", reason="unsafe_identifier")
    ordering = _ORDERINGS.get(table, f"{columns[0]} ASC")
    return f"SELECT {', '.join(columns)} FROM {table} WHERE {where} ORDER BY {ordering}"


class TraceDatabase:
    """The six trace tables, read-only."""

    def __init__(self, connection_factory: Callable[[], Any], *, describe: str = "postgres"):
        self.connection_factory = connection_factory
        self.describe = describe

    # ------------------------------------------------------------------ primitives

    def _rows(
        self, sql: str, params: tuple[Any, ...], table: str, *, columns: tuple[str, ...] | None = None
    ) -> list[dict[str, Any]]:
        columns = columns or declared_columns(table)
        connection = None
        try:
            connection = self.connection_factory()
            rows = connection.execute(sql, params).fetchall()
        except Exception as exc:  # a driver or connection error is an unavailable database
            raise TraceDatabaseUnavailable(
                f"{table} read failed: {type(exc).__name__}: {exc}"
            ) from exc
        finally:
            if connection is not None and hasattr(connection, "close"):
                try:
                    connection.close()
                except Exception:
                    pass
        return [{column: _normalized(value) for column, value in zip(columns, row)} for row in rows]

    def _one(self, sql: str, params: tuple[Any, ...]) -> Any:
        connection = None
        try:
            connection = self.connection_factory()
            row = connection.execute(sql, params).fetchone()
        except Exception as exc:
            raise TraceDatabaseUnavailable(
                f"trace read failed: {type(exc).__name__}: {exc}"
            ) from exc
        finally:
            if connection is not None and hasattr(connection, "close"):
                try:
                    connection.close()
                except Exception:
                    pass
        return row[0] if row else None

    # -------------------------------------------------------------------- readers

    def max_sequence(self, trace_id: str) -> int:
        """The highest event sequence PostgreSQL holds for one trace.

        Sequence allocation has to come from the same ledger the rows live in: two API
        processes reading one local file was exactly how duplicate event ids appeared.
        """
        value = self._one(
            "SELECT COALESCE(MAX(sequence), 0) FROM trace_events WHERE trace_id = %s",
            (trace_id,),
        )
        return int(value or 0)

    def fetch_events(self, trace_id: str) -> list[dict[str, Any]]:
        """Every ``trace_events`` row of one trace, in the event shape the writer speaks."""
        rows = self._rows(
            _select("trace_events", "trace_id = %s"), (trace_id,), "trace_events"
        )
        return [self._as_event(row) for row in rows]

    def confirmation_wait(self, trace_id: str) -> dict[str, Any] | None:
        return self._one(
            """
            WITH start_event AS (
                SELECT request_id, trace_id, created_at FROM trace_events
                WHERE trace_id = %s AND event_type = 'request.started' ORDER BY sequence LIMIT 1
            )
            SELECT jsonb_build_object(
                'waiting', bool_or(p.status = 'awaiting' AND p.claimed_request_id IS NULL
                                   AND p.expires_at > NOW()),
                'elapsed', round(sum(EXTRACT(EPOCH FROM s.created_at - p.created_at) * 1000)
                    FILTER (WHERE s.request_id = p.claimed_request_id AND s.created_at >= p.created_at))
            ) FROM start_event s JOIN pending_approvals p ON p.trace_id = s.trace_id
              OR (s.request_id <> '' AND p.claimed_request_id = s.request_id)
            """, (trace_id,),
        )

    def activity_window(self, start: datetime, end: datetime, *, slow_seconds: int | None = None,
                        people_offset=0, slow_search="", person_trace="", task_offset=0) -> dict[str, Any]:
        """Aggregate all visible runs before paging slow accounts and their individual tasks."""
        return self._one(
            """
            WITH starts AS (
                SELECT DISTINCT ON (trace_id) trace_id, owner_id, created_at,
                  CASE WHEN payload->>'lane_source' = 'resumed' THEN 'resumed'
                       ELSE payload->>'lane' END AS lane
                FROM trace_events
                WHERE event_type = 'request.started' AND created_at >= %s AND created_at < %s
                ORDER BY trace_id, sequence
            ), runs AS (
                SELECT s.trace_id, s.created_at AS started_at,
                       CASE WHEN s.lane IN ('qa','chat','analysis','report','resumed') THEN s.lane END AS lane,
                       NULLIF(s.owner_id, '') AS actor,
                       CASE WHEN t.status = 'rejected' THEN 'rejected'
                            WHEN t.event_type = 'request.failed' AND
                              (t.status = 'timeout' OR t.code IN ('timeout','task_timeout','queue_timeout','model_timeout'))
                              THEN 'timeout'
                            WHEN t.event_type = 'request.failed' THEN 'failed'
                            WHEN t.event_type = 'request.completed' THEN 'completed'
                            WHEN t.event_type = 'request.cancelled' THEN 'cancelled'
                            ELSE 'pending' END AS outcome,
                       CASE WHEN t.created_at >= s.created_at THEN
                           ROUND(EXTRACT(EPOCH FROM t.created_at - s.created_at) * 1000)::bigint END AS elapsed
                FROM starts s LEFT JOIN LATERAL (
                    SELECT event_type, status, created_at, payload->>'error_code' AS code
                    FROM trace_events WHERE trace_id = s.trace_id
                    AND event_type IN ('request.completed','request.failed','request.cancelled')
                    ORDER BY sequence DESC LIMIT 1
                ) t ON true
            ), slow AS (
                SELECT * FROM runs WHERE outcome = 'completed' AND elapsed >= %s
            ), accounts AS (
                SELECT actor, count(*) AS tasks, max(elapsed) AS peak,
                       (array_agg(trace_id ORDER BY elapsed DESC, trace_id DESC))[1] AS sample
                FROM slow WHERE actor IS NOT NULL GROUP BY actor
            ), people AS (
                SELECT a.tasks, a.peak, a.sample, u.username
                FROM accounts a LEFT JOIN users u ON u.username = a.actor
                WHERE strpos(lower(coalesce(u.username, '')), lower(%s)) > 0
            ), chosen AS (
                SELECT actor FROM slow WHERE trace_id = %s AND actor IS NOT NULL
            ), individual AS (
                SELECT trace_id, started_at, lane, elapsed, outcome FROM slow JOIN chosen USING (actor)
            )
            SELECT jsonb_build_object(
                'slow_users', (SELECT count(*) FROM accounts),
                'slow_total', (SELECT count(*) FROM slow),
                'slow_unassigned', (SELECT count(*) FROM slow WHERE actor IS NULL),
                'matched_people', (SELECT count(*) FROM people),
                'slow_people', (SELECT jsonb_agg(to_jsonb(p) ORDER BY p.peak DESC, p.sample DESC)
                    FROM (SELECT * FROM people ORDER BY peak DESC, sample DESC LIMIT 10 OFFSET %s) p),
                'selected_user', (SELECT username FROM users u JOIN chosen c ON u.username = c.actor),
                'selected_total', (SELECT count(*) FROM individual),
                'selected_tasks', (SELECT jsonb_agg(to_jsonb(t) ORDER BY t.elapsed DESC, t.trace_id DESC)
                    FROM (SELECT * FROM individual ORDER BY elapsed DESC, trace_id DESC LIMIT 10 OFFSET %s) t),
                'users', count(DISTINCT actor), 'total', count(*),
                'completed', count(*) FILTER (WHERE outcome = 'completed'),
                'failed', count(*) FILTER (WHERE outcome = 'failed'),
                'timeout', count(*) FILTER (WHERE outcome = 'timeout'),
                'cancelled', count(*) FILTER (WHERE outcome = 'cancelled'),
                'rejected', count(*) FILTER (WHERE outcome = 'rejected'),
                'pending', count(*) FILTER (WHERE outcome = 'pending'),
                'timed', count(elapsed) FILTER (WHERE outcome = 'completed'),
                'mean_ms', round(avg(elapsed) FILTER (WHERE outcome = 'completed')),
                'issues', (SELECT jsonb_agg(to_jsonb(e)) FROM (
                    SELECT trace_id, started_at, lane, outcome, elapsed FROM runs
                    WHERE outcome IN ('failed','timeout') ORDER BY started_at DESC, trace_id DESC LIMIT 5
                ) e),
                'longest', (SELECT jsonb_agg(to_jsonb(l)) FROM (
                    SELECT trace_id, started_at, lane, outcome, elapsed FROM runs
                    WHERE elapsed IS NOT NULL AND outcome = 'completed'
                    ORDER BY elapsed DESC, trace_id DESC LIMIT 5
                ) l)
            ) FROM runs
            """, (start, end, slow_seconds * 1000 if slow_seconds is not None else None,
                  slow_search, person_trace, people_offset, task_offset),
        )

    def recent_requests(self, limit: int, *, q="", state="", offset=0, oldest=False, tz=0) -> list[dict[str, Any]]:
        """Read bounded request metadata without returning questions or replaying every trace."""
        order = "ASC" if oldest else "DESC"
        terms = q.lower().split()
        filters = ["outcome = %s"] if state else []
        params = [state] if state else []
        if terms:
            label = """lower(concat_ws(' ', trace_id, username,
                to_char(started AT TIME ZONE 'UTC' + %s * interval '1 minute', 'YYYY-MM-DD HH24:MI'),
                CASE lane WHEN 'resumed' THEN '确认后继续执行' WHEN 'analysis' THEN '数据分析'
                     WHEN 'report' THEN '生成报告' WHEN 'qa' THEN '知识问答' WHEN 'chat' THEN '知识问答'
                     ELSE '任务记录' END))"""
            for word in terms:
                filters.append(f"strpos({label}, %s) > 0")
                params.extend((tz, word))
        where = " WHERE " + " AND ".join(filters) if filters else ""
        return self._rows(
            f"""
            WITH recent AS (
                SELECT trace_id, owner_id, created_at,
                       CASE WHEN payload->>'lane_source' = 'resumed' THEN 'resumed'
                            ELSE payload->>'lane' END AS lane
                FROM trace_events
                WHERE event_type = 'request.started'
            ), tasks AS (
            SELECT r.trace_id, u.username, r.created_at AS started,
                   CASE WHEN r.lane IN ('qa', 'chat', 'analysis', 'report', 'resumed') THEN r.lane END AS lane,
                   CASE WHEN t.status = 'rejected' THEN 'rejected'
                        WHEN t.event_type = 'request.failed' THEN 'failed'
                        WHEN t.event_type = 'request.completed' THEN 'completed'
                        WHEN t.event_type = 'request.cancelled' THEN 'cancelled'
                        ELSE 'pending' END AS outcome,
                   CASE WHEN t.created_at >= r.created_at
                        THEN ROUND(EXTRACT(EPOCH FROM t.created_at - r.created_at) * 1000)::bigint END
            FROM recent r
            LEFT JOIN users u ON u.username = r.owner_id
            LEFT JOIN LATERAL (
                SELECT event_type, status, created_at FROM trace_events
                WHERE trace_id = r.trace_id
                  AND event_type IN ('request.completed', 'request.failed', 'request.cancelled')
                ORDER BY sequence DESC LIMIT 1
            ) t ON true
            )
            SELECT * FROM tasks{where}
            ORDER BY started {order}, trace_id {order}
            LIMIT %s OFFSET %s
            """,
            (*params, limit, offset), "trace_events",
            columns=("trace_id", "initiator", "started_at", "lane", "outcome", "end_to_end_ms"),
        )

    def fetch_table(self, table: str, where: str, value: str) -> list[dict[str, Any]]:
        return self._rows(_select(table, where), (value,), table)

    def read_run_rows(self, run_id: str) -> dict[str, Any]:
        """The whole run: the row, its children, and the events that produced them."""
        run_id = str(run_id or "").strip()
        if not run_id:
            raise TraceDatabaseUnavailable("run_id is required", reason="validation_error")
        run_rows = self.fetch_table("agent_runs", "agent_run_id = %s", run_id)
        tables: dict[str, list[dict[str, Any]]] = {
            table: self.fetch_table(table, "agent_run_id = %s", run_id)
            for table in TRACE_RUN_CHILD_TABLES
        }
        events: list[dict[str, Any]] = []
        if run_rows:
            events = self.fetch_events(str(run_rows[0].get("trace_id") or ""))
        return {
            "run": run_rows[0] if run_rows else None,
            "tables": tables,
            "events": events,
        }

    @staticmethod
    def _as_event(row: dict[str, Any]) -> dict[str, Any]:
        """Map a ``trace_events`` row back onto the event dict the store produced.

        Same keys as the local journal, because the consumers of ``replay`` -- the stage
        latency report and ``/api/v1/traces/{trace_id}`` -- read those keys, and R250 is
        not a licence to change a contract they depend on.
        """
        return {
            "trace_id": row.get("trace_id"),
            "request_id": row.get("request_id"),
            "task_id": row.get("task_id"),
            "sequence": row.get("sequence"),
            "timestamp": row.get("created_at"),
            "event_type": row.get("event_type"),
            "status": row.get("status"),
            "payload": row.get("payload") if isinstance(row.get("payload"), dict) else {},
        }


def id_column(table: str) -> str:
    return TRACE_ID_COLUMNS[table]
