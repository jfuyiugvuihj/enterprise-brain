#!/usr/bin/env python3
"""Coordinate existing backup/restore CLIs on an explicitly named Compose project."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_ROOT = Path(__file__).resolve().parents[1]
if str(DEFAULT_ROOT) not in sys.path:
    sys.path.insert(0, str(DEFAULT_ROOT))

from scripts.delivery.orchestrate import compose_files


def compose(install_path: str, project: str, env_file: str, *args: str,
            frontend_port: int, backend_port: int,
            ollama_volume: str) -> subprocess.CompletedProcess:
    root = Path(install_path).resolve()
    file_args = [argument for file in compose_files(root) for argument in ("-f", str(file))]
    environment = os.environ.copy()
    environment["COMPOSE_PROJECT_NAME"] = project
    environment["DELIVERY_FRONTEND_PORT"] = str(frontend_port)
    environment["DELIVERY_BACKEND_PORT"] = str(backend_port)
    environment["HTTP_PORT"] = str(frontend_port)
    environment["BACKEND_HOST_PORT"] = str(backend_port)
    environment["DELIVERY_BACKEND_IMAGE"] = os.environ.get(
        "DELIVERY_BACKEND_IMAGE", "enterprise-brain:local")
    environment["DELIVERY_FRONTEND_IMAGE"] = os.environ.get(
        "DELIVERY_FRONTEND_IMAGE", "enterprise-brain-frontend:local")
    environment["DELIVERY_OLLAMA_VOLUME"] = ollama_volume
    return subprocess.run(
        ["docker", "compose", "--project-directory", str(root), "--project-name", project,
         "--env-file", env_file, *file_args, *args],
        cwd=root, text=True, encoding="utf-8", errors="replace",
        capture_output=True, check=True, env=environment)


def plan(project: str, backup_dir: str) -> dict:
    return {
        "status": "plan",
        "target_project": project,
        "backup_dir": str(Path(backup_dir).resolve()),
        "steps": [
            "quiesce admission and record current queue depth",
            "dump PostgreSQL with paired globals",
            "archive documents, data, static and logs",
            "hash every artifact and write recovery-manifest.json",
            "restore into a different directory, database and Compose project",
            "start a fresh Redis volume and reconcile queue identities",
            "verify authorization, hashes, sessions, calculations and PDF bytes",
        ],
        "redis_policy": "never copy live queue bytes as a recovery point",
    }


def backup(project: str, env_file: str, directory: str, confirm: str,
           frontend_port: int, backend_port: int, ollama_volume: str,
           install_path: str = str(DEFAULT_ROOT)) -> dict:
    expected = f"{project}:backup"
    if confirm != expected:
        raise ValueError(f"confirmation token must be {expected!r}")
    root = Path(install_path).resolve()
    host_directory = Path(directory).resolve()
    compose(root, project, env_file, "stop", "backend", "worker", "scheduler",
            frontend_port=frontend_port, backend_port=backend_port,
            ollama_volume=ollama_volume)
    try:
        proc = compose(root, project, env_file, "run", "--rm", "--no-deps", "-T",
                       "--volume", f"{SCRIPT_ROOT}:/app/delivery-scripts:ro",
                       "--volume", f"{host_directory}:/backup",
                       "backend",
                       "python", "/app/delivery-scripts/delivery/recovery_worker.py", "backup",
                       "--directory", "/backup", frontend_port=frontend_port,
                       backend_port=backend_port, ollama_volume=ollama_volume)
    finally:
        compose(root, project, env_file, "start", "backend", "worker", "scheduler",
                frontend_port=frontend_port, backend_port=backend_port,
                ollama_volume=ollama_volume)
    return {"status": "backup_complete", "project": project,
            "result": proc.stdout.strip()}


def restore(project: str, env_file: str, directory: str, target_root: str,
            target_database_url_env: str, confirm: str,
            frontend_port: int, backend_port: int, ollama_volume: str,
            install_path: str = str(DEFAULT_ROOT),
            source_project: str = "") -> dict:
    expected = f"{project}:restore"
    if confirm != expected:
        raise ValueError(f"confirmation token must be {expected!r}")
    if source_project and source_project == project:
        raise ValueError("restore target project must differ from the source project")
    if target_database_url_env not in ("DATABASE_URL", "TARGET_DATABASE_URL"):
        raise ValueError(
            "restore credentials must be supplied through the target container's "
            "DATABASE_URL or TARGET_DATABASE_URL"
        )
    root = Path(install_path).resolve()
    host_directory = Path(directory).resolve()
    if not host_directory.is_dir():
        raise ValueError(f"backup directory does not exist: {host_directory}")

    # Start only the empty target database first.  A nonempty public schema is refused:
    # restoring over a live or partially initialized target is not an isolated drill.
    compose(root, project, env_file, "up", "-d", "--pull", "never",
            "--wait", "postgres",
            frontend_port=frontend_port, backend_port=backend_port,
            ollama_volume=ollama_volume)
    existing_tables = compose(
        root, project, env_file, "exec", "-T", "postgres",
        "sh", "-c",
        "psql -U \"$POSTGRES_USER\" -d \"$POSTGRES_DB\" -tAc "
        "\"SELECT count(*) FROM pg_tables WHERE schemaname = 'public';\"",
        frontend_port=frontend_port, backend_port=backend_port,
        ollama_volume=ollama_volume,
    ).stdout.strip()
    try:
        table_count = int(existing_tables.splitlines()[-1].strip())
    except (IndexError, ValueError) as exc:
        raise ValueError(
            f"could not prove the restore target database is empty: {existing_tables!r}"
        ) from exc
    if table_count:
        raise ValueError(
            f"restore target public schema is not empty ({table_count} tables); "
            "choose a new Compose project or clean it explicitly"
        )

    completed = False
    try:
        proc = compose(root, project, env_file, "run", "--rm", "--no-deps", "-T",
                       "--volume", f"{SCRIPT_ROOT}:/app/delivery-scripts:ro",
                       "--volume", f"{host_directory}:/backup:ro",
                       "backend",
                       "python", "/app/delivery-scripts/delivery/recovery_worker.py", "restore",
                       "--directory", "/backup", "--target-root", target_root,
                       "--database-url-env", target_database_url_env,
                       frontend_port=frontend_port, backend_port=backend_port,
                       ollama_volume=ollama_volume)
        completed = True
    except BaseException:
        try:
            compose(root, project, env_file, "stop", "frontend", "backend",
                    "worker", "scheduler", "postgres",
                    frontend_port=frontend_port, backend_port=backend_port,
                    ollama_volume=ollama_volume)
        except subprocess.CalledProcessError:
            pass
        raise
    finally:
        if completed:
            # This also creates a fresh target-specific Redis volume.
            compose(root, project, env_file, "up", "-d", "--no-build",
                    "--pull", "never", "--wait",
                    frontend_port=frontend_port, backend_port=backend_port,
                    ollama_volume=ollama_volume)
    return {"status": "restore_complete", "project": project,
            "source_project": source_project,
            "result": proc.stdout.strip(),
            "warning": "Redis queue bytes were intentionally not restored; reconcile before admitting work.",
            "target_services_left_stopped_on_failure": True}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--project", required=True)
    p.add_argument("--backup-dir", required=True)
    for name in ("backup", "restore"):
        child = sub.add_parser(name)
        child.add_argument("--project", required=True)
        child.add_argument("--env-file", required=True)
        child.add_argument("--directory", required=True)
        child.add_argument("--confirm")
        child.add_argument("--frontend-port", type=int, required=True)
        child.add_argument("--backend-port", type=int, required=True)
        child.add_argument("--ollama-volume", required=True)
        child.add_argument("--install-path", default=str(DEFAULT_ROOT))
        if name == "restore":
            child.add_argument("--target-root", required=True)
            child.add_argument("--database-url-env", default="DATABASE_URL")
            child.add_argument("--source-project", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "plan":
            report = plan(args.project, args.backup_dir)
        elif args.command == "backup":
            report = backup(args.project, args.env_file, args.directory, args.confirm,
                            args.frontend_port, args.backend_port, args.ollama_volume,
                            args.install_path)
        else:
            report = restore(args.project, args.env_file, args.directory,
                             args.target_root, args.database_url_env, args.confirm,
                             args.frontend_port, args.backend_port, args.ollama_volume,
                             args.install_path, args.source_project)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"recovery {args.command} failed: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
