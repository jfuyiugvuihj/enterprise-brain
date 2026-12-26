"""Independent calculation history in the existing PostgreSQL lineage table."""
from __future__ import annotations

import json
import uuid
from collections.abc import Mapping
from datetime import datetime
from typing import Any

from app.agents.contracts import Principal, ResourceScope
from app.common.permissions import ACTION_VIEW
from app.common.policy import authorization_decision, is_administrator
from app.storage.artifacts import artifact_registry
from app.storage.datasets import dataset_registry
from app.storage.persistence import PersistenceWriteError, read_connection


_COLUMNS = (
    "calculation_run_id", "owner_id", "dataset_version_id", "metric_definition_id",
    "request_id", "task_id", "status", "formula", "parameters", "result",
    "error_code", "started_at", "completed_at", "created_at",
)
_SELECT = ", ".join(_COLUMNS)


def _base_session(value: Any) -> str:
    return str(value or "").split(":", 1)[0]


def artifact_matches_run(artifact, record: dict) -> bool:
    session_id = _base_session(record["parameters"].get("session_id"))
    if record["parameters"].get("operation") == "template_report":
        # Scheduled reports have no chat turn. Each saved section can retain
        # its own earlier run and version when only the other section changes.
        from app.knowledge_graph.project_index import declared_calculation_ids, declared_report_datasets

        result = record.get("result") or {}
        # First-generation templates shared one run between the two sections.
        legacy = ("report_section" not in result and result.get("metric")
                  and (result.get("analysis_scope") or {}).get("period_kind") == "requested")
        return bool(artifact.artifact_type == "report" and artifact.owner_id == record["owner_id"]
                    and not (session_id or record["request_id"] or artifact.session_id or artifact.request_id)
                    and record["status"] == "completed"
                    and (legacy or result.get("report_section") in ("summary", "detail"))
                    and record["calculation_run_id"] in declared_calculation_ids(artifact)
                    and record["dataset_version_id"] in declared_report_datasets(artifact))
    return bool(artifact.owner_id == record["owner_id"] and record["request_id"]
                and artifact.request_id == record["request_id"] and session_id
                and _base_session(artifact.session_id) == session_id)


def _record(row: Any) -> dict[str, Any] | None:
    if row is None:
        return None
    values = dict(row) if isinstance(row, Mapping) else dict(zip(_COLUMNS, row))
    for key in ("parameters", "result"):
        raw = values.get(key)
        if isinstance(raw, str):
            raw = json.loads(raw)
        values[key] = dict(raw) if isinstance(raw, Mapping) else {}
    return {key: value.isoformat() if isinstance(value, datetime) else value
            for key, value in values.items()}


