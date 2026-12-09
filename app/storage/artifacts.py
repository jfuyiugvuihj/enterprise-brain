"""Durable metadata and delivery boundary for generated artifacts.

R248 moved this registry off its own JSON sidecar and onto the canonical ``artifacts``
table (``migrations/0001_core_resource_versions.sql``). The table is the only source of
truth: every read asks it, every write goes through it, and nothing is kept in a private
copy between calls. Stable id, owner and lifecycle are columns - ``artifact_id``,
``owner_id`` and ``status`` / ``created_at`` / ``expires_at`` / ``deleted_at`` - rather
than keys inside a JSON blob, which is what roadmap V2 asks for.

What ``static/.artifact-metadata.json`` is now: a read-once import source, because a
deployment has bytes already registered under the old scheme. Nothing in this module
opens it for writing, and an import never overwrites a row the table already answers for
- the sidecar stopped being updated, so replaying it would turn a retired artifact back
into an active one.

Two limits stated rather than discovered:

* Which store is behind ``persistence`` is decided by ``build_persistence_adapter()``:
  PostgreSQL when ``PERSISTENCE_BACKEND=postgres`` (the shipped target), the shared
  control-plane journal otherwise. ``app/storage/persistence.py`` owns that switch; what
  this ticket removed is the *second*, per-registry copy this module used to keep.
* ``persistence=None`` selects :class:`InProcessArtifactStore`, durable for neither a
  restart nor a second worker. It exists so a caller that explicitly declines storage
  (the test registries) still sees one consistent view of its own rows. It is not a
  deployment option, and ``tests/test_r248_artifact_table_source.py`` pins that the
  shipped singleton never falls back to it.

Authorization is unchanged and lives elsewhere: ``resource_scope`` still hands the same
``ResourceScope`` to ``app.common.policy.authorization_decision``, and ``app/common/rbac.py``
remains the only source of the clearance and row-scope rules. This module calls those, it
does not restate them.
"""
from __future__ import annotations

import hashlib
import json
import mimetypes
import uuid
from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any

from app.agents.contracts import Principal, ResourceScope
from app.common.logger import logger
from app.common.policy import is_administrator
from app.storage.persistence import PersistenceWriteError, build_persistence_adapter

#: The collection name of the canonical table, and the ``resource_type`` its rows carry.
ARTIFACT_COLLECTION = "artifacts"
ARTIFACT_RESOURCE_TYPE = "artifact"

#: The sidecar this registry used to own. Read once at construction; never written again.
LEGACY_METADATA_NAME = ".artifact-metadata.json"

#: The columns of ``artifacts``: the twelve migration 0001 declares plus the two generation
#: lineage columns migration 0017 adds, in table order (the PostgreSQL adapter's INSERT names
#: this tuple in this order, and ``tests/test_r256_artifact_deleted_at_lands.py`` compares the
#: two positionally).
#: ``tests/test_r248_artifact_column_alignment.py`` compares this tuple, the field set of
#: :class:`ArtifactRecord` and the ``CREATE TABLE`` text against each other, so a column
#: the code never writes and a field no column can hold are both a red instead of a
#: surprise found the first time a restore is attempted.
ARTIFACT_COLUMNS = (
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
)

#: The two generation-lineage columns, and the only place in this repository that spells them
#: as *keys*. A writer hands its values to :meth:`ArtifactRegistry.register` as keyword
#: arguments; a reader gets them back through :meth:`ArtifactRecord.lineage_payload`. There is
#: therefore exactly one assembly for this pair, which
#: ``tests/test_r509_artifact_lineage_writer_source.py`` holds by AST instead of by memory.
#: ``NULL`` on a column means "this deployment never recorded which turn produced this", and
#: the surface answers that by leaving the key out entirely - never by publishing an empty
#: string, which the UI would read as "there is a source cell and it is blank" (R503 SS3.1).
ARTIFACT_LINEAGE_COLUMNS = ("session_id", "request_id")

#: The scope dimensions the ``artifacts`` table has no column for. They travel inside the
#: ``metadata`` jsonb, which is the only place this table can hold them - inventing a
#: second identity concept for them is what this list exists to prevent.
SCOPE_METADATA_KEYS = (
    "artifact_type",
    "filename",
    "department_ids",
    "classification",
    "visibility",
)


