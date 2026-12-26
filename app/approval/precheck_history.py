"""Store personal precheck receipts without changing approval or queue state."""
import os
from contextlib import contextmanager
from uuid import uuid4

from app.db.connection import ConnectPolicy, connect_with_policy


class PrecheckHistoryUnavailable(Exception):
    pass


@contextmanager
def _connection():
    import psycopg
    from psycopg.rows import dict_row

    url = os.getenv("DATABASE_URL", "").strip()
    if not url:
        raise PrecheckHistoryUnavailable("precheck_history_unavailable")
    try:
        with connect_with_policy(url, policy=ConnectPolicy(connect_timeout=2)) as conn:
            conn.row_factory = dict_row
            yield conn
    except psycopg.Error as exc:
        raise PrecheckHistoryUnavailable("precheck_history_unavailable") from exc


def save_receipt(owner, department, snapshot):
    from psycopg.types.json import Jsonb

    receipt = uuid4().hex
    with _connection() as conn:
        stamp = conn.execute(
            "INSERT INTO expense_precheck_receipts (receipt_id, owner_id, department, payload) "
            "VALUES (%s,%s,%s,%s) RETURNING created_at",
            (receipt, owner, department, Jsonb(snapshot)),
        ).fetchone()["created_at"]
    return {"receipt_id": receipt, "created_at": stamp}


def list_receipts(owner, department, *, q="", offset=0, limit=30, oldest=False):
    order = "ASC" if oldest else "DESC"
    fields = ("expense_type", "expense_date", "lodging_city", "amount", "currency")
    label = "concat_ws(' ', " + ", ".join(f"payload->>'{key}'" for key in fields) + ")"
    terms = q.lower().split()
    filters = "".join(f" AND strpos(lower({label}), %s) > 0" for _ in terms)
    with _connection() as conn:
        return conn.execute(
            "SELECT receipt_id, created_at, payload->>'expense_type' AS expense_type, "
            "payload->>'expense_date' AS expense_date, payload->>'lodging_city' AS lodging_city, "
            "payload->>'amount' AS amount, "
            "payload->>'currency' AS currency FROM expense_precheck_receipts "
            f"WHERE owner_id=%s AND department=%s{filters} "
            f"ORDER BY created_at {order}, receipt_id {order} LIMIT %s OFFSET %s",
            (owner, department, *terms, limit, offset),
        ).fetchall()


def read_receipt(receipt, owner, department):
    with _connection() as conn:
        return conn.execute(
            "SELECT receipt_id, created_at, payload FROM expense_precheck_receipts "
            "WHERE receipt_id=%s AND owner_id=%s AND department=%s",
            (receipt, owner, department),
        ).fetchone()
