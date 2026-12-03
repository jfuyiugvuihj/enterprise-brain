"""Preview and import operating data from a single read-only source directory."""

import argparse
import getpass
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
from datetime import datetime, timezone
from urllib.parse import urlsplit

import requests
from filelock import FileLock, Timeout

from app.documents.file_security import UploadSecurityError, sanitize_upload_filename


TABLE_TYPES = {
    ".csv": "text/csv",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}
MAX_FILE_BYTES = 25 * 1024 * 1024
LABELS = {
    "add": "新增",
    "update": "更新",
    "unchanged": "无变化",
    "missing": "源文件缺失，待核对是否撤下",
    "retired": "源文件已撤下或当前不可见",
    "conflict": "同名文件或站内版本冲突，需人工核对",
}
RESULT_LABELS = {"published": "已同步", "skipped": "无需同步", "attention": "需要核对", "failed": "未确认同步"}


class SyncError(Exception):
    pass


def site_url(value):
    parsed = urlsplit(value)
    local = parsed.hostname in {"127.0.0.1", "localhost", "::1"}
    if (
        not parsed.hostname or parsed.username or parsed.password
        or parsed.path not in {"", "/"} or parsed.query or parsed.fragment
        or not (parsed.scheme == "https" or parsed.scheme == "http" and local)
    ):
        raise SyncError("请提供企业智脑 HTTPS 站点地址。本机验收可使用回环 HTTP 地址。")
    return value.rstrip("/")


def file_snapshot(path):
    """Read one stable, regular file. Reject links, reparse points and busy writes."""
    def ordinary(info):
        return stat.S_ISREG(info.st_mode) and not (
            getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        )

    def stamp(info):
        return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns

    before = path.lstat()
    if not ordinary(before) or before.st_size > MAX_FILE_BYTES:
        raise SyncError(f"{path.name} 不是普通文件，或超过 25 MiB。")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    with os.fdopen(os.open(path, flags), "rb") as handle:
        opened = os.fstat(handle.fileno())
        if not ordinary(opened) or stamp(opened) != stamp(before):
            raise SyncError(f"{path.name} 正在变化，请重新扫描。")
        content = handle.read(MAX_FILE_BYTES + 1)
    if len(content) > MAX_FILE_BYTES or stamp(path.lstat()) != stamp(before):
        raise SyncError(f"{path.name} 正在变化，请重新扫描。")
    return content


def scan(root):
    names = set()
    hashes = {}
    for path in sorted(root.iterdir(), key=lambda item: item.name):
        if path.suffix.lower() not in TABLE_TYPES:
            continue
        if not path.name.isprintable() or sanitize_upload_filename(path.name) != path.name:
            raise SyncError(f"文件名需要调整：{path.name}")
        normalized = path.name.casefold()
        if normalized in names:
            raise SyncError(f"目录有仅大小写不同的同名文件：{path.name}")
        names.add(normalized)
        hashes[path.name] = hashlib.sha256(file_snapshot(path)).hexdigest()
    return hashes


def make_plan(source, managed, catalogue):
    plan = []
    for name in sorted(source.keys() | managed.keys()):
        old = managed.get(name)
        current = catalogue.get(name.casefold())
        checksum = source.get(name)
        same_record = old and current and all(old[key] == current.get(key) for key in ("dataset_id", "version_id"))
        if checksum is None:
            action = "missing" if same_record else ("conflict" if current else "retired")
        elif not old and not current:
            action = "add"
        elif same_record:
            action = "unchanged" if old["sha256"] == checksum else "update"
        else:
            action = "conflict"
        plan.append({"filename": name, "action": action, "sha256": checksum,
                     "version_id": current.get("version_id") if current else None})
    return plan


