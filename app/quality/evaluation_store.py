"""Durable state for a single active synthetic evaluation."""
from __future__ import annotations

from contextlib import contextmanager
import os
from uuid import uuid4

from app.common.reliable_queue import QueueConnectionError, QueueSaturatedError, connect_reliable_queue
from app.db.connection import connect_with_policy
from app.quality.evaluation_runs import (
    FIXTURE, QUEUE_KIND, SUITE_ID, EvaluationRejected, collect_question, conditions, evaluate_results, load_fixture_rows,
    suite_version,
)


class EvaluationStoreUnavailable(Exception):
    pass


_COLUMNS = "run_id,retry_of,queue_request_id,status,conditions,rows,report,error,created_at,started_at,finished_at"
_WHO = "run_id=%s AND owner_id=%s"


@contextmanager
def _connection():
    import psycopg
    from psycopg.rows import dict_row

    url = os.getenv("DATABASE_URL", "").strip()
    if not url:
        raise EvaluationStoreUnavailable("evaluation_store_unavailable")
    try:
        with connect_with_policy(url) as connection:
            connection.row_factory = dict_row
            yield connection
    except psycopg.errors.UniqueViolation as exc:
        raise EvaluationRejected("evaluation_already_running") from exc
    except psycopg.Error as exc:
        raise EvaluationStoreUnavailable("evaluation_store_unavailable") from exc


def _public(row, *, detail=False):
    data = dict(row)
    rows = data.pop("rows")
    data.pop("queue_request_id", None)
    data["processed"] = len(rows)
    data["failed_count"] = sum("error" in item for item in rows.values())
    fixture_rows = load_fixture_rows(FIXTURE)
    data["total"] = len(fixture_rows)
    report = data.get("report")
    if (detail and report and data["conditions"].get("suite_version") == suite_version()
            and any("expected_answer" not in item for item in report.get("questions", []))):
        expected = {str(item["id"]): item.get("answer") for item in fixture_rows}
        data["report"] = {**report, "questions": [
            {"expected_answer": expected.get(item["id"]), **item} for item in report["questions"]
        ]}
    if not detail:
        report = data.pop("report")
        if report is not None:
            data["metrics"] = report["metrics"]
    return data


def _fail_unclaimed(connection, owner):
    connection.execute(
        "UPDATE evaluation_runs SET status='failed', error='queue_request_not_recorded', finished_at=NOW() "
        "WHERE owner_id=%s AND status='queued' AND queue_request_id IS NULL "
        "AND created_at < NOW() - INTERVAL '2 minutes'",
        (owner,),
    )


def list_runs(owner, *, directory=False):
    with _connection() as connection:
        _fail_unclaimed(connection, owner)
        if directory:
            return connection.execute(
                "SELECT run_id,status,created_at FROM evaluation_runs WHERE owner_id=%s "
                "ORDER BY created_at DESC,run_id DESC", (owner,),
            ).fetchall()
        rows = connection.execute(
            f"SELECT {_COLUMNS} FROM evaluation_runs WHERE owner_id=%s ORDER BY created_at DESC LIMIT 15",
            (owner,),
        ).fetchall()
    return [_public(row) for row in rows]


def read_run(run_id, owner):
    with _connection() as connection:
        _fail_unclaimed(connection, owner)
        row = connection.execute(f"SELECT {_COLUMNS} FROM evaluation_runs WHERE {_WHO}",
                                 (run_id, owner)).fetchone()
    if not row:
        raise EvaluationRejected("evaluation_not_found")
    if row["status"] in ("queued", "running") and row["queue_request_id"]:
        code = "evaluation_queue_stopped"
        try:
            queue = connect_reliable_queue()
            status = queue.status(row["queue_request_id"])
            if status == "dead":
                recorded = queue.dead_verdict(row["queue_request_id"])
                if recorded and recorded.get("reason"):
                    code = str(recorded["reason"])[:100]
        except QueueConnectionError:
            status = "unavailable"
        if status in ("dead", "cancelled", None):
            with _connection() as connection:
                row = connection.execute(
                    "UPDATE evaluation_runs SET status='failed', error=%s, finished_at=NOW() "
                    f"WHERE {_WHO} AND status IN ('queued','running') RETURNING {_COLUMNS}", (code, run_id, owner),
                ).fetchone() or connection.execute(
                    f"SELECT {_COLUMNS} FROM evaluation_runs WHERE {_WHO}", (run_id, owner),
                ).fetchone()
    return _public(row, detail=True)


