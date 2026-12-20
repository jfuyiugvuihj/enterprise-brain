import zipfile

import pytest


def test_workspace_does_not_duplicate_database_or_previous_backups(tmp_path):
    from app.common.backup import create_backup, restore_backup

    data = tmp_path / "data"
    out = data / "backups"
    out.mkdir(parents=True)
    (data / "records.csv").write_bytes(b"amount\n0")
    (out / "brain.dump").write_bytes(b"database")
    (out / "brain.globals.sql").write_bytes(b"roles")
    create_backup(tmp_path, out / "first.zip")
    create_backup(tmp_path, out / "next.zip")
    restored = tmp_path / "restored"
    restore_backup(out / "next.zip", restored)
    assert (restored / "data" / "records.csv").read_bytes() == b"amount\n0"
    assert not (restored / "data" / "backups").exists()


def test_backup_round_trip_includes_manifest_and_files(tmp_path):
    from app.common.backup import create_backup, restore_backup

    source = tmp_path / "source"
    (source / "documents").mkdir(parents=True)
    (source / "documents" / "policy.txt").write_text("住宿费标准500元", encoding="utf-8")
    (source / 'static').mkdir()
    (source / 'static' / 'chart.png').write_bytes(b'synthetic chart bytes')
    (source / "chroma_db").mkdir()
    (source / "chroma_db" / "index.bin").write_bytes(b"index")
    archive = source / "data" / "backups" / "workspace.zip"
    restored = tmp_path / "restored"

    create_backup(source, archive)
    manifest = create_backup(source, archive)
    restore_backup(archive, restored)

    assert manifest["files"] == 2
    assert (restored / "documents" / "policy.txt").read_text(encoding="utf-8") == "住宿费标准500元"
    assert (restored / 'static' / 'chart.png').read_bytes() == b'synthetic chart bytes'
    assert (restored / 'documents' / 'policy.txt').stat().st_mtime_ns == (source / 'documents' / 'policy.txt').stat().st_mtime_ns
    assert not (restored / "chroma_db").exists()


def test_restore_rejects_path_traversal(tmp_path):
    from app.common.backup import restore_backup

    archive = tmp_path / "unsafe.zip"
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr("../outside.txt", "blocked")

    with pytest.raises(ValueError, match="path traversal"):
        restore_backup(archive, tmp_path / "restored")
