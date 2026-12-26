"""Read only immediate children of an operator-supplied, read-only Linux mount."""
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import stat

from app.documents.file_security import inspect_upload_header
from .nextcloud import Client, Share

ROOT = Path("/mnt/brain-sources")
PREFIX = "【同步·"
MAX_BYTES = 2 * 1024 * 1024
EXTENSIONS = {".txt", ".md", ".docx", ".pdf"}


@dataclass(frozen=True)
class Source:
    key: str
    name: str
    department: str
    classification: int
    nextcloud: Share | None = None
    mount: str = ""
    revision: int = 0
    app_id: str = ""
    remote_id: str = ""

    @property
    def scope(self):
        values = [self.name, self.department, self.classification]
        if self.mount or self.app_id:
            values.extend([self.mount,self.app_id])
        if self.nextcloud:
            values.extend(["nextcloud", self.nextcloud.origin, self.nextcloud.user, self.nextcloud.folder])
        return json.dumps(values, ensure_ascii=False)


def managed(key, c, revision, remote_id=""):
    cloud=c["kind"]=="nextcloud"
    share=Share.parse(dict(origin=c["target"],user=c["user"],folder=c["folder"])) if cloud else None
    return Source(key,c["name"],c["department"],c["classification"],share,
                  "" if cloud else c["target"],revision,c["app_id"],remote_id)


def legacy():
    raw = json.loads(os.getenv("BRAIN_DIRECTORY_SOURCES") or "{}")
    if not isinstance(raw, dict):
        raise ValueError("invalid source list")
    sources = {}
    for key, spec in raw.items():
        if (not re.fullmatch(r"[a-z][a-z0-9_-]{0,39}", key) or not isinstance(spec, dict)
                or (set(spec) - {"nextcloud"}) != {"name", "department", "classification"}):
            raise ValueError("invalid source")
        if "nextcloud" in spec:
            spec["nextcloud"] = Share.parse(spec["nextcloud"])
        source = Source(key, **spec)
        if (type(source.classification) is not int or not 1 <= source.classification <= 5
                or any(not isinstance(x, str) or not x.strip() or x != x.strip() or len(x) > 64
                       for x in (source.name, source.department))
                or re.search(r"[/\\【】\x00-\x1f]", source.name)):
            raise ValueError("invalid scope")
        sources[key] = source
    return sources


def configured():
    from app.integrations.connections.legacy import filtered
    sources=filtered(legacy(),"directory")
    from app.integrations.connections.store import live, check
    from fastapi import HTTPException
    for row in live(["directory","nextcloud"]):
        try:
            check(row["config"])
        except HTTPException:
            continue
        key=row["binding_id"]
        if key in sources:
            raise ValueError("duplicate source")
        sources[key]=managed(key,row["config"],row["revision"],row["resource"]["id"])
    return sources


@contextmanager
def directory(source):
    if source.nextcloud:
        raise PermissionError("WebDAV source")
    if source.revision and configured().get(source.key)!=source:
        raise PermissionError("scope changed")
    fd = os.open(ROOT / (source.mount or source.key), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        mode = os.fstat(fd).st_mode
        if not os.fstatvfs(fd).f_flag & os.ST_RDONLY or not mode & 0o444 or not mode & 0o111:
            raise PermissionError("read-only mount required")
        yield fd
    finally:
        os.close(fd)


def candidates(fd):
    return sorted(n for n in os.listdir(fd) if not n.startswith((".", "~$"))
                  and Path(n).suffix.lower() in EXTENSIONS)


def read(fd, name):
    if (not name or "/" in name or "\\" in name or name.startswith((".", "~$"))
            or name != name.strip() or len(name.encode()) > 160
            or Path(name).suffix.lower() not in EXTENSIONS):
        raise ValueError("invalid name")
    mode = os.stat(name, dir_fd=fd, follow_symlinks=False).st_mode
    if not stat.S_ISREG(mode):
        raise PermissionError("regular file required")
    handle = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    with os.fdopen(handle, "rb") as stream:
        before = os.fstat(handle)
        if (not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or not before.st_mode & 0o444
                or not 0 < before.st_size <= MAX_BYTES or before.st_dev != os.fstat(fd).st_dev):
            raise PermissionError("unavailable object")
        data = stream.read(MAX_BYTES + 1)
        after = os.stat(name, dir_fd=fd, follow_symlinks=False)
        if (not os.path.samestat(before, after) or len(data) != before.st_size
                or before.st_ctime_ns != after.st_ctime_ns or before.st_mtime_ns != after.st_mtime_ns):
            raise OSError("file changed during read")
        inspect_upload_header(name, data[:8192])
        return str(before.st_ino), hashlib.sha256(data).hexdigest(), data


def readable_names(names):
    """Check a live original before serving a catalog entry or recalled passage."""
    managed = [n for n in names if n.startswith(PREFIX)]
    if not managed:
        return set()
    from app.integrations.access import db
    allowed = set()
    try:
        sources = configured()
        if not sources:
            return set()
        with db() as conn:
            rows = conn.execute("""
                SELECT f.*, d.scope, d.cloud_id FROM integration_directory_files f JOIN integration_directories d
                USING(source_id) WHERE d.enabled AND f.state='ready' AND f.filename=ANY(%s)
            """, (managed,)).fetchall()
        inventories = {}
        for row in rows:
            source = sources.get(row["source_id"])
            if not source or source.scope != row["scope"]:
                continue
            try:
                if source.nextcloud:
                    if not row["cloud_id"]:
                        continue
                    if source.key not in inventories:
                        inventories[source.key] = {}
                        with Client(source) as client:
                            inventories[source.key] = client.listing(row["cloud_id"])
                    entry = inventories[source.key].get(row["basename"])
                    if entry and entry.file_id == row["inode"] and entry.etag == row["remote_etag"]:
                        allowed.add(row["filename"])
                    continue
                with directory(source) as fd:
                    inode, digest, _ = read(fd, row["basename"])
                if inode == row["inode"] and digest == row["digest"]:
                    allowed.add(row["filename"])
            except (OSError, ValueError):
                continue
    except Exception:
        # A missing mount, registry or policy cannot authorize the local copy.
        return set()
    return allowed