#: The name for the refusal this module raises when an owner cannot be recorded a department
#: for. The ``department_ids`` of a row come from the principal that generated the bytes, and
#: every later read of that row enforces *that* scope - with no department on either side
#: there is nothing to enforce, so registration refuses. Before this name existed the refusal
#: arrived as a bare ``ValueError``, and the leg that swallowed it printed
#: ``ArtifactRegistry.register``'s internal sentence straight into the customer's answer
#: (``docs/testing/r710-2026-10-06.md`` 第一节「问 2」). A caller that has to say the truth
#: out loud catches this type; it never string-matches a message.
def artifact_content_url(artifact_id: object) -> str:
    """产物正文地址的唯一写法：``ArtifactRecord.content_url`` 与终答贴图那一行都从这里取。

    地址长在两处各自拼一遍，迟早有一处漂——漂了屏上就是一张碎图，而台账里那枚件明明是好的。
    """
    return f"/api/v1/artifacts/{artifact_id}/content"


class ArtifactOwnerScopeMissing(ValueError):
    """The generating principal has no department, so no ``artifacts`` row can be recorded."""


def owner_department_scope(principal: Any) -> list[str]:
    """The department ids ``ArtifactRegistry.register`` would write for this owner.

    Empty means the registry will refuse the row. Leg work whose only product is such a row -
    the export leg writing a PDF nobody can register - asks this *before* doing the work, so
    the bytes and the claim about them never exist apart. The check and the write read this
    one function: a second copy of the rule is how a deployment ends up with a file on disk
    and zero rows in the table.
    """
    if principal is None:
        return []
    return sorted(
        {
            value
            for value in [
                str(getattr(principal, "department", "") or ""),
                *(
                    str(item or "")
                    for item in (getattr(principal, "department_ids", None) or [])
                ),
            ]
            if value
        }
    )


def owner_can_register_artifact(principal: Any) -> bool:
    """这一位属主能不能把生成物登记进台账：有部门，或者本来就是替整个租户行事的管理员。

    读那一侧早就是这条口径——``app/common/policy.py`` 的 ``administrator_scope`` 明写
    「管理员不被要求与资源同部门」，``app/common/rbac.py`` 也认「空部门行只有 admin 看得到」。
    写这一侧以前只问部门，于是同一个账号读得到别人的图、画不出自己的图：管理员没有部门
    （``users.department`` 为 NULL 是合法形状，``_bootstrap_admin_department`` 允许操作者不命名），
    问一句「画张柱状图」就被 preflight 拦下，屏上只剩一张表。10-07 业主裁定改这一格。
    管理员名下那枚件仍然不带部门：别人看不见它，这正是既有语义，不新增例外。
    """
    return bool(owner_department_scope(principal)) or is_administrator(principal)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _as_datetime(value: Any) -> datetime | None:
    """One instant, however the store surfaced it: a ``TIMESTAMPTZ`` or ISO text.

    A naive timestamp stays an error on purpose. ``expires_at`` is compared against the
    wall clock to decide whether bytes may still be handed out, and "noon" in an
    unspecified zone is not an answer to that question.
    """
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        parsed = value
    else:
        parsed = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("artifact timestamps must include a timezone")
    return parsed.astimezone(timezone.utc)


def _to_iso(value: Any) -> str | None:
    """Fold every timestamp leg onto one canonical UTC ISO string.

    PostgreSQL answers a ``TIMESTAMPTZ`` column with a ``datetime`` and the control-plane
    journal answers with the text it was given. Left as is, "did this record survive the
    restart" becomes a question about Python types, so both legs are normalized here -
    before the write as well as after the read, which is why a row this module stores
    reads back byte-identical.
    """
    parsed = _as_datetime(value)
    return None if parsed is None else parsed.isoformat()


def _lineage_value(value: Any) -> str | None:
    """One recorded lineage value, or ``None`` for "nobody recorded it".

    Blank collapses to ``None`` rather than to ``""`` because the table is nullable and the
    surface promises exactly two answers: the row names the generating turn, or the key is
    absent. Two spellings of "unrecorded" is how a third one - "there was no question" -
    starts looking legitimate.
    """
    text = str(value or "").strip()
    return text or None


