"""Cache only deterministic aggregate results for reviewed shared questions."""
import hashlib
import json
import os
import time
from threading import Lock
from uuid import uuid4

from app.common import cache
from app.common.departments import DEPARTMENT_ALIASES_ENV, canonical_department
from app.common.logger import logger
from app.common.rbac import resolve_row_department_scope
from app.semantics.execution import binding_digest


_memory_generation_lock = Lock()


def shared_example(context: dict) -> bool:
    binding = context.get("metric_binding") or {}
    return bool(context.get("metric_from_example") and binding.get("sharing") == "authorized"
                and not context.get("report_body") and context.get("query"))


def shared_row_scope(principal):
    if not principal.department or principal.status != "active":
        return None
    return {
        "role": principal.role,
        "department": canonical_department(principal.department),
        "departments": sorted(principal.department_ids),
        "clearance": principal.clearance,
        "permissions": sorted(principal.permissions),
        "row_policy": resolve_row_department_scope(),
        "department_aliases": os.getenv(DEPARTMENT_ALIASES_ENV, ""),
    }


def result_key(context, question, principal):
    """Equal row-policy inputs on the same immutable bytes yield the same visible rows."""
    if not shared_example(context) or context["query"] != question:
        return None
    if not context.get("version_id") or not context.get("sha256"):
        return None
    scope = shared_row_scope(principal)
    if not scope:
        return None
    key = {
        "filename": context.get("filename", ""),
        "dataset": context["version_id"],
        "content": context["sha256"],
        "binding": binding_digest(context["metric_binding"]),
        "query": question,
        **scope,
    }
    digest = hashlib.sha256(json.dumps(key, sort_keys=True).encode()).hexdigest()
    return f"shared-metric-result:v1:{cache.AUTHORIZATION_DATA_REVISION}:{digest}"


def result_generation(key, *, refresh=False):
    """Use a new result key when refreshing, so an older job cannot restore the old value."""
    if not key:
        return None
    try:
        store = cache.get_redis()
        pointer = f"{key}:generation"
        ttl = cache.answer_cache_ttl_seconds() * 2
        candidate = uuid4().hex
        if isinstance(store, cache._MemoryRedis):
            with _memory_generation_lock:
                generation = None if refresh else store.get(pointer)
                if not generation:
                    store.setex(pointer, ttl, candidate)
                    generation = candidate
        elif refresh:
            store.setex(pointer, ttl, candidate)
            generation = candidate
        else:
            generation = store.get(pointer)
            if not generation:
                generation = candidate if store.set(pointer, candidate, ex=ttl, nx=True) else store.get(pointer)
        if not generation:
            return None
        if isinstance(generation, bytes):
            generation = generation.decode("ascii")
        return f"{key}:{generation}"
    except Exception as exc:
        logger.warning("[MetricResultCache] generation bypassed: %s", type(exc).__name__)
        return None


def read_result(key, binding):
    if not key:
        return None
    try:
        raw = cache.get_redis().get(key)
        if raw:
            entry = json.loads(raw)
            if (type(entry["created_at"]) is int and entry["created_at"] > 0
                    and entry["result"]["metric_result"]["binding"] == binding):
                return entry
    except Exception as exc:
        logger.warning("[MetricResultCache] read bypassed: %s", type(exc).__name__)
    return None


def store_result(key, result):
    if not key:
        return
    metric = result.get("metric_result") or {}
    if (metric.get("value") is None or metric.get("dimension")
            or result["analysis_scope"]["period_kind"] != "requested"):
        return
    # The calculation ledger has more detail than the shared answer needs.
    # Keep no raw rows, conversation, personal artifacts or unrelated column totals.
    useful = {field: result[field] for field in ("rows", "columns", "analysis_scope",
                                                 "filter_note", "sheet_name", "metric_result")}
    try:
        entry = json.dumps({"result": useful, "created_at": int(time.time())}, ensure_ascii=False, allow_nan=False)
        if len(entry.encode("utf-8")) <= 16384:
            cache.get_redis().setex(key, cache.answer_cache_ttl_seconds(), entry)
    except Exception as exc:
        logger.warning("[MetricResultCache] write bypassed: %s", type(exc).__name__)
