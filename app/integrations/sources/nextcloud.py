"""Nextcloud WebDAV client for a dedicated, department-wide read-only share."""
from dataclasses import dataclass
import hashlib
from ipaddress import IPv4Address, IPv4Network
import json
from pathlib import Path
import re
from urllib.parse import quote, unquote, urlsplit
from xml.etree.ElementTree import ParseError

from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException
import requests

from app.documents.file_security import inspect_upload_header

DAV = "{DAV:}"
OC = "{http://owncloud.org/ns}"
OCS = "{http://open-collaboration-services.org/ns}"
NC = "{http://nextcloud.org/ns}"
PROPS = b"""<d:propfind xmlns:d="DAV:" xmlns:oc="http://owncloud.org/ns"
 xmlns:ocs="http://open-collaboration-services.org/ns" xmlns:nc="http://nextcloud.org/ns">
<d:prop><d:resourcetype/><d:getetag/><oc:fileid/><ocs:share-permissions/><nc:hide-download/></d:prop>
</d:propfind>"""
NETWORKS = tuple(map(IPv4Network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))


def segment(value):
    return (isinstance(value, str) and value == value.strip() and 0 < len(value.encode()) <= 160
            and not value.startswith((".", "~$")) and not re.search(r"[/\\\x00-\x1f]", value))


@dataclass(frozen=True)
class Share:
    origin: str
    user: str
    folder: str

    @classmethod
    def parse(cls, options):
        if not isinstance(options, dict) or set(options) != {"origin", "user", "folder"}:
            raise ValueError("bad Nextcloud configuration")
        share = cls(**options)
        if (not isinstance(share.origin, str) or not re.fullmatch(r"https://[0-9.]+(?::[0-9]{1,5})?", share.origin)
                or not segment(share.folder) or not segment(share.user)
                or not re.fullmatch(r"[A-Za-z0-9_@.-]+", share.user)):
            raise ValueError("invalid share")
        uri = urlsplit(share.origin)
        if uri.port == 0 or not any(IPv4Address(uri.hostname) in net for net in NETWORKS):
            raise ValueError("private HTTPS server required")
        return share

    @property
    def path(self):
        return f"/remote.php/dav/files/{self.user}/{self.folder}/"


@dataclass(frozen=True)
class Entry:
    file_id: str
    etag: str


class Unavailable(OSError):
    """No usable grant, or the response is not a complete snapshot."""


def parse_listing(data, path):
    try:
        root = ElementTree.fromstring(data, forbid_dtd=True)
    except (ParseError, DefusedXmlException, LookupError, ValueError) as exc:
        raise Unavailable() from exc
    if root.tag != DAV + "multistatus":
        raise Unavailable()
    result = {}
    seen = set()
    for response in root.findall(DAV + "response"):
        href = unquote(response.findtext(DAV + "href") or "", errors="strict")
        if not href.startswith(path) and href != path.rstrip("/"):
            raise Unavailable()
        name = href[len(path):].removesuffix("/")
        prop = {}
        for block in response.findall(DAV + "propstat"):
            if (block.findtext(DAV + "status") or "").split()[1:2] != ["200"]:
                raise Unavailable()
            for el in block.findall(DAV + "prop/*"):
                if el.tag in prop:
                    raise Unavailable()
                prop[el.tag] = el
        if DAV + "resourcetype" not in prop:
            raise Unavailable()
        folder = prop[DAV + "resourcetype"].find(DAV + "collection") is not None
        if "/" in name:
            raise Unavailable()
        if name and folder:
            continue
        if not name and not folder:
            raise Unavailable()
        if name and name.startswith((".", "~$")):
            continue
        if name and not segment(name):
            raise Unavailable()
        try:
            file_id, perms, hidden, etag = (prop[t].text or "" for t in
                                    (OC + "fileid", OCS + "share-permissions", NC + "hide-download", DAV + "getetag"))
        except KeyError as exc:
            raise Unavailable() from exc
        # Only a read-only share with an explicit download grant is eligible.
        # oc:permissions describes DAV operations, not the numeric share mask.
        if (perms != "1" or hidden != "false"
                or not re.fullmatch("[0-9]{1,24}", file_id) or not re.fullmatch(r'"[!-~]{1,160}"', etag)
                or name in result or file_id in seen):
            raise Unavailable()
        seen.add(file_id)
        result[name] = Entry(file_id, etag)
    if "" not in result:
        raise Unavailable()
    return result


class Client:
    def __init__(self, source, auth=None):
        self.share = source.nextcloud
        secret = Path("/run/secrets/brain-nextcloud-" + source.key)
        self.source=source
        if auth:
            password,ca=auth
        elif getattr(source,"revision",0):
            from app.integrations.connections.store import get_secret
            from app.integrations.connections.targets import trust
            password=get_secret(source.key,source.revision)
            ca=trust("nextcloud",self.share.origin)
        else:
            password = secret.read_text("utf8").rstrip("\r\n")
            ca=secret.with_suffix(".crt")
            ca=str(ca) if ca.is_file() else True
        if not password or not password.isascii() or not password.isprintable():
            raise Unavailable()
        self.session = requests.Session()
        self.session.trust_env = False
        self.session.headers["Accept-Encoding"] = "identity"
        self.session.auth = (self.share.user, password)
        self.session.verify = ca

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.session.close()

    def _request(self, name, entry=None):
        from .files import MAX_BYTES
        if getattr(self.source,"revision",0):
            from .files import configured
            if configured().get(self.source.key)!=self.source:
                raise Unavailable()
        if name and not segment(name):
            raise Unavailable()
        url = self.share.origin + quote(self.share.path + name, safe="/@")
        if entry:
            headers = {"If-Match": entry.etag}
        else:
            headers = {"Depth": "1", "Content-Type": "application/xml; charset=utf-8"}
        try:
            with self.session.request("GET" if entry else "PROPFIND", url, headers=headers,
                                      data=None if entry else PROPS, allow_redirects=False,
                                      stream=True, timeout=(3, 8)) as response:
                if response.status_code != (200 if entry else 207):
                    raise Unavailable()
                if entry and response.headers.get("ETag") != entry.etag:
                    raise Unavailable()
                data = bytearray()
                for part in response.iter_content(65536):
                    if len(data) + len(part) > MAX_BYTES:
                        raise Unavailable()
                    data.extend(part)
                if not data:
                    raise Unavailable()
                return bytes(data)
        except requests.RequestException:
            raise Unavailable() from None

    def listing(self, expected_id=None):
        items = parse_listing(self._request(""), self.share.path)
        if getattr(self.source,"remote_id","") and str(items[""].file_id)!=self.source.remote_id:
            raise Unavailable()
        if expected_id and items[""].file_id != expected_id:
            raise Unavailable()
        return items

    def download(self, name, entry):
        data = self._request(name, entry)
        inspect_upload_header(name, data[:8192])
        return hashlib.sha256(data).hexdigest(), data


def cursor(rows):
    """A damaged or out-of-date local inventory forces a full byte comparison."""
    values = sorted((r["inode"], r["basename"], r["remote_etag"], r["digest"], r["version"])
                    for r in rows if r["state"] == "ready")
    return hashlib.sha256(json.dumps(values, ensure_ascii=False).encode()).hexdigest()
