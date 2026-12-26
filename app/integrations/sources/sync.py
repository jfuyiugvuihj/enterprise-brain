"""Version and publish a shared directory without writing to its source."""
from contextlib import contextmanager
import logging
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException

from app.integrations.access import db
from .nextcloud import Client, cursor
from .files import EXTENSIONS, PREFIX, candidates, configured, directory, read

log = logging.getLogger(__name__)


@contextmanager
def exclusive(source):
    # Session lock survives short commits. Do not hold a transaction across embedding.
    with db() as conn:
        conn.autocommit = True
        locked = conn.execute("SELECT pg_try_advisory_lock(hashtextextended(%s, 0)) AS ok",
                              ("directory:" + source.key,)).fetchone()
        if not locked["ok"]:
            raise HTTPException(409, "此目录正在同步，请稍后刷新。")
        yield conn


def _publish(conn, source, row, data, digest, still_current, revision):
    from app.api.v1 import chat
    name, version = row["filename"], row["version"] + 1
    existing = conn.execute("""
        SELECT * FROM document_versions WHERE filename=%s ORDER BY version DESC LIMIT 1
    """, (name,)).fetchone()
    if existing and (existing["owner_id"] != "directory:" + source.key
                     or existing["department"] != source.department
                     or existing["classification"] != source.classification
                     or existing["visibility"] != "private"):
        raise ValueError("catalog mismatch")

    def checkpoint(tx):
        if not still_current():
            raise ValueError("source changed")
        active = tx.execute("""SELECT 1 FROM integration_directories
                    WHERE source_id=%s AND enabled AND scope=%s AND revision=%s FOR SHARE""",
                    (source.key, source.scope, revision)).fetchone()
        if not active:
            raise ValueError("source disabled")
        saved = tx.execute("""UPDATE integration_directory_files SET state='ready', digest=%s,
                   version=%s, updated_at=now() WHERE object_id=%s AND version=%s RETURNING object_id""",
                   (digest, version, row["object_id"], version - 1)).fetchone()
        if not saved:
            raise ValueError("checkpoint changed")

    if existing and existing["version"] == version:
        # Recover an interrupted import only when the stored copy and live source
        # agree and the index exists. Never infer identity from a display name.
        from app.rag.pg_store import document_vector_rows
        with conn.transaction():
            if (Path(existing["storage_path"]).read_bytes() != data
                    or not document_vector_rows(filename=name, connection=conn)):
                raise ValueError("partial publication")
            checkpoint(conn)
        return
    if (existing["version"] if existing else 0) != version - 1:
        raise ValueError("catalog mismatch")

    path = chat.build_storage_path(chat.DOCUMENTS_DIR, uuid4().hex, Path(name).suffix)
    with path.open("xb") as stream:
        stream.write(data)
    try:
        extraction = chat.extract_document_with_reports(str(path))
        if not chat.evaluate_index_eligibility(extraction.text, size_bytes=len(data)).eligible:
            raise ValueError("not eligible for indexing")
        added, _, _, _ = chat._publish_uploaded_document_pg(
            filename=name, version=version, owner_id="directory:" + source.key,
            department=source.department, classification=source.classification,
            storage_path=str(path), written=len(data), content=extraction.text, existing=existing,
            pdf_pages=extraction.pdf.pages if extraction.pdf else None,
            pdf_extraction=chat._pdf_extraction_cell(extraction), text_origins=extraction.text_origins,
            source_checkpoint=checkpoint,
        )
        if not added:
            raise ValueError("index not committed")
    except Exception:
        # A late mirror error must never remove the file of a committed version.
        if not conn.execute("SELECT 1 FROM document_versions WHERE storage_path=%s",
                            (str(path),)).fetchone():
            path.unlink(missing_ok=True)
        raise


def _rows(conn, source):
    return conn.execute("SELECT * FROM integration_directory_files WHERE source_id=%s",
                        (source.key,)).fetchall()


