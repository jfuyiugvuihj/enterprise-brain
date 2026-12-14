"""Reuse a verified render while giving each requesting user a separate file."""

from datetime import date
import hashlib
import json
from pathlib import Path
import shutil
from tempfile import NamedTemporaryFile

from app.common import cache
from app.common.logger import logger
from app.semantics.result_cache import result_generation, shared_row_scope
from app.storage import artifacts


def _chart_digest(path):
    with open(path, "rb") as image:
        return hashlib.file_digest(image, "sha256").hexdigest()


def pdf_render_spec(title, sections, chart_paths):
    """Describe the actual PDF inputs without identifying another user's files."""
    try:
        ordered_sections = [
            {**{key: value for key, value in section.items() if key != "path"},
             "image_sha256": _chart_digest(section["path"])}
            if section.get("type") == "chart" else section
            for section in sections
        ]
        return {"title": title, "sections": ordered_sections,
                "appendix_images": [_chart_digest(path) for path in chart_paths]}
    except (OSError, ValueError, TypeError, KeyError):
        return None


def render_key(kind, source, principal, spec):
    scope = shared_row_scope(principal)
    if spec is None or not scope or not source.version_id or not source.content_sha256:
        return None
    identity = {
        "artifact": kind,
        "dataset_id": source.dataset_id,
        "version_id": source.version_id,
        "sha256": source.content_sha256,
        "access": scope,
        "render_date": date.today().isoformat() if kind == "report" else None,
        "render_input": spec,
    }
    try:
        encoded = json.dumps(identity, sort_keys=True, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError):
        return None
    digest = hashlib.sha256(encoded.encode()).hexdigest()
    return f"shared-render:v1:{cache.AUTHORIZATION_DATA_REVISION}:{digest}"


def reserve_render(key, kind, version_id, *, regenerate=False, registry=None):
    slot = result_generation(key, refresh=regenerate)
    if not slot or regenerate:
        return slot, None
    copy = None
    try:
        artifact_id = cache.get_redis().get(slot)
        if isinstance(artifact_id, bytes):
            artifact_id = artifact_id.decode("ascii")
        record = (registry or artifacts.artifact_registry).get_active(artifact_id) if artifact_id else None
        if (record is None or record.artifact_type != kind or record.source_version_id != version_id
                or record.metadata.get("source_documents")
                or (kind != "report" and record.metadata.get("source_artifact_ids"))
                or record.metadata.get("source_alert_id") is not None):
            return slot, None
        source = Path(record.storage_path)
        with source.open("rb") as original:
            with NamedTemporaryFile(dir=source.parent, prefix=source.stem[:60] + "-",
                                    suffix=source.suffix, delete=False) as output:
                copy = Path(output.name)
                shutil.copyfileobj(original, output)
        with copy.open("rb") as output:
            if hashlib.file_digest(output, "sha256").hexdigest() == record.content_sha256:
                return slot, str(copy)
    except Exception as exc:
        logger.warning("[SharedRender] read bypassed: %s", type(exc).__name__)
    if copy is not None:
        try:
            copy.unlink(missing_ok=True)
        except OSError as exc:
            logger.warning("[SharedRender] copy cleanup failed: %s", type(exc).__name__)
    return slot, None


def remember_render(slot, artifact):
    if not slot:
        return
    try:
        cache.get_redis().setex(slot, cache.answer_cache_ttl_seconds(), artifact.artifact_id)
    except Exception as exc:
        logger.warning("[SharedRender] write bypassed: %s", type(exc).__name__)
