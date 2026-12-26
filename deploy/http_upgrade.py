"""Build or install the offline HTTP extension using an existing local RC4 image."""

import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

BASE = "eb-integrations:1.1.0-rc4"
TAG = "eb-integrations:guided-rc6-preview"
CODE = """app/main.py
app/api/v1/http_operations.py
app/api/v1/open_platform.py
app/integrations/flows.py
app/integrations/ticket_runs.py
app/integrations/published_agents.py
app/integrations/connectors/business_picker.py
app/integrations/workflows/setup.py
app/integrations/workflows/purchase_lines.py
app/integrations/connectors/http_import.py
app/integrations/connectors/http_mapping.py
app/integrations/connectors/http_transport.py
app/integrations/workflows/http_pipeline.py
app/integrations/workflows/canvas_http.py
app/integrations/workflows/schema.py
app/integrations/workflows/validate.py
app/integrations/workflows/jobs.py
app/integrations/workflows/runner.py
app/integrations/workflows/registry.py
app/integrations/workflows/preview.py
app/api/v1/workflow_runs.py
app/api/v1/workflows.py
deploy/workflow_worker.py
migrations/0059_http_operations.sql
migrations/0060_http_step_receipts.sql
migrations/0061_http_handoff.sql
migrations/0062_setup_requests.sql
migrations/0063_purchase_claims.sql
migrations/manifest.json""".splitlines()


def identity():
    return subprocess.check_output(
        ["docker", "image", "inspect", BASE, "--format", "{{.Id}}"], text=True
    ).strip()


def pack(archive, dist):
    repo = Path(__file__).resolve().parents[1]
    if not (dist / "index.html").is_file():
        raise ValueError("先构建前端。")
    with ZipFile(archive, "x", compression=ZIP_DEFLATED) as z:
        for f in CODE:
            z.write(repo / f, "build/" + f)
        z.writestr(
            "build/Dockerfile", "FROM " + BASE + "\nCOPY --chown=10001:10001 . /app/\n"
        )
        z.writestr("base.json", json.dumps(dict(image=identity(), tag=TAG)))
        z.writestr(
            "compose.yaml",
            (repo / "deploy/compose.integrations.yaml")
            .read_text("utf8")
            .replace(BASE, TAG),
        )
        z.write(repo / "deploy/nginx.conf", "config/nginx.conf")
        z.write(repo / "deploy/README.workflows.md", "README.md")
        for f in dist.rglob("*"):
            if (
                f.is_file()
                and not f.is_symlink()
                and f.suffix.lower()
                in (
                    ".js",
                    ".mjs",
                    ".webp",
                    ".css",
                    ".html",
                    ".png",
                    ".svg",
                    ".ico",
                    ".woff",
                    ".woff2",
                    ".webmanifest",
                    ".txt",
                    ".json",
                    ".wasm",
                )
            ):
                z.write(f, "config/dist/" + f.relative_to(dist).as_posix())
    print(hashlib.sha256(archive.read_bytes()).hexdigest())


def install(archive, dest, checksum):
    if (
        dest.exists()
        or archive.stat().st_size > 128 * 1024 * 1024
        or hashlib.sha256(archive.read_bytes()).hexdigest() != checksum.lower()
    ):
        raise ValueError("请使用新目录，并核对安装包摘要。")
    with TemporaryDirectory(dir=dest.parent) as temp, ZipFile(archive) as z:
        if sum(i.file_size for i in z.infolist()) > 256 * 1024 * 1024:
            raise ValueError("文件超限。")
        if json.loads(z.read("base.json"))["image"] != identity():
            raise ValueError("本机 RC4 基础镜像与验收基线不同。")
        for name in z.namelist():
            path = Path(temp) / name
            if (
                not path.resolve().is_relative_to(Path(temp).resolve())
                or ":" in name
                or "\\" in name
            ):
                raise ValueError("安装包路径无效。")
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as file:
                file.write(z.read(name))
        root = Path(temp)
        subprocess.run(
            [
                "docker",
                "build",
                "--pull=false",
                "--network=none",
                "-t",
                TAG,
                str(root / "build"),
            ],
            check=True,
        )
        dest.mkdir()
        for name in ("compose.yaml", "config", "README.md"):
            shutil.move(str(root / name), dest / name)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("action", choices=["pack", "install"])
    cli.add_argument("archive", type=Path)
    cli.add_argument("directory", type=Path)
    cli.add_argument("--sha256", default="")
    args = cli.parse_args()
    if args.action == "pack":
        pack(args.archive, args.directory)
    else:
        install(args.archive, args.directory, args.sha256)