def normalize_lineage(carrier: Mapping[str, Any] | None = None, **values: Any) -> dict[str, str | None]:
    """Project any carrier onto the two canonical lineage names - the single assembly.

    Accepts whatever the caller already has in hand (a stored row, a record, or two keyword
    arguments) and answers the same dict: both names, each folded by :func:`_lineage_value`.
    Nothing is invented and nothing is dropped: a caller that wants only the recorded keys
    filters on the value, which is what :meth:`ArtifactRecord.lineage_payload` does.
    """
    source = dict(carrier or {})
    source.update(values)
    return {name: _lineage_value(source.get(name)) for name in ARTIFACT_LINEAGE_COLUMNS}


def _as_mapping(value: Any) -> dict[str, Any]:
    """Read the ``metadata`` column whichever shape the backend used (jsonb, text, dict)."""
    if isinstance(value, Mapping):
        return dict(value)
    if isinstance(value, (str, bytes, bytearray)):
        try:
            decoded = json.loads(value)
        except (TypeError, ValueError, json.JSONDecodeError):
            logger.warning("[Artifacts] metadata column is not readable JSON; scope treated as empty")
            return {}
        return dict(decoded) if isinstance(decoded, Mapping) else {}
    return {}


def _hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass
class ArtifactRecord:
    """One row of the ``artifacts`` table, with its fields named after its columns.

    The scope dimensions the table keeps inside ``metadata`` are exposed as the attributes
    the delivery code already reads - ``artifact_type``, ``filename``, ``storage_path``,
    ``department_ids``, ``classification``, ``visibility``. They are views of stored
    columns, not a second set of state that could disagree with the row: which is also why
    ``dataclasses.fields()`` of this class and the ``CREATE TABLE`` column list are
    expected to be the same set (R248 J-2).
    """

    artifact_id: str
    owner_id: str
    resource_type: str
    resource_id: str
    storage_key: str
    content_sha256: str
    status: str
    created_at: str
    source_version_id: str | None = None
    session_id: str | None = None
    request_id: str | None = None
    expires_at: str | None = None
    deleted_at: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def artifact_type(self) -> str:
        return str(self.metadata.get("artifact_type") or "")

    @property
    def filename(self) -> str:
        stored = str(self.metadata.get("filename") or "")
        return stored or Path(self.storage_key).name

    @property
    def storage_path(self) -> str:
        """The delivery path: the ``storage_key`` column under another name.

        Kept because every caller of this registry - the content route, the delete route,
        the export route - reads ``storage_path``. Renaming it here would be a second
        change with no bearing on where the bytes are.
        """
        return self.storage_key

    @property
    def department_ids(self) -> list[str]:
        values = self.metadata.get("department_ids")
        if not isinstance(values, (list, tuple, set)):
            return []
        return sorted({str(value) for value in values if str(value)})

    @property
    def classification(self) -> str:
        return str(self.metadata.get("classification") or "internal")

    @property
    def visibility(self) -> str:
        return str(self.metadata.get("visibility") or "private")

    @property
    def content_url(self) -> str:
        return artifact_content_url(self.artifact_id)

    @property
    def download_url(self) -> str:
        return f"/api/v1/artifacts/{self.artifact_id}/download"

    @property
    def resource_scope(self) -> ResourceScope:
        return ResourceScope(
            resource_type="artifact",
            resource_id=self.artifact_id,
            owner_id=self.owner_id,
            department_ids=list(self.department_ids),
            classification=self.classification,
            visibility=self.visibility,
            version_id=self.source_version_id,
            status=self.status,
        )

    @property
    def media_type(self) -> str:
        return mimetypes.guess_type(self.filename)[0] or "application/octet-stream"

    def is_active(self, now: datetime | None = None) -> bool:
        if self.status != "active":
            return False
        expiry = _as_datetime(self.expires_at)
        return expiry is None or expiry > (now or _utc_now())

    def public_payload(self) -> dict:
        return {
            "artifact_id": self.artifact_id,
            "artifact_type": self.artifact_type,
            "content_url": self.content_url,
            "download_url": self.download_url,
            "expires_at": self.expires_at,
        }

    def lineage_payload(self) -> dict[str, str]:
        """Which turn generated this row, as far as the table knows it.

        Keys are omitted when the column is NULL: "not recorded" has to look different from
        "recorded as nothing", and an empty string or a placeholder would let a screen draw one
        face for two different facts. The names come from
        :data:`ARTIFACT_LINEAGE_COLUMNS` through :func:`normalize_lineage`, so a caller cannot
        get a lineage key that this module has not stored.
        """
        return {
            name: value
            for name, value in normalize_lineage(vars(self)).items()
            if value is not None
        }