class CalculationStorage:
    def __init__(self, persistence=None):
        self.persistence = persistence if persistence is not None else artifact_registry.persistence

    def _query(self, sql: str, params: tuple = (), *, write: bool = False) -> list[dict]:
        connection = None
        try:
            factory = getattr(self.persistence, "connection_factory", None)
            if factory is None:
                raise PersistenceWriteError("calculation history requires PostgreSQL persistence")
            if not write:
                with read_connection(factory) as reader:
                    return [_record(row) for row in reader.execute(sql, params).fetchall()]
            connection = factory()
            rows = connection.execute(sql, params).fetchall()
            connection.commit()
            return [_record(row) for row in rows]
        except Exception as exc:
            if connection is not None and write:
                try:
                    connection.rollback()
                except Exception:
                    pass
            raise PersistenceWriteError("calculation history persistence failed") from exc
        finally:
            if connection is not None:
                connection.close()

    def start_run(self, owner_id: str, dataset_version_id: str, request_id: str | None,
                  parameters: dict, formula: str | None = None, metric_definition_id: str | None = None) -> dict:
        if not str(owner_id or "").strip() or not str(dataset_version_id or "").strip():
            raise ValueError("owner_id and dataset_version_id are required")
        scope = parameters.get("scope", {})
        if not isinstance(scope, Mapping) or not scope.get("classification"):
            raise ValueError("calculation scope is required")
        if not isinstance(scope.get("department_ids"), list):
            raise ValueError("calculation department_ids are required")
        parameters = dict(parameters)
        parameters["scope"] = dict(scope, visibility="private")
        run_id = "calc_" + uuid.uuid4().hex
        rows = self._query(
            "INSERT INTO calculation_runs "
            "(calculation_run_id,owner_id,dataset_version_id,metric_definition_id,request_id,status,formula,parameters,started_at) "
            f"VALUES (%s,%s,%s,%s,%s,'running',%s,%s::jsonb,NOW()) RETURNING {_SELECT}",
            (run_id, str(owner_id), str(dataset_version_id), metric_definition_id or None, request_id or None, formula,
             json.dumps(parameters, ensure_ascii=False, allow_nan=False, default=str)), write=True,
        )
        return rows[0]

    def record_inspection(self, owner_id, dataset_version_id, parameters, *, result=None, formula=None,
                          metric_definition_id=None, connection=None):
        """A sweep computes before writing. Persist its final state with the alert when possible."""
        scope = parameters.get('scope') or {}
        if not owner_id or not dataset_version_id or not scope.get('classification') or not isinstance(scope.get('department_ids'), list):
            raise ValueError('巡检缺少数据版本或归属范围。')
        parameters = dict(parameters, operation='alert_threshold', scope=dict(scope, visibility='private'))
        key = "calc_" + uuid.uuid4().hex
        sql = ("INSERT INTO calculation_runs (calculation_run_id,owner_id,dataset_version_id,metric_definition_id,"
               "status,formula,parameters,started_at,completed_at,result,error_code) "
               "VALUES (%s,%s,%s,%s,%s,%s,%s::jsonb,NOW(),NOW(),%s::jsonb,%s) RETURNING calculation_run_id")
        args = (key, owner_id, dataset_version_id, metric_definition_id, 'completed' if result is not None else 'failed',
                formula, json.dumps(parameters, ensure_ascii=False, allow_nan=False, default=str),
                json.dumps(result or {}, ensure_ascii=False, allow_nan=False, default=str),
                None if result is not None else 'inspection_incomplete')
        if connection is None:
            self._query(sql, args, write=True)
        else:
            connection.execute(sql, args)
        return key

    def _finish(self, run_id: str, status: str, result: dict, error_code: str | None) -> dict:
        rows = self._query(
            "UPDATE calculation_runs SET status=%s,result=%s::jsonb,error_code=%s,completed_at=NOW() "
            f"WHERE calculation_run_id=%s AND status='running' RETURNING {_SELECT}",
            (status, json.dumps(result, ensure_ascii=False, allow_nan=False, default=str),
             error_code, run_id), write=True,
        )
        if rows:
            return rows[0]
        existing = self.get(run_id)
        if existing is None:
            raise ValueError("calculation_run_not_found")
        if existing["status"] != status or existing["result"] != result or existing["error_code"] != error_code:
            raise ValueError("calculation_run_already_finished")
        return existing

    def complete_run(self, run_id: str, result: dict) -> dict:
        return self._finish(run_id, "completed", result, None)

    def fail_run(self, run_id: str, error_code: str) -> dict:
        return self._finish(run_id, "failed", {}, str(error_code))

    def get(self, run_id: str) -> dict | None:
        rows = self._query(f"SELECT {_SELECT} FROM calculation_runs WHERE calculation_run_id=%s", (run_id,))
        return rows[0] if rows else None

    def can_view(self, record: dict, principal: Principal) -> bool:
        # Calculation results are a user's filtered view, not the source dataset's shared contents.
        if record["owner_id"] != principal.user_id and not is_administrator(principal):
            return False
        parameters = record["parameters"]
        if record["owner_id"] == principal.user_id and not is_administrator(principal):
            snapshot = {"role": principal.role, "department": principal.department,
                        "clearance": principal.clearance,
                        "authorization_department_ids": sorted(principal.department_ids)}
            if any(key in parameters and parameters[key] != value for key, value in snapshot.items()):
                return False
        binding = parameters.get("metric_binding") or {}
        if binding.get("sharing") == "authorized":
            from app.semantics.sharing import document_evidence_allowed

            reference = (binding.get("provenance") or {}).get("verified_document", "")
            if not document_evidence_allowed(principal, reference):
                return False
        scope = parameters.get("scope", {})
        department_ids = scope.get("department_ids", [])
        # Older runs saved an empty scope when the owner had only a primary
        # department. Recover only that recorded department for that same owner;
        # current membership alone must not grant access to an old result.
        if (not department_ids and record["owner_id"] == principal.user_id
                and parameters.get("department")
                and parameters["department"] == principal.department):
            department_ids = [parameters["department"]]
        resource = ResourceScope(
            resource_type="calculation", resource_id=record["calculation_run_id"],
            owner_id=record["owner_id"], department_ids=department_ids,
            classification=scope.get("classification", ""), visibility="private",
            version_id=record["dataset_version_id"], status=record["status"],
        )
        if not authorization_decision(principal, resource, action=ACTION_VIEW, require_resource_scope=True).allowed:
            return False
        # Historical results survive retirement, but never bypass a tightened input scope.
        version_ids = [record["dataset_version_id"]]
        if parameters.get("operation") == "gross_margin":
            version_ids = parameters.get("source_version_ids")
            if (not isinstance(version_ids, list) or len(version_ids) != 2
                    or not all(isinstance(value, str) and value for value in version_ids)
                    or version_ids[0] != record["dataset_version_id"] or version_ids[0] == version_ids[1]):
                return False
        from app.storage.department_mapping import observation_allowed, rejected_older_output

        revision = parameters.get('department_mapping_revision')
        if not is_administrator(principal) and revision is not None and not observation_allowed(version_ids[0], revision):
            return False
        if not is_administrator(principal) and any(
            rejected_older_output(version_id, record.get('started_at') or record.get('created_at'))
            for version_id in version_ids
        ):
            return False
        return all(authorization_decision(
            principal, dataset_registry.scope_for_version(version_id),
            action=ACTION_VIEW, require_resource_scope=True,
        ).allowed for version_id in version_ids)

    def with_artifacts(self, record: dict, principal: Principal, *, candidates=None) -> dict:
        from app.storage.artifacts import artifact_sources_allowed
        candidates = (artifact_registry.list_active(owner_id=record["owner_id"])
                      if candidates is None else candidates)
        artifacts = []
        for artifact in candidates:
            ids = artifact.metadata.get("calculation_run_ids", [])
            if not isinstance(ids, list) or record["calculation_run_id"] not in ids:
                continue
            if not artifact_matches_run(artifact, record):
                continue
            if authorization_decision(principal, artifact.resource_scope, action=ACTION_VIEW,
                                      require_resource_scope=True).allowed and artifact_sources_allowed(artifact, principal):
                artifacts.append({"artifact_id": artifact.artifact_id, "artifact_type": artifact.artifact_type,
                                  "display_name": artifact.filename, "download_url": artifact.download_url})
        return dict(record, artifacts=artifacts)

    def list_for(self, principal: Principal, *, request_id: str | None = None,
                 trace_id: str | None = None, limit: int = 50, offset: int = 0) -> list[dict]:
        from itertools import islice

        limit = max(1, min(int(limit), 100))
        candidates = artifact_registry.list_active()
        return [
            self.with_artifacts(row, principal, candidates=candidates)
            for row in islice(self.iter_for(principal, request_id=request_id, trace_id=trace_id), offset, offset + limit)
        ]

    def iter_for(self, principal: Principal, *, request_id: str | None = None,
                 trace_id: str | None = None, provenance_ids: set[str] | None = None,
                 provenance_dataset_version: str = "", operation: str = ""):
        """Read visible calculations, optionally scoped to the graph's known inputs and outputs."""
        where, params = [], []
        if not is_administrator(principal):
            where.append("owner_id=%s")
            params.append(principal.user_id)
        if request_id:
            where.append("request_id=%s")
            params.append(request_id)
        if trace_id:
            where.append("parameters->>'trace_id'=%s")
            params.append(trace_id)
        if operation:
            where.append("parameters->>'operation'=%s")
            params.append(operation)
        if provenance_ids is not None:
            linked = ["metric_definition_id IS NOT NULL"]
            if provenance_ids:
                linked.append("calculation_run_id=ANY(%s::text[])")
                params.append(sorted(provenance_ids))
            if provenance_dataset_version:
                linked.extend(("dataset_version_id=%s",
                               "(parameters->>'operation'='gross_margin' AND parameters->'source_version_ids' ? %s)"))
                params.extend((provenance_dataset_version, provenance_dataset_version))
            where.extend(("status='completed'", "(" + " OR ".join(linked) + ")"))
        condition = " WHERE " + " AND ".join(where) if where else ""
        offset = 0
        while True:
            rows = self._query(
                f"SELECT {_SELECT} FROM calculation_runs{condition} "
                "ORDER BY created_at DESC,calculation_run_id DESC LIMIT 100 OFFSET %s",
                tuple(params + [offset]),
            )
            for row in rows:
                if self.can_view(row, principal):
                    yield row
            if len(rows) < 100:
                break
            offset += 100

    def verified_number_run(self, principal, rows):
        """Tool retries can save identical runs. Any other difference is ambiguous."""
        if not rows or not all(row and row["owner_id"] == principal.user_id
                               and row["status"] == "completed" for row in rows):
            return None
        if len(rows) > 1:
            transient = {"calculation_run_id", "started_at", "completed_at", "created_at"}
            def evidence(row):
                return {k: v for k, v in row.items() if k not in transient}
            first = evidence(rows[0])
            if any(evidence(row) != first for row in rows[1:]):
                return None
        return rows[0] if all(self.can_view(row, principal) for row in rows) else None

    def artifact_number_run(self, principal, ids):
        if not isinstance(ids, list) or not 1 <= len(ids) <= 20:
            return None
        return self.verified_number_run(principal, [self.get(key) for key in ids])

    def number_candidates(self, principal, session_id, requests):
        """Return a single unambiguous calculation per answer, after checking all runs."""
        rows = self._query(
            f"SELECT {_SELECT} FROM calculation_runs WHERE owner_id=%s AND request_id=ANY(%s::text[]) "
            "AND split_part(COALESCE(parameters->>'session_id',''),':',1)=%s AND status='completed' "
            "ORDER BY created_at,calculation_run_id",
            (principal.user_id, requests, session_id))
        groups = {}
        for row in rows:
            groups.setdefault(row["request_id"], []).append(row)
        return [row for group in groups.values() if (row := self.verified_number_run(principal, group))]

    def ids_for_turn(self, owner_id: str, session_id: str | None, request_id: str | None) -> list[str]:
        return [row["calculation_run_id"] for row in self._completed_for_turn(owner_id, session_id, request_id)]

    def _completed_for_turn(self, owner_id: str, session_id: str | None, request_id: str | None) -> list[dict]:
        session_id = _base_session(session_id)
        if not owner_id or not session_id or not request_id:
            return []
        return self._query(
            f"SELECT {_SELECT} FROM calculation_runs WHERE owner_id=%s AND request_id=%s "
            "AND split_part(COALESCE(parameters->>'session_id',''),':',1)=%s AND status='completed' "
            "ORDER BY created_at,calculation_run_id", (owner_id, request_id, session_id),
        )

    def turn_dataset_access(self, principal: Principal, session_id: str, request_id: str) -> tuple[set[str], bool]:
        """Authorize every calculation in this answer against the current grants."""
        if getattr(self.persistence, "connection_factory", None) is None:
            return set(), False
        names = set()
        for row in self._completed_for_turn(principal.user_id, session_id, request_id):
            if not self.can_view(row, principal):
                return set(), True
            if row['parameters'].get('filename'):
                names.add(str(row['parameters']['filename']))
        return names, False

    def turn_visible_datasets(self, principal: Principal, session_id: str, request_id: str) -> set[str]:
        return self.turn_dataset_access(principal, session_id, request_id)[0]

    def turn_access_denied(self, principal: Principal, session_id: str, request_id: str) -> bool:
        if getattr(self.persistence, "connection_factory", None) is None:
            return False
        return any(not self.can_view(row, principal) for row in
                   self._completed_for_turn(principal.user_id, session_id, request_id))

    def session_access_denied(self, principal: Principal, session_id: str) -> bool:
        if getattr(self.persistence, "connection_factory", None) is None:
            return False
        rows = self._query(f"SELECT {_SELECT} FROM calculation_runs WHERE owner_id=%s "
            "AND split_part(COALESCE(parameters->>'session_id',''),':',1)=%s AND status='completed'",
            (principal.user_id, _base_session(session_id)))
        return any(not self.can_view(row, principal) for row in rows)


calculation_storage = CalculationStorage()