def _sync_files(conn, source, reader, grant):
    rows = _rows(conn, source)
    cloud = source.nextcloud is not None
    mode = None
    if cloud:
        if not grant["cloud_id"]:
            raise PermissionError("unbound directory")
        inventory = reader.listing(grant["cloud_id"])
        names = sorted(n for n in inventory if Path(n).suffix.lower() in EXTENSIONS)
        mode = "delta" if grant["cloud_cursor"] == cursor(rows) else "full"
    else:
        names = candidates(reader)
    by_name = {r["basename"]: r for r in rows}
    by_id = {r["inode"]: r for r in rows}
    present = set(names)
    moved = {r["inode"]: r for r in rows if r["basename"] not in present and r["state"] == "ready"}
    remaining = {r["object_id"] for r in rows}
    issues = 0
    for name in names:
        entry = inventory[name] if cloud else None
        row = by_id.get(entry.file_id) if cloud else by_name.get(name)
        etag = entry.etag if entry else None
        try:
            if cloud:
                inode = entry.file_id
                if row and Path(name).suffix.lower() != Path(row["filename"]).suffix.lower():
                    raise ValueError("file type changed")
                if (mode == "delta" and row and row["state"] == "ready" and row["version"] > 0
                        and row["remote_etag"] == etag):
                    digest, data = row["digest"], None
                else:
                    digest, data = reader.download(name, entry)
            else:
                inode, digest, data = read(reader, name)
                if not row:
                    candidate = moved.pop(inode, None)
                    if (candidate and candidate["digest"] == digest and
                            Path(candidate["filename"]).suffix.lower() == Path(name).suffix.lower()):
                        row = candidate
            if not row:
                ident = uuid4().hex
                alias = f"{PREFIX}{source.name}·{ident[:10]}】{name}"
                row = conn.execute("""INSERT INTO integration_directory_files
                    (object_id,source_id,filename,basename,inode,state,remote_etag)
                    VALUES (%s,%s,%s,%s,%s,'changed',%s) RETURNING *""",
                    (ident, source.key, alias, name, inode, etag)).fetchone()
            remaining.discard(row["object_id"])
            unchanged = digest == row["digest"] and row["version"] > 0
            status = "ready" if unchanged else "changed"
            if (name, inode, status, etag) != (row["basename"], row["inode"], row["state"], row["remote_etag"]):
                row = conn.execute("""UPDATE integration_directory_files SET
                    basename=%s,inode=%s,state=%s,remote_etag=%s,updated_at=now()
                    WHERE object_id=%s RETURNING *""",
                    (name, inode, status, etag, row["object_id"])).fetchone()
            if not unchanged:
                def still_current(name=name, entry=entry, inode=inode, digest=digest):
                    if cloud:
                        return reader.listing(grant["cloud_id"]).get(name) == entry
                    return read(reader, name)[:2] == (inode, digest)

                _publish(conn, source, row, data, digest, still_current, grant["revision"])
        except Exception as exc:
            issues += 1
            log.warning("Directory %s: blocked one object (%s)", source.key, type(exc).__name__)
            if row:
                remaining.discard(row["object_id"])
                conn.execute("""UPDATE integration_directory_files SET state='blocked',updated_at=now()
                                WHERE object_id=%s AND state<>'blocked'""", (row["object_id"],))
    if remaining:
        conn.execute("""UPDATE integration_directory_files SET state='missing',updated_at=now()
                        WHERE object_id=ANY(%s) AND state<>'missing'""", (list(remaining),))
    issue = f"{issues} 份文件未能同步，请检查文件权限、格式和索引服务。" if issues else ""
    return issue, mode, cursor(_rows(conn, source)) if cloud and not issues else None


def scan(source):
    with exclusive(source) as conn:
        grant = conn.execute("""SELECT cloud_id,cloud_cursor,revision FROM integration_directories
                             WHERE source_id=%s AND enabled AND scope=%s""",
                             (source.key, source.scope)).fetchone()
        if not grant:
            return
        try:
            with (Client(source) if source.nextcloud else directory(source)) as reader:
                issue, mode, checkpoint = _sync_files(conn, source, reader, grant)
        except (OSError, ValueError):
            issue = ("网盘目录或只读授权无法确认。请检查网络、证书和共享权限，恢复后立即同步。"
                     if source.nextcloud else "原目录不可读，请检查只读挂载和访问权限。")
            mode, checkpoint = None, None
            conn.execute("""UPDATE integration_directory_files SET state='blocked',updated_at=now()
                         WHERE source_id=%s AND state NOT IN ('missing','blocked')""", (source.key,))
        conn.execute("""UPDATE integration_directories SET last_scan=now(),issue=%s,
                     scan_mode=%s,cloud_cursor=%s,
                     last_success=CASE WHEN %s THEN last_success ELSE now() END
                     WHERE source_id=%s AND enabled AND scope=%s AND revision=%s""",
                     (issue, mode, checkpoint, bool(issue), source.key, source.scope, grant["revision"]))


def run_enabled():
    for source in configured().values():
        try:
            from app.integrations.workflows.triggers import managed
            if not managed(source.key):
                scan(source)
        except Exception as exc:
            log.warning("Directory %s: scan not completed (%s)", source.key, type(exc).__name__)


def schedule(scheduler):
    from app.integrations.connections.store import enabled
    if enabled() or configured():
        scheduler.add_job(run_enabled, "interval", seconds=60, id="directory_sync",
                          replace_existing=True, max_instances=1, coalesce=True)