class InProcessArtifactStore:
    """Rows held for the life of the process, for callers that decline durable storage.

    It mirrors the shape of the persistence adapters - ``upsert``/``get``/``list`` over a
    collection name, the same refusal of an ``artifacts`` row with no owner, copies handed
    back so a caller cannot mutate a stored row through a record - so a registry built on it
    behaves the way it behaves on the table, only with the table missing.

    That is also its whole limit: a restart loses it and a second worker never sees it,
    which is the failure R248 was written to remove. Production passes
    ``build_persistence_adapter()``; nothing here is a substitute for that, and the shipped
    singleton is pinned not to use it.
    """

    #: Read by callers that have to say honestly whether a record outlives this process.
    durable = False

    def __init__(self) -> None:
        self._rows: dict[str, dict[str, Any]] = {}
        self._lock = RLock()

    def _collection(self, collection: str) -> str:
        name = str(collection or "").strip()
        if name != ARTIFACT_COLLECTION:
            raise ValueError(f"unsupported in-process collection: {name}")
        return name

    def upsert(self, collection: str, record_id: str, record: Mapping[str, Any]) -> dict[str, Any]:
        self._collection(collection)
        if not str(record.get("owner_id") or "").strip():
            raise ValueError("owner_id is required for protected records")
        row = deepcopy(dict(record))
        row["artifact_id"] = str(record_id)
        with self._lock:
            self._rows[row["artifact_id"]] = row
        # 交回副本：调用方改 returned["metadata"] 不许顺着改到存着的那一行。
        return deepcopy(row)

    def get(self, collection: str, record_id: str) -> dict[str, Any] | None:
        self._collection(collection)
        with self._lock:
            row = self._rows.get(str(record_id))
        return deepcopy(row) if row is not None else None

    def list(self, collection: str) -> list[dict[str, Any]]:
        self._collection(collection)
        with self._lock:
            rows = [deepcopy(row) for row in self._rows.values()]
        # Same order the adapters answer in, so a registry cannot depend on insertion order.
        return sorted(rows, key=lambda row: _to_iso(row.get("created_at")) or "", reverse=True)


def _to_row(record: ArtifactRecord) -> dict[str, Any]:
    """One record as the table wants it: every column, named, including the nullable ones.

    The key set *is* :data:`ARTIFACT_COLUMNS`, which is what makes "the table is the source
    of truth" a checkable statement rather than a claim - a column dropped here is a value
    that quietly stops surviving a restart, and
    ``tests/test_r248_artifact_column_alignment.py`` fails on that.
    """
    return {
        "artifact_id": record.artifact_id,
        "owner_id": record.owner_id,
        "resource_type": record.resource_type or ARTIFACT_RESOURCE_TYPE,
        "resource_id": record.resource_id or record.artifact_id,
        "source_version_id": record.source_version_id,
        "storage_key": record.storage_key,
        "content_sha256": record.content_sha256,
        "status": record.status,
        "expires_at": record.expires_at,
        "deleted_at": record.deleted_at,
        "created_at": record.created_at,
        "session_id": record.session_id,
        "request_id": record.request_id,
        # 深拷贝：``dict(metadata)`` 只挡一层，部门列表仍会与记录共享同一枚对象。
        "metadata": deepcopy(record.metadata),
    }


