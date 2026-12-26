"""The readonly mount is the authorization boundary even if a local copy exists."""
import json
import os
import pytest

from app.integrations.sources.files import PREFIX, configured, read, readable_names
from app.rag.filters import DocumentRetrievalScope


def test_disable_sources_denies_saved_copies(monkeypatch):
    monkeypatch.delenv("BRAIN_DIRECTORY_SOURCES", raising=False)
    name = PREFIX + "北区·b503】出差指南.txt"
    assert not readable_names([name])
    scope = DocumentRetrievalScope({}, "allowed", frozenset({1}), None)
    hit = {"source": name, "classification": 1, "department": "财务部"}
    assert not scope.allows(hit)
    assert scope.allows({**hit, "source": "手工上传.txt"})


@pytest.mark.parametrize("key,dept,level", [
    ("../manuals", "财务部", 1), ("shared", "", 1), ("shared", "财务部", True),
    ("shared", "财务部", 0), ("shared", "财务部", 6),
])
def test_ambiguous_directory_grants_are_rejected(monkeypatch, key, dept, level):
    spec = {key: dict(name="制度", department=dept, classification=level)}
    monkeypatch.setenv("BRAIN_DIRECTORY_SOURCES", json.dumps(spec))
    with pytest.raises(ValueError):
        configured()


@pytest.mark.skipif(not hasattr(os, "O_DIRECTORY"), reason="Linux directory descriptors")
def test_read_uses_live_file_and_rejects_links(tmp_path):
    original = tmp_path / "制度.txt"
    original.write_text("差旅限额为 150 元", encoding="utf8")
    alias = tmp_path / "链接.txt"
    alias.symlink_to(original)
    fd = os.open(tmp_path, os.O_DIRECTORY)
    try:
        inode, digest, data = read(fd, original.name)
        assert data == original.read_bytes()
        with pytest.raises(PermissionError):
            read(fd, alias.name)
        renamed = original.rename(tmp_path / "新名称.txt")
        assert read(fd, renamed.name)[:2] == (inode, digest)
        renamed.write_text("限额变化", encoding="utf8")
        assert read(fd, renamed.name)[1] != digest
        renamed.chmod(0)
        with pytest.raises(PermissionError):
            read(fd, renamed.name)
    finally:
        os.close(fd)
