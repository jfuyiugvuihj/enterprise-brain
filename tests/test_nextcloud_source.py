import json

import pytest

from app.integrations.sources.files import configured
from app.integrations.sources.nextcloud import Unavailable, parse_listing, cursor


def cloud(monkeypatch, **settings):
    remote = dict(origin="https://10.0.1.20", user="reader", folder="财务共享")
    remote.update(settings)
    source = dict(name="共享制度", classification=1, department="财务部", nextcloud=remote)
    monkeypatch.setenv("BRAIN_DIRECTORY_SOURCES", json.dumps({"policies": source}))
    return configured()["policies"]


def test_cloud_grant_pins_server_account_and_folder(monkeypatch):
    current = cloud(monkeypatch)
    assert current.scope != cloud(monkeypatch, folder="新制度").scope
    assert current.scope != cloud(monkeypatch, user="other").scope
    assert current.scope != cloud(monkeypatch, origin="https://10.0.1.21").scope


@pytest.mark.parametrize("invalid", [
    {"origin": "http://10.0.1.20"}, {"origin": "https://example.com"},
    {"origin": "https://10.0.1.20@192.168.2.10"}, {"origin": "https://127.0.0.1"},
    {"origin": "https://169.254.169.254"}, {"folder": "../私人"}, {"folder": "个人/../制度"},
    {"folder": ""}, {"user": "reader/other"}, {"password": "must-be-mounted"},
])
def test_reject_unsafe_or_ambiguous_source(monkeypatch, invalid):
    with pytest.raises(ValueError):
        cloud(monkeypatch, **invalid)


def test_only_confirmed_read_only_grants_are_accepted():
    # Nextcloud 33 reports SGDN at the share, SG at the file. Neither string
    # encodes the complete download policy. Require both share properties.
    root = "/remote.php/dav/files/reader/shared/"
    body = b"""<d:multistatus xmlns:d="DAV:" xmlns:oc="http://owncloud.org/ns"
        xmlns:ocs="http://open-collaboration-services.org/ns" xmlns:nc="http://nextcloud.org/ns">
        <d:response><d:href>/remote.php/dav/files/reader/shared/</d:href>
        <d:propstat><d:prop><d:resourcetype><d:collection/></d:resourcetype>
        <d:getetag>"v1"</d:getetag><oc:fileid>81</oc:fileid>
        <ocs:share-permissions>1</ocs:share-permissions><nc:hide-download>false</nc:hide-download>
        </d:prop><d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response></d:multistatus>"""
    assert parse_listing(body, root)[""].file_id == "81"
    for invalid in (body.replace(b">1<", b">15<"), body.replace(b"false", b"true"),
                    body.replace(b"false", b""), body.replace(b"200 OK", b"403 Forbidden"),
                    body.replace(b"/shared/", b"/other/"), body[:80]):
        with pytest.raises(Unavailable):
            parse_listing(invalid, root)


def test_inventory_change_or_damage_requires_reconciliation():
    data = dict(state="ready", inode="82", basename="指南.txt", remote_etag='"tag"',
                digest="original", version=1)
    for change in (dict(state="blocked"), dict(remote_etag=None), dict(version=2),
                   dict(basename="改名.txt"), dict(inode="156"), dict(digest="corrupt")):
        assert cursor([data]) != cursor([{**data, **change}])