class ArtifactRegistry:
    """The ``artifacts`` table, read on every call and written on every change.

    There is no cache of records behind this class: ``get`` and ``list_active`` ask the
    store each time, so a second worker and the next restart answer with the same rows, and
    a record retired by one of them cannot be served from another's memory. ``_lock``
    serializes a write with its own read-back inside this process; it is not cross-process
    concurrency control and does not claim to be - the table is what two processes
    reconcile against.
    """

    def __init__(
        self,
        root: str | Path,
        metadata_path: str | Path | None = None,
        persistence=None,
        *,
        import_legacy_metadata: bool = True,
    ):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.metadata_path = Path(metadata_path or self.root / LEGACY_METADATA_NAME).resolve()
        self._lock = RLock()
        self.persistence = persistence if persistence is not None else InProcessArtifactStore()
        #: Read-only import accounting for the retired sidecar (R248): what was carried
        #: into the table, what the table already answered for, what was unreadable.
        self.legacy_imported = 0
        self.legacy_skipped = 0
        self.legacy_rejected = 0
        if import_legacy_metadata:
            self._import_legacy_metadata()

    def _contained_path(self, value: str | Path, *, must_exist: bool) -> Path:
        path = Path(value).resolve(strict=must_exist)
        try:
            path.relative_to(self.root)
        except ValueError as exc:
            raise ValueError("artifact storage path escapes registry root") from exc
        return path

    # --------------------------------------------------------------- the retired sidecar
    def _import_legacy_metadata(self) -> None:
        """Copy the retired JSON sidecar into the table once, then never write to it.

        The file is opened with ``read_text`` and nothing in this module can create, rename
        or replace it (pinned by ``tests/test_r248_json_writepoints.py``). A row the store
        already answers for is *skipped*, not overwritten: the table is the source of truth
        and the sidecar stopped being updated when writes moved, so replaying it over a
        live row would turn a retired artifact back into an active one.

        Failures are logged and counted rather than raised. This runs while the module is
        imported, and a malformed file left over from the old scheme is not a reason the
        platform cannot start.
        """
        if not self.metadata_path.exists():
            return
        try:
            payload = _as_mapping(json.loads(self.metadata_path.read_text(encoding="utf-8")))
            entries = payload.get("artifacts", [])
        except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
            logger.warning(
                f"[Artifacts] legacy sidecar could not be read, import skipped: {type(exc).__name__}: {exc}"
            )
            return
        if not isinstance(entries, list):
            logger.warning("[Artifacts] legacy sidecar has no artifact list, import skipped")
            return
        for raw in entries:
            record = self._coerce_record(raw)
            if record is None:
                self.legacy_rejected += 1
                continue
            with self._lock:
                if self.persistence.get(ARTIFACT_COLLECTION, record.artifact_id) is not None:
                    self.legacy_skipped += 1
                    continue
                self.persistence.upsert(ARTIFACT_COLLECTION, record.artifact_id, _to_row(record))
                self.legacy_imported += 1
        if self.legacy_imported or self.legacy_rejected:
            logger.warning(
                f"[Artifacts] legacy sidecar import: {self.legacy_imported} carried into the "
                f"{ARTIFACT_COLLECTION} table, {self.legacy_skipped} already present, "
                f"{self.legacy_rejected} rejected"
            )

    # ------------------------------------------------------------------ rows <-> records
    def _coerce_record(self, raw: Any) -> ArtifactRecord | None:
        """Build a record from a stored row, or from one entry of the retired sidecar.

        Both shapes arrive here because both were written by this module. The flat keys
        (``storage_path``, ``artifact_type``, ``department_ids`` ...) belong to the sidecar;
        the column names belong to the table. Nothing else accepts the flat vocabulary, so
        the format that is being retired stays confined to this function.

        A row that cannot be described is refused rather than delivered: no id, no owner,
        no digest or a ``storage_key`` outside the registry root is not a weakened record,
        it is a record this process should not hand bytes for.
        """
        if not isinstance(raw, Mapping):
            return None
        metadata = _as_mapping(raw.get("metadata"))
        scope: dict[str, Any] = {}
        for key in SCOPE_METADATA_KEYS:
            if key in metadata:
                scope[key] = metadata[key]
            elif key in raw:
                scope[key] = raw[key]
        for key in ("calculation_run_ids", "source_version_ids"):
            identifiers = metadata.get(key)
            if isinstance(identifiers, list) and all(isinstance(item, str) and item for item in identifiers):
                scope[key] = identifiers
        for key in ("source_documents", "source_artifact_ids"):
            if key in metadata:
                scope[key] = metadata[key]
        if metadata.get('source_alert_id') is not None:
            scope['source_alert_id'] = int(metadata['source_alert_id'])
        if metadata.get('report_part_key'):
            scope['report_part_key'] = str(metadata['report_part_key'])
        artifact_id = str(raw.get("artifact_id") or "")
        storage_key = str(raw.get("storage_key") or raw.get("storage_path") or "")
        try:
            record = ArtifactRecord(
                artifact_id=artifact_id,
                owner_id=str(raw.get("owner_id") or ""),
                resource_type=str(raw.get("resource_type") or ARTIFACT_RESOURCE_TYPE),
                resource_id=str(raw.get("resource_id") or artifact_id),
                storage_key=storage_key,
                content_sha256=str(raw.get("content_sha256") or ""),
                status=str(raw.get("status") or ""),
                created_at=_to_iso(raw.get("created_at")) or "",
                source_version_id=str(raw["source_version_id"]) if raw.get("source_version_id") else None,
                **normalize_lineage(raw),
                expires_at=_to_iso(raw.get("expires_at")),
                deleted_at=_to_iso(raw.get("deleted_at")),
                metadata=scope,
            )
        except (TypeError, ValueError) as exc:
            logger.warning(
                f"[Artifacts] artifact {artifact_id or '<missing id>'} is unreadable: "
                f"{type(exc).__name__}: {exc}"
            )
            return None
        missing = [
            name
            for name, value in (
                ("artifact_id", record.artifact_id),
                ("owner_id", record.owner_id),
                ("status", record.status),
                ("storage_key", record.storage_key),
                ("content_sha256", record.content_sha256),
            )
            if not value
        ]
        if missing:
            logger.warning(
                f"[Artifacts] artifact {artifact_id or '<missing id>'} refused: required "
                f"column(s) empty: {', '.join(missing)}"
            )
            return None
        try:
            self._contained_path(record.storage_key, must_exist=False)
        except ValueError as exc:
            logger.warning(f"[Artifacts] artifact {record.artifact_id} refused: {exc}")
            return None
        return record

    def _read(self, artifact_id: str) -> ArtifactRecord | None:
        row = self.persistence.get(ARTIFACT_COLLECTION, str(artifact_id))
        if row is None:
            return None
        record = self._coerce_record(row)
        if record is None:
            logger.warning(f"[Artifacts] stored row {artifact_id} is not deliverable and was skipped")
        return record

    def _read_all(self) -> list[ArtifactRecord]:
        records = []
        for row in self.persistence.list(ARTIFACT_COLLECTION) or []:
            record = self._coerce_record(row)
            if record is not None:
                records.append(record)
        return records

    def _write(self, record: ArtifactRecord) -> ArtifactRecord:
        """Store one row, then hand back what the store says about it.

        The read-back is the point, not a spare query. ``register`` used to return the
        object it had just built, which let the write shape and the read shape drift apart
        without anything noticing - the exact failure this ticket exists to remove. If a
        row is not there after its write was accepted, the write did not land, and that is
        reported as a persistence failure rather than answered with an artifact nobody can
        find again.
        """
        self.persistence.upsert(ARTIFACT_COLLECTION, record.artifact_id, _to_row(record))
        stored = self._read(record.artifact_id)
        if stored is None:
            raise PersistenceWriteError(
                f"artifact row {record.artifact_id} is not readable after its write was accepted"
            )
        return stored

    def register(
        self,
        storage_path: str | Path,
        *,
        artifact_type: str,
        principal: Principal,
        classification: str = "internal",
        visibility: str = "private",
        source_version_id: str | None = None,
        session_id: str | None = None,
        request_id: str | None = None,
        expires_at: datetime | None = None,
        calculation_run_ids: list[str] | None = None,
        source_documents: list[dict] | None = None,
        source_artifact_ids: list[str] | None = None,
        source_alert_id: int | None = None,
        report_part_key: str = '',
        source_version_ids: list[str] | None = None,
    ) -> ArtifactRecord:
        """Store the bytes' row, and - when the caller knows them - the turn that made them.

        ``session_id`` / ``request_id`` are the two migration 0017 columns. They are optional
        on purpose: a caller that cannot name the generating turn must produce a row that says
        so, which is why an empty value collapses to ``None`` here instead of being stored as
        ``""``. They are never read off the *reading* principal; that is the accessing call's
        identity, and putting it on the row is the false lineage R503 blade K2 names.
        """
        if principal.status != "active" or not principal.user_id:
            raise PermissionError("active principal is required to create an artifact")
        if not artifact_type.strip():
            raise ValueError("artifact type is required")
        path = self._contained_path(storage_path, must_exist=True)
        departments = owner_department_scope(principal)
        if not departments and not is_administrator(principal):
            raise ArtifactOwnerScopeMissing("artifact owner must have a department scope")
        if expires_at is not None and expires_at.tzinfo is None:
            raise ValueError("artifact expiry must include a timezone")

        artifact_id = uuid.uuid4().hex
        record = ArtifactRecord(
            artifact_id=artifact_id,
            owner_id=str(principal.user_id),
            resource_type=ARTIFACT_RESOURCE_TYPE,
            resource_id=artifact_id,
            source_version_id=source_version_id,
            **normalize_lineage(session_id=session_id, request_id=request_id),
            storage_key=str(path),
            content_sha256=_hash_file(path),
            status="active",
            created_at=_to_iso(_utc_now()) or "",
            expires_at=_to_iso(expires_at),
            deleted_at=None,
            metadata={
                "artifact_type": artifact_type,
                "filename": path.name,
                "department_ids": departments,
                "classification": classification,
                "visibility": visibility,
                **({'required_department_ids': departments} if principal.department_ids else {}),
            },
        )
        if calculation_run_ids:
            record.metadata["calculation_run_ids"] = list(dict.fromkeys(calculation_run_ids))
        if source_documents:
            record.metadata["source_documents"] = source_documents
        if source_artifact_ids:
            record.metadata["source_artifact_ids"] = list(dict.fromkeys(source_artifact_ids))
        if source_alert_id is not None:
            record.metadata['source_alert_id'] = int(source_alert_id)
        if report_part_key:
            record.metadata['report_part_key'] = str(report_part_key)
        if source_version_ids is not None:
            record.metadata["source_version_ids"] = list(dict.fromkeys(source_version_ids))
        with self._lock:
            return self._write(record)

    # ------------------------------------------------------------------------ read paths
    # ``get`` answers for any id and ``get_active`` for one id; the access rule is not
    # restated in either, it is ``app.common.policy.authorization_decision``'s.

    def get(self, artifact_id: str) -> ArtifactRecord | None:
        """Read one row back from the table, or ``None`` when there is no such row.

        A store that cannot answer raises: when the source of truth is unreachable, "there
        is no such artifact" is a statement about the table and this module is not allowed
        to make it up. The delivery routes turn that into a 500, which is the honest
        reading of an outage; a 404 would report a deletion nobody performed.
        """
        with self._lock:
            return self._read(artifact_id)

    def get_active(self, artifact_id: str) -> ArtifactRecord | None:
        record = self.get(artifact_id)
        if record is None or not record.is_active():
            return None
        path = self._contained_path(record.storage_path, must_exist=False)
        if not path.is_file():
            return None
        return record

    def list_active(
        self,
        *,
        artifact_type: str | None = None,
        owner_id: str | None = None,
    ) -> list[ArtifactRecord]:
        """Every record that could actually be delivered right now, newest first.

        ``get`` answers for any id and ``get_active`` for one id; a list needs the same
        two liveliness checks ``get_active`` already makes - the record has not been
        retired, has not expired, and its bytes are still on disk - because a catalogue
        that advertises an artifact which 404s on open has described a state this process
        did not produce. Deciding *who* may see a record stays out of here on purpose:
        that is the policy's job, and a second copy of the access rule in the registry is
        how two chains start disagreeing.
        """
        with self._lock:
            candidates = [
                record
                for record in self._read_all()
                if record.status == "active"
                and (artifact_type is None or record.artifact_type == artifact_type)
                and (owner_id is None or record.owner_id == str(owner_id))
            ]
        deliverable = [
            record
            for record in candidates
            if record.is_active()
            and self._contained_path(record.storage_path, must_exist=False).is_file()
        ]
        return sorted(deliverable, key=lambda item: (item.created_at, item.artifact_id), reverse=True)

    def soft_delete(self, artifact_id: str) -> bool:
        """Retire the row: ``status`` flips to ``deleted``, the row itself stays.

        Erasing it would take the audit trail with it, which is what the delete route
        reconstructs its ``before_summary`` from. ``deleted_at`` is stamped because the
        table has the column; whether it comes back depends on the store (see
        :func:`_to_row`), so ``status`` remains the lifecycle fact every read path tests.
        """
        with self._lock:
            record = self._read(artifact_id)
            if record is None or record.status != "active":
                return False
            record.status = "deleted"
            record.deleted_at = _to_iso(_utc_now())
            self._write(record)
            return True


