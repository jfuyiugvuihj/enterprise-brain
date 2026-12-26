"""Pack a clean release directory or install it offline. Requires Python 3.11+."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import stat
import subprocess
import sys
from pathlib import Path, PureWindowsPath
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZIP_STORED, ZipFile

# The contract uses the JSON subset of YAML so installation needs no pip packages.
SPEC = json.loads(Path(__file__).with_name("offline-integrations.yaml").read_text("utf-8"))
MANIFEST = SPEC["manifest"]


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def check_name(name, directory=False):
    parts = name.split("/")
    if directory or len(parts) > 1:
        check(parts[0] in SPEC["directories"], "unexpected release directory")
    else:
        check(name in SPEC["required"] + SPEC["optional"], "unexpected release file")
    for part in parts:
        check(part and part == part.rstrip(". ") and not PureWindowsPath(part).is_reserved()
              and not re.search(r'[<>:"\\|?*~\x00-\x1f]', part), "unsafe path")
        if part == ".env.example":
            continue
        check(not part.startswith(".") and not re.search(
            r"(?i)(^|[._-])(credentials?|secrets?|passwords?|id_rsa|id_ed25519)([._-]|$)"
            r"|\.(env|key|pem|pfx|p12|dump|sql|db|sqlite3?|log)$", part),
            "private files are not release material")


def stage_files(root):
    files = {}

    def visit(path):
        info = path.lstat()
        check(not (getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
              and not stat.S_ISLNK(info.st_mode), "links are forbidden")
        directory = stat.S_ISDIR(info.st_mode)
        if path == root:
            check(directory, "expected release directory")
        else:
            name = path.relative_to(root).as_posix()
            check_name(name, directory)
            if not directory:
                check(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "expected regular file")
                files[name] = path
                return
        for child in sorted(path.iterdir()):
            visit(child)

    visit(root)
    check_layout(files)
    return files


def check_layout(names):
    check(len(names) <= SPEC["max_files"], "too many files")
    check(set(SPEC["required"]) <= set(names), "missing compose.yaml")
    paths = {}
    for name in names:
        parts = name.split("/")
        for i in range(1, len(parts) + 1):
            path = "/".join(parts[:i])
            entry = (path, i == len(parts))
            check(paths.setdefault(path.casefold(), entry) == entry, "conflicting paths")


def copy_hash(source, target=None):
    digest = hashlib.sha256()
    while chunk := source.read(4 * 1024 * 1024):
        digest.update(chunk)
        if target is not None:
            target.write(chunk)
    return digest.hexdigest()


def check_version(version):
    check(isinstance(version, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,127}", version),
          "invalid release version")


def pack(stage, archive, version):
    check_version(version)
    check(not archive.resolve().is_relative_to(stage.resolve()), "output must be outside release")
    files = stage_files(stage)
    hashes = {}
    with archive.open("xb") as stream:
        try:
            with ZipFile(stream, "w") as bundle:
                for name, path in files.items():
                    with path.open("rb") as src, bundle.open(name, "w", force_zip64=True) as out:
                        hashes[name] = copy_hash(src, out)
                data = json.dumps({"format": SPEC["format"], "version": version,
                                   "files": hashes}, sort_keys=True).encode()
                check(len(data) <= SPEC["max_manifest_bytes"], "manifest too large")
                bundle.writestr(MANIFEST, data)
        except BaseException:
            stream.close()
            archive.unlink()
            raise
    with archive.open("rb") as stream:
        return {"sha256": copy_hash(stream), "version": version, "files": len(hashes)}


def read_manifest(bundle):
    entries = bundle.infolist()
    names = {item.filename for item in entries}
    check(len(names) == len(entries) and MANIFEST in names, "missing manifest or duplicate file")
    names.remove(MANIFEST)
    for item in entries:
        check(item.orig_filename == item.filename and item.compress_type == ZIP_STORED
              and stat.S_IFMT(item.external_attr >> 16) in (0, stat.S_IFREG)
              and not item.external_attr & 0x10, "invalid archive entry")
        if item.filename != MANIFEST:
            check_name(item.filename)
    check_layout(names)
    check(bundle.getinfo(MANIFEST).file_size <= SPEC["max_manifest_bytes"], "manifest too large")
    manifest = json.loads(bundle.read(MANIFEST))
    check(isinstance(manifest, dict) and manifest.get("format") == SPEC["format"],
          "unsupported manifest format")
    check_version(manifest.get("version"))
    check(isinstance(manifest.get("files"), dict) and names == manifest["files"].keys(),
          "manifest file list mismatch")
    return manifest


def unpack(bundle, files, folder=None, *, omit=()):
    for name, expected in files.items():
        if name in omit:
            with bundle.open(name) as src:
                check(copy_hash(src) == expected, "payload checksum mismatch")
            continue
        with bundle.open(name) as src:
            if folder is None:
                actual = copy_hash(src)
            else:
                path = folder / name
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("xb") as out:
                    actual = copy_hash(src, out)
        check(actual == expected, "payload checksum mismatch")

def verify(archive, sha256, destination=None, *, need_images=False):
    check(re.fullmatch(r"[0-9a-fA-F]{64}", sha256), "expected external SHA-256")
    with archive.open("rb") as stream:
        check(copy_hash(stream) == sha256.lower(), "archive SHA-256 mismatch")
        stream.seek(0)
        with ZipFile(stream) as bundle:
            manifest = read_manifest(bundle)
            files = manifest["files"]
            check(not need_images or "images.tar" in files, "missing images.tar")
            if destination is None:
                unpack(bundle, files)
            else:
                check(not destination.exists() and not destination.is_symlink(),
                      "installation directory already exists")
                with TemporaryDirectory(dir=destination.parent) as tmp:
                    staged = Path(tmp) / "release"
                    unpack(bundle, files, staged, omit=("images.tar",) if need_images else ())
                    # The unprivileged nginx worker sees only this read-only bind mount.
                    # A restrictive deployment umask must still protect everything else.
                    web = staged / "config" / "dist"
                    if sys.platform != "win32" and web.is_dir():
                        web.chmod(0o755)
                        for asset in web.rglob("*"):
                            asset.chmod(0o755 if asset.is_dir() else 0o644)
                    staged.rename(destination)
    return {"version": manifest["version"], "files": len(files), "sha256": sha256.lower()}


def stream_images(archive, expected_archive):
    with archive.open("rb") as stream:
        check(copy_hash(stream) == expected_archive.lower(), "archive changed before image load")
        stream.seek(0)
        with ZipFile(stream) as bundle:
            manifest = read_manifest(bundle)
            expected = manifest["files"].get("images.tar")
            check(expected is not None, "missing images.tar")
            with bundle.open("images.tar") as payload:
                check(copy_hash(payload) == expected, "image payload checksum mismatch")
            with bundle.open("images.tar") as payload:
                process = subprocess.Popen(["docker", "image", "load"], stdin=subprocess.PIPE,
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                digest = hashlib.sha256()
                try:
                    while chunk := payload.read(4 * 1024 * 1024):
                        digest.update(chunk)
                        process.stdin.write(chunk)
                    process.stdin.close()
                    code = process.wait()
                except Exception:
                    process.kill()
                    process.wait()
                    raise
                check(digest.hexdigest() == expected, "image payload changed while loading")
                check(code == 0, "Docker image load failed")


def docker(*args):
    # Compose output may contain interpolated secrets. Never echo it into delivery logs.
    return subprocess.run(["docker", *args], capture_output=True, check=True).stdout


def install(args):
    dest = args.destination.absolute()
    if args.start:
        check(re.fullmatch(r"[a-z0-9][a-z0-9_-]*", args.project or ""),
              "--start requires --project NAME")
        check(args.env_file and args.env_file.is_absolute() and args.env_file.is_file(),
              "--start requires --env-file ABSOLUTE_PATH")
    else:
        check(not args.env_file and not args.project, "use --start with --env-file and --project")
    result = verify(args.archive, args.sha256, dest, need_images=args.load_images)
    if args.start:
        compose = ("compose", "-p", args.project, "--env-file", str(args.env_file),
                   "-f", str(dest / "compose.yaml"))
        docker(*compose, "config", "--quiet")
        for resource in ("container", "network", "volume"):
            extra = ["--all"] if resource == "container" else []
            check(not docker(resource, "ls", *extra, "-q", "--filter",
                             f"label=com.docker.compose.project={args.project}").strip(),
                  "project already has resources")
    if args.start and "EB_CONNECTIONS_ENABLED" in (dest / "compose.yaml").read_text("utf8"):
        settings = dict(line.strip().split("=", 1) for line in args.env_file.read_text("utf8").splitlines()
                        if "=" in line and not line.lstrip().startswith("#"))
        if settings.get("EB_HTTP_SELF_SERVICE_ENABLED") == "1":
            from ipaddress import ip_network
            check(settings.get("EB_WORKFLOWS_ENABLED")=="1" and "EB_HTTP_SELF_SERVICE_ENABLED" in (dest/"compose.yaml").read_text("utf8"),
                  "HTTP self-service requires an updated package with workflows")
            networks=settings.get("EB_HTTP_NETWORKS","").split(",")
            private_ranges=[ip_network(n) for n in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")]
            check(all(n and any(ip_network(n.strip()).subnet_of(r) for r in private_ranges) for n in networks),
                  "configure private IPv4 ranges for HTTP self-service")
            check(all(p.isdigit() and 1<=int(p)<=65535 for p in settings.get("EB_HTTP_PORTS","443").split(",")),
                  "check allowed HTTPS ports")
        if settings.get("EB_WORKFLOWS_ENABLED") == "1":
            check(settings.get("EB_CONNECTIONS_ENABLED") == "1" and
                  "workflows" in settings.get("COMPOSE_PROFILES", "").split(","),
                  "enable connections and the workflows profile")
        if settings.get("EB_CONNECTIONS_ENABLED") == "1":
            private = Path(settings.get("EB_INTEGRATION_HOME", ""))
            check(private.is_absolute() and (private / "master").stat().st_size == 32 and
                  isinstance(json.loads((private / "policy.json").read_text("utf8")), dict),
                  "missing local vault or connection policy")
    if args.load_images:
        stream_images(args.archive, args.sha256)
    if args.start:
        if settings.get("EB_CONNECTIONS_ENABLED") == "1":
            # Validate the bind mount as the actual unprivileged service account.
            try:
                docker(*compose, "run", "--rm", "--no-deps", "--pull", "never",
                       "--entrypoint", "python", "api", "-c",
                       "import os,json,pathlib;from app.integrations.connections.credentials import vault;"
                       "vault();json.load(open(os.environ['EB_CONNECTION_POLICY'],encoding='utf-8-sig'));"
                       "[list(os.scandir(pathlib.Path('/mnt/brain-sources') / k)) "
                       "for k in os.getenv('EB_DIRECTORY_ROOTS','').split(',') if k]")
            except subprocess.CalledProcessError:
                check(False, "service account cannot access the vault, policy or approved directory mounts")
        docker(*compose, "up", "-d", "--pull", "never", "--no-build", "--wait")
    return dict(result, destination=str(dest), images_loaded=args.load_images, started=args.start)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    create = commands.add_parser("pack", help="create a new offline ZIP")
    create.add_argument("stage", type=Path)
    create.add_argument("archive", type=Path)
    create.add_argument("--version", required=True)
    for command in ("verify", "install"):
        sub = commands.add_parser(command)
        sub.add_argument("archive", type=Path)
        sub.add_argument("--sha256", required=True, help="trusted digest from release owner")
    sub.add_argument("destination", type=Path)
    sub.add_argument("--load-images", action="store_true", help="load images.tar into local Docker")
    sub.add_argument("--start", action="store_true", help="start a new offline Compose project")
    sub.add_argument("--env-file", type=Path)
    sub.add_argument("--project")
    args = parser.parse_args()
    try:
        if args.action == "pack":
            result = pack(args.stage, args.archive, args.version)
        elif args.action == "verify":
            result = verify(args.archive, args.sha256)
        else:
            result = install(args)
    except subprocess.CalledProcessError as error:
        print(f"Docker {error.cmd[1]} failed ({error.returncode}). Check local resources "
              "before resuming. Installed files retained.", file=sys.stderr)
        return 1
    except (OSError, ValueError, BadZipFile, RuntimeError, EOFError) as error:
        print(f"Offline {args.action} failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
