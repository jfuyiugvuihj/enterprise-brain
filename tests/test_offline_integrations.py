"""Release checks use real files, no containers, host credentials or customer data."""
import hashlib
import json
import os
import stat
import subprocess
import sys
from types import SimpleNamespace
from io import BytesIO
from zipfile import ZipFile, ZipInfo

import pytest

from deploy import offline_integrations as offline


def cli(*args):
    return subprocess.run(
        [sys.executable, "-B", offline.__file__, *map(str, args)],
        capture_output=True, text=True,
    )


@pytest.fixture
def stage(tmp_path):
    root = tmp_path / "clean"
    root.mkdir()
    (root / "compose.yaml").write_text("services:\n  demo:\n    image: demo:v1\n")
    (root / "config").mkdir()
    (root / "config" / "内网.conf").write_bytes(b"local")
    (root / "models").mkdir()
    (root / "models" / "demo.gguf").write_bytes(b"\0" * 10)
    (root / ".env.example").write_bytes(b"EXAMPLE=\n")
    return root


def test_operator_can_install_offline_without_docker(stage, tmp_path):
    archive, dest = tmp_path / "release.zip", tmp_path / "site"
    created = cli("pack", stage, archive, "--version", "r1")
    assert created.returncode == 0, created.stderr
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    assert json.loads(created.stdout) == {"sha256": digest, "version": "r1", "files": 4}
    verified = cli("verify", archive, "--sha256", digest)
    assert verified.returncode == 0, verified.stderr
    assert cli("install", archive, dest).returncode != 0
    assert cli("install", archive, dest, "--sha256", "0" * 64).returncode != 0
    assert cli("install", archive, dest, "--sha256", digest, "--load-images").returncode != 0
    assert not dest.exists()
    installed = cli("install", archive, dest, "--sha256", digest)
    assert installed.returncode == 0, installed.stderr
    assert not json.loads(installed.stdout)["started"]
    for item in stage.rglob("*"):
        if item.is_file():
            assert (dest / item.relative_to(stage)).read_bytes() == item.read_bytes()
    (dest / "compose.yaml").write_bytes(b"changed")
    assert cli("install", archive, dest, "--sha256", digest).returncode != 0
    assert (dest / "compose.yaml").read_bytes() == b"changed"


def test_zero_image_install_streams_archive_to_docker(stage,tmp_path,monkeypatch):
    payload=b"synthetic image archive bytes"
    (stage/"images.tar").write_bytes(payload)
    archive,dest=tmp_path/"release.zip",tmp_path/"site"
    offline.pack(stage,archive,"r1")
    digest=hashlib.sha256(archive.read_bytes()).hexdigest()
    received={}
    class Stream:
        def __init__(self): self.buffer=BytesIO()
        def write(self,value): return self.buffer.write(value)
        def close(self): pass
    class Process:
        def __init__(self):
            self.stdin=Stream()
        def wait(self):
            received["payload"]=self.stdin.buffer.getvalue()
            return 0
        def kill(self):
            raise AssertionError("valid stream should not be terminated")
    def popen(args,**kwargs):
        assert args==["docker","image","load"]
        process=Process();received["stdin"]=kwargs["stdin"]
        return process
    monkeypatch.setattr(offline.subprocess,"Popen",popen)
    result=offline.install(SimpleNamespace(archive=archive,sha256=digest,destination=dest,
        load_images=True,start=False,project=None,env_file=None))
    assert result["images_loaded"] is True
    assert received["payload"]==payload
    assert not (dest/"images.tar").exists()
    assert (dest/"compose.yaml").is_file()


@pytest.mark.parametrize("private", [".env.server", "config/site.key", "config/pass.env",
                                     "config/db.dump", "config/.git", "data/users.json"])
def test_refuse_private_or_unexpected_files(stage, tmp_path, private):
    file = stage / private
    file.parent.mkdir(exist_ok=True)
    file.write_bytes(b"private")
    with pytest.raises(ValueError):
        offline.pack(stage, tmp_path / "release.zip", "r1")
    assert not (tmp_path / "release.zip").exists()


def test_hard_link_does_not_collect_external_file(stage, tmp_path):
    external = tmp_path / "host.txt"
    external.write_bytes(b"private")
    os.link(external, stage / "config" / "endpoint.conf")
    with pytest.raises(ValueError, match="regular file"):
        offline.pack(stage, tmp_path / "release.zip", "r1")


@pytest.mark.parametrize("extra", [
    "config/../../escaped", r"config\..\escaped", "/config/host", "config/C:conf",
    "config/aux.txt", "config/内网.CONF", "config/file. ", "config//file",
    "symlink", "duplicate", "unlisted", "modified",
])
def test_invalid_payload_never_published(stage, tmp_path, extra):
    source = tmp_path / "source.zip"
    offline.pack(stage, source, "r1")
    dest, archive = tmp_path / "site", tmp_path / "bad.zip"
    with ZipFile(source) as old, ZipFile(archive, "w") as bad:
        for name in old.namelist():
            body = old.read(name)
            if name == "compose.yaml" and extra == "modified":
                body = b"wrong"
            if name == "manifest.json" and extra not in {"modified", "duplicate", "unlisted"}:
                report = json.loads(body)
                link = extra == "symlink"
                report["files"]["config/link" if link else extra] = hashlib.sha256(
                    b"../../escaped" if link else b"wrong"
                ).hexdigest()
                body = json.dumps(report).encode()
            bad.writestr(name, body)
        if extra == "symlink":
            link = ZipInfo("config/link")
            link.external_attr = stat.S_IFLNK << 16
            bad.writestr(link, b"../../escaped")
        elif extra == "duplicate":
            with pytest.warns(UserWarning, match="Duplicate"):
                bad.writestr("compose.yaml", b"wrong")
        elif extra != "modified":
            bad.writestr("config/new" if extra == "unlisted" else extra, b"wrong")
    with pytest.raises(ValueError):
        offline.verify(archive, hashlib.sha256(archive.read_bytes()).hexdigest(), dest)
    assert not dest.exists()
    assert not (tmp_path / "escaped").exists()