_STATIC_ROOT = Path(__file__).resolve().parents[2] / "static"
#: The control-plane store the shipped registry reads and writes: the ``artifacts`` table
#: when ``PERSISTENCE_BACKEND=postgres``, the shared journal otherwise. Never
#: :class:`InProcessArtifactStore` - that one exists only for a caller that asks for it by
#: passing no store at all, and tests/test_r248_artifact_table_source.py holds that line.
_PERSISTENCE = build_persistence_adapter()
artifact_registry = ArtifactRegistry(_STATIC_ROOT, persistence=_PERSISTENCE)


def artifact_sources_allowed(record: ArtifactRecord, principal: Principal, *, _visited=None) -> bool:
    """Recheck current input access, including the row-filtered calculation identity."""
    from app.storage.calculations import calculation_storage
    from app.storage.datasets import dataset_registry
    from app.common.permissions import ACTION_VIEW
    from app.common.policy import authorization_decision, is_administrator
    from app.storage.department_mapping import mapping_for_path, rejected_older_output

    from app.common.departments import canonical_department

    required_departments = record.metadata.get('required_department_ids')
    if required_departments and not is_administrator(principal):
        current_departments = {canonical_department(value) for value in (principal.department, *principal.department_ids)}
        if record.owner_id != principal.user_id or not {canonical_department(value) for value in required_departments}.issubset(current_departments):
            return False
    visited = set(_visited or ())
    if record.artifact_id in visited:
        return False
    visited.add(record.artifact_id)
    for artifact_id in record.metadata.get("source_artifact_ids", []):
        source_artifact = artifact_registry.get_active(artifact_id)
        if source_artifact is None or not authorization_decision(principal,
                source_artifact.resource_scope, action=ACTION_VIEW, require_resource_scope=True).allowed:
            return False
        if not artifact_sources_allowed(source_artifact, principal, _visited=visited):
            return False

    version_ids = dict.fromkeys([record.source_version_id, *record.metadata.get("source_version_ids", [])])
    for version_id in filter(None, version_ids):
        if not is_administrator(principal) and rejected_older_output(version_id, record.created_at):
            return False
        source = dataset_registry.scope_for_version(version_id)
        if not authorization_decision(principal, source, action=ACTION_VIEW, require_resource_scope=True).allowed:
            return False
    for run_id in record.metadata.get("calculation_run_ids", []):
        run = calculation_storage.get(run_id)
        if run is None or not calculation_storage.can_view(run, principal):
            return False
    documents = record.metadata.get("source_documents", [])
    if documents:
        from app.rag.filters import resolve_document_retrieval_scope
        from app.rag.indexing import read_index_metadata, default_metadata_path, document_index_id
        from app.documents.catalog import current_documents, list_document_versions
        catalog = {row["filename"]: row for row in current_documents()}
        scope = resolve_document_retrieval_scope(principal)
        versions, _current = read_index_metadata(default_metadata_path())
        indexes = {item.index_version_id: item for item in versions}
        for source in documents:
            row = catalog.get(source["source_name"])
            if row is None or not scope.allows(row):
                return False
            historical = next((item for item in list_document_versions(source["source_name"])
                if str(item.get("version")) == str(source.get("version_id"))), None)
            index = indexes.get(source.get("index_version_id"))
            if historical is None or not scope.allows(historical):
                return False
            path = str(historical.get('storage_path') or '')
            if (not is_administrator(principal) and Path(path).suffix.lower() in {'.csv', '.xlsx'}):
                try:
                    mapping = mapping_for_path(path)
                except (RuntimeError, OSError):
                    return False
                if mapping is not None and (not mapping or record.created_at < mapping['published_at'].isoformat()):
                    return False
            if index is None or index.index_id != document_index_id(source["source_name"]) or index.status not in {"published", "superseded"}:
                return False
    return True


def register_artifact(
    storage_path: str | Path,
    *,
    artifact_type: str,
    principal: Principal,
    classification: str = "internal",
    visibility: str = "private",
    source_version_id: str | None = None,
    session_id: str | None = None,
    request_id: str | None = None,
    expires_at: datetime | None = None,
    calculation_run_ids: list[str] | None = None,
    source_documents: list[dict] | None = None,
    source_artifact_ids: list[str] | None = None,
    source_alert_id: int | None = None,
    report_part_key: str = '',
    source_version_ids: list[str] | None = None,
) -> ArtifactRecord:
    return artifact_registry.register(
        storage_path,
        artifact_type=artifact_type,
        principal=principal,
        classification=classification,
        visibility=visibility,
        source_version_id=source_version_id,
        session_id=session_id,
        request_id=request_id,
        expires_at=expires_at,
        calculation_run_ids=calculation_run_ids,
        source_documents=source_documents,
        source_artifact_ids=source_artifact_ids,
        source_alert_id=source_alert_id,
        report_part_key=report_part_key,
        source_version_ids=source_version_ids,
    )
