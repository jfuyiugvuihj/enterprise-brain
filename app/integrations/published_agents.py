"""Narrow LangGraph for published ledger assistants, without arbitrary model tools."""
from decimal import Decimal, localcontext
from typing import TypedDict

from fastapi import HTTPException
from langgraph.graph import END, START, StateGraph

from app.common import auth
from app.common.permissions import ACTION_ANALYZE, ACTION_VIEW
from . import flows


class State(TypedDict, total=False):
    evidence: dict
    result: dict


def permit(actor, department):
    if (not actor or not actor.user_id or actor.status != "active" or actor.clearance < 1
            or not {ACTION_VIEW, ACTION_ANALYZE}.issubset(actor.permissions)
            or department not in (actor.department, *actor.department_ids)
            or not auth.principal_is_current(actor)):
        raise HTTPException(403, "当前账号没有该部门的经营分析授权。")


def analyze(actor, start, end, resolve, *, after=None):
    from .sources import views

    config, _, package = resolve()
    revision = package["installed"]["revision"]
    spec = flows.sources("ledger").get(config["source"])

    def guard():
        current, _, grant = resolve()
        permit(actor, config["department"])
        if (current != config or grant["installed"]["revision"] != revision or not spec
                or flows.sources("ledger").get(spec.key) != spec):
            raise HTTPException(403, "授权或来源已变更，请重新选择助手。")
        if not start or not end or not 0 <= (end-start).days < grant["limit"]:
            raise HTTPException(422, f"请选择不超过 {grant['limit']} 天的有效起止日期。")

    def read_view(_):
        guard()
        try:
            data = views.query(spec, config["department"], start, end)
        except Exception:
            raise HTTPException(503, "无法核对源库，本次没有实时结果。请检查只读授权和连接。") from None
        if after:
            after("ledger.read")
        return {"evidence": data}

    def reconcile(state):
        guard()
        data = state["evidence"]
        rows = data["rows"]
        amounts = [Decimal(r["amount"]) for r in rows if r["amount"] is not None]
        with localcontext() as ctx:
            ctx.prec = 64
            total = format(sum(amounts), ".2f") if amounts else None
        if total != data["total"] or sum(r["count"] for r in rows) != data["count"]:
            raise HTTPException(409, "分日与总计不符，结果已隔离。")
        return {"result": {**data, "rows": rows if config["metric"] == "daily" else [],
                           "source": spec.name, "department": spec.department,
                           "start": start, "end": end,
                           "missing_days": sum(r["amount"] is None for r in rows) if config["metric"] == "daily" else None}}

    graph = StateGraph(State)
    graph.add_node("query_authorized_view", read_view)
    graph.add_node("reconcile_totals", reconcile)
    graph.add_edge(START, "query_authorized_view")
    graph.add_edge("query_authorized_view", "reconcile_totals")
    graph.add_edge("reconcile_totals", END)
    result = graph.compile().invoke({"evidence": {}})["result"]
    guard()
    return result