def start_run(principal, suite, *, retry_of=None):
    from psycopg.types.json import Jsonb

    if suite != SUITE_ID:
        raise EvaluationRejected("evaluation_suite_not_found")
    owner = principal.user_id
    if retry_of is not None:
        previous = read_run(retry_of, owner)
        if previous["status"] != "failed" and not previous["failed_count"]:
            raise EvaluationRejected("evaluation_retry_not_needed")
    run_id = uuid4().hex
    fixed = conditions()
    with _connection() as connection:
        _fail_unclaimed(connection, owner)
        connection.execute(
            "INSERT INTO evaluation_runs (run_id,owner_id,retry_of,status,conditions) VALUES (%s,%s,%s,'queued',%s)",
            (run_id, owner, retry_of, Jsonb(fixed)),
        )
    try:
        message = connect_reliable_queue().enqueue({
            "task_type": QUEUE_KIND, "evaluation_run_id": run_id,
            "principal": principal.model_dump(mode="json"), "username": principal.username,
        }, f"{QUEUE_KIND}:{run_id}")
    except (QueueConnectionError, QueueSaturatedError) as exc:
        with _connection() as connection:
            connection.execute(
                f"UPDATE evaluation_runs SET status='failed', error=%s, finished_at=NOW() WHERE {_WHO}",
                (exc.code, run_id, owner),
            )
    else:
        with _connection() as connection:
            connection.execute(f"UPDATE evaluation_runs SET queue_request_id=%s WHERE {_WHO}",
                               (message.request_id, run_id, owner))
    return read_run(run_id, owner)


def fail_if_unclaimed(run_id, owner, code):
    with _connection() as connection:
        connection.execute(
            "UPDATE evaluation_runs SET status='failed', error=%s, finished_at=NOW() "
            f"WHERE {_WHO} AND status IN ('queued','running')",
            (code, run_id, owner),
        )


def run_worker(queue, message, owner):
    from psycopg.types.json import Jsonb
    from app.common.model_handler import ModelHandler

    run_id = str(message.payload.get("evaluation_run_id") or "")
    request_id = message.request_id
    lease = message.lease_token
    if not queue.owns_execution(request_id):
        return
    with _connection() as connection:
        stored = connection.execute(
            "UPDATE evaluation_runs SET status='running', started_at=COALESCE(started_at,NOW()), "
            "worker_token=%s, queue_request_id=%s "
            f"WHERE {_WHO} AND status IN ('queued','running') RETURNING conditions,rows",
            (lease, request_id, run_id, owner),
        ).fetchone()
    if not stored:
        queue.complete(request_id, "")
        return

    worker_filter = f"{_WHO} AND worker_token=%s"
    identity = (run_id, owner, lease)
    current = conditions()
    # A worker can resume a partial job on the same executable, suite, model and corpus.
    # This synthetic job records the selected retrieval revision but never queries the corporate index.
    pinned = stored["conditions"]
    if any(pinned[key] != current[key] for key in ("suite_version", "scope_version", "code_revision", "model")):
        with _connection() as connection:
            connection.execute(
                f"UPDATE evaluation_runs SET status='failed', error=%s, finished_at=NOW() WHERE {worker_filter}",
                ("evaluation_conditions_changed", *identity),
            )
        queue.complete(request_id, "")
        return

    rows = stored["rows"]
    model = ModelHandler()
    for row in load_fixture_rows(FIXTURE):
        if not queue.owns_execution(request_id):
            return
        if row["id"] in rows:
            continue
        reading = collect_question(row, rows, model)
        rows[row["id"]] = reading
        if not queue.owns_execution(request_id):
            return
        with _connection() as connection:
            connection.execute(f"UPDATE evaluation_runs SET rows=%s WHERE {worker_filter}", (Jsonb(rows), *identity))
    if not queue.owns_execution(request_id):
        return
    report = evaluate_results(rows)
    with _connection() as connection:
        saved = connection.execute(
            "UPDATE evaluation_runs SET status=%s, error=%s, report=%s, finished_at=NOW() "
            f"WHERE {worker_filter} AND status='running' RETURNING run_id",
            ("completed" if report["answered"] else "failed",
             None if report["answered"] else "evaluation_no_answers", Jsonb(report), *identity),
        ).fetchone()
    if saved:
        queue.complete(request_id, "")