def save_state(path, state):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", delete=False, dir=path.parent) as handle:
        temp = Path(handle.name)
        try:
            json.dump(state, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        except BaseException:
            handle.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def call(client, method, url, **kwargs):
    response = client.request(method, url, timeout=(5, 90), allow_redirects=False, **kwargs)
    if response.status_code != 200:
        messages = {
            400: "请求被拒绝，请核对文件格式或文件名。",
            401: "登录失败或会话已失效，请核对账号后重试。",
            403: "当前账号没有操作权限。",
            409: "同名资料或版本已变化，请重新扫描。",
            413: "文件超过站点上传限制。",
            503: "服务暂不可用，请稍后重新扫描。",
        }
        raise SyncError(messages.get(response.status_code, "请求未完成，请到资料中心核对。"))
    return response.json()


def print_last_run(receipt):
    if not isinstance(receipt, dict):
        return
    finished = receipt.get("finished_at")
    timestamp = finished or receipt.get("started_at")
    print(f'上次同步时间 {timestamp}' + ('' if finished else '（上次未完整结束）'))
    for result in receipt["files"]:
        detail = result.get("message") or result.get("version_id") or LABELS[result["action"]]
        print(f'{RESULT_LABELS[result["status"]]}  {result["filename"]}  {detail}')


def sync_directory(client, base, identity, root, state_path, apply_id=None):
    """Apply only the previewed snapshot. Missing files are never deleted implicitly."""
    endpoint = base + "/api/v1"
    account = call(client, "GET", endpoint + "/account")
    if account.get("username") != identity or account.get("role") != "admin" or not account.get("department"):
        raise SyncError("请使用已登记部门的管理员账号。此部门将用于新增资料的可见范围。")
    binding = {"site": base, "directory": str(root), "username": identity, "department": account["department"]}
    if state_path.exists():
        state = json.loads(state_path.read_text(encoding="utf-8"))
        if state.get("source") != binding or not isinstance(state.get("files"), dict):
            raise SyncError("状态文件属于另一站点、目录、账号或部门。")
    else:
        state = {"source": binding, "files": {}}

    if apply_id is None:
        print_last_run(state.get("last_run"))
    published = call(client, "GET", endpoint + "/data-files").get("files", [])
    catalogue = {row["filename"].casefold(): row for row in published}
    plan = make_plan(scan(root), state["files"], catalogue)
    fingerprint = hashlib.sha256(json.dumps([binding, plan], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    for item in plan:
        print(f'{LABELS[item["action"]]}  {item["filename"]}')
    print(f"扫描编号 {fingerprint}")
    if apply_id is None:
        return 0
    if apply_id != fingerprint:
        raise SyncError("目录或站内版本已变化。请重新预览后使用新的扫描编号。")
    receipt = {"started_at": datetime.now(timezone.utc).isoformat(), "files": []}
    state["last_run"] = receipt
    save_state(state_path, state)
    attention = False
    for item in plan:
        name, operation = item["filename"], item["action"]
        result = {"filename": name, "action": operation}
        if item["version_id"]:
            result["previous_version_id"] = item["version_id"]
        if operation in {"missing", "conflict"}:
            attention = True
            result["status"] = "attention"
        elif operation not in {"add", "update"}:
            result["status"] = "skipped"
        else:
            try:
                content = file_snapshot(root / name)
                if hashlib.sha256(content).hexdigest() != item["sha256"]:
                    raise SyncError("文件已变化，本次未提交。请重新扫描。")
                data = {"classification": "2"} if operation == "add" else {
                    "new_version": "true", "expected_version_id": item["version_id"],
                }
                upload = call(client, "POST", endpoint + "/upload-excel", data=data,
                              files={"file": (name, content, TABLE_TYPES[Path(name).suffix.lower()])})
                if upload.get("filename") != name or not upload.get("dataset_id") or not upload.get("version_id"):
                    raise SyncError("上传回执不完整，请到资料中心核对。")
                state["files"][name] = {"dataset_id": upload["dataset_id"], "version_id": upload["version_id"],
                                        "sha256": item["sha256"]}
                result.update(status="published", version_id=upload["version_id"])
                print(f'已同步  {name}  {upload["version_id"]}')
            except (SyncError, OSError, requests.RequestException) as error:
                attention = True
                if isinstance(error, SyncError):
                    message = str(error)
                elif isinstance(error, requests.RequestException):
                    message = "连接中断，请先在资料中心核对结果。"
                else:
                    message = "源文件无法读取，请检查源目录后重新扫描。"
                result.update(status="failed", message=message)
                print(f"需要核对  {name}  {message}")
        receipt["files"].append(result)
        save_state(state_path, state)
    receipt["finished_at"] = datetime.now(timezone.utc).isoformat()
    save_state(state_path, state)
    return 2 if attention else 0


def main():
    parser = argparse.ArgumentParser(description="预览并同步企业智脑经营数据目录。")
    parser.add_argument("--site", required=True)
    parser.add_argument("--username", required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--state", type=Path, required=True, help="源目录以外的本机状态文件")
    parser.add_argument("--apply", metavar="扫描编号", help="按已预览的扫描编号执行")
    args = parser.parse_args()
    try:
        base = site_url(args.site)
        root = args.source.resolve(strict=True)
        state = args.state.resolve()
        if not root.is_dir() or root == state or root in state.parents:
            raise SyncError("源目录必须可读，状态文件必须保存在源目录之外。")
        state.parent.mkdir(parents=True, exist_ok=True)
        with FileLock(state.with_suffix(state.suffix + ".lock"), timeout=5), requests.Session() as client:
            client.trust_env = False
            login = call(client, "POST", base + "/api/v1/login", json={
                "username": args.username, "password": getpass.getpass("企业智脑密码："),
            })
            token = login.get("token")
            if not token:
                raise SyncError("登录未完成，请核对账号状态。")
            client.headers["Authorization"] = "Bearer " + token
            return sync_directory(client, base, args.username, root, state, args.apply)
    except Timeout:
        print("另一轮同步正在执行，请稍后再试。", file=sys.stderr)
        return 1
    except (OSError, SyncError, UploadSecurityError, ValueError, KeyError) as error:
        print(f"同步未完成：{error}", file=sys.stderr)
        return 1
    except requests.RequestException:
        print("无法连接企业智脑。请检查网络、证书或本机服务状态。", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
