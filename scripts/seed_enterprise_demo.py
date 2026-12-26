"""Populate a reusable, fictional enterprise in an isolated local preview."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import sys
from collections import Counter
from datetime import date, timedelta
from getpass import getpass
from pathlib import Path
from urllib.parse import quote, urlsplit

import requests
from enterprise_demo_data import (
    DEPARTMENTS,
    NAMESPACE,
    PROJECTS,
    artifact_name,
    company_documents,
    csv_bytes,
    month_totals,
    operating_tables,
    policy_editions,
    sales_rows,
)
from enterprise_demo_documents import evidence_library
from seed_workspace import DEFAULT_MANIFEST, _content_type, load_manifest

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_URL = "http://127.0.0.1:18620"
POLICY = artifact_name("差旅费用管理办法.txt")
STAGES = ("business", "knowledge", "evidence", "questions")
VISIBLE_POLICIES = {
    "差旅费报销细则_2026版.txt",
    "费用报销管理制度V2.1.txt",
    "新员工入职指南_V2.txt",
    "客户服务管理制度.txt",
    "员工手册_2025正式版.txt",
    "采购管理制度_最新.txt",
}


class SeedError(RuntimeError):
    def __init__(self, action, status=None, detail=""):
        self.status = status
        super().__init__(
            f"{action}"
            + (f" · HTTP {status}" if status else "")
            + (f" · {detail}" if detail else "")
        )


class Client:
    def __init__(self, base, username, password):
        self.base = base
        self.session = requests.Session()
        self.session.trust_env = False
        self.login = self.call(
            "POST", "/login", json={"username": username, "password": password}
        )
        if not self.login.get("token") or self.login.get("username") != username:
            raise SeedError(f"{username} 的登录回执无效")
        self.session.headers["Authorization"] = f"Bearer {self.login['token']}"
        if self.login.get("must_change_password"):
            raise SeedError(f"{username} 需要先修改密码")

    def call(self, method, endpoint, *, timeout=35, output="json", **kwargs):
        try:
            response = self.session.request(
                method,
                self.base + "/api/v1" + endpoint,
                timeout=timeout,
                allow_redirects=False,
                **kwargs,
            )
        except requests.RequestException as exc:
            raise SeedError(f"{method} {endpoint}", detail=type(exc).__name__) from exc
        if not response.ok or response.is_redirect:
            detail = ""
            if "json" in response.headers.get("Content-Type", ""):
                try:
                    value = response.json().get("detail")
                    if isinstance(value, str):
                        detail = " ".join(value.split())[:130]
                    elif isinstance(value, list):
                        detail = ", ".join(
                            ".".join(map(str, item.get("loc", []))) for item in value
                        )
                except (ValueError, AttributeError):
                    pass
            raise SeedError(f"{method} {endpoint}", response.status_code, detail)
        if output == "bytes":
            return response.content
        if output == "text":
            return response.text
        try:
            return response.json()
        except ValueError as exc:
            raise SeedError(f"{method} {endpoint} 返回的不是 JSON") from exc


def local_preview(require_restored=False):
    original = Path.home() / "AppData/Local/Temp/enterprise-brain-preview-20261211"
    runtime = original.with_name(original.name + "-role-copy-18616")
    if (runtime / "preview-copy-ready").read_text().strip() != "isolated-18616":
        raise SeedError("默认隔离预览缺少确认标记")
    db_pid = (runtime / "postgres/postmaster.pid").read_text().splitlines()
    if (
        len(db_pid) < 6
        or db_pid[3] != "18616"
        or db_pid[5] != "127.0.0.1"
        or Path(db_pid[1]).resolve() != (runtime / "postgres").resolve()
    ):
        raise SeedError("默认预览数据库未监听预期的本机端口")
    restored_config = runtime / "rehearsal-admin-login.json"
    if require_restored or restored_config.is_file():
        username, port, config_path = "preview-lab-admin", 18623, restored_config
    else:
        username, port, config_path = "preview-admin", 18615, original / "preview-local.json"
    if config_path.is_file():
        config = json.loads(config_path.read_text(encoding="utf-8-sig"))
        if (config["username"], config["port"], config["dbPort"]) != (
            username,
            port,
            18616,
        ):
            raise SeedError("默认目标的预览配置不一致")
        return config["username"], config["pass"], runtime
    password = os.environ.get("EB_DEMO_ADMIN_PASSWORD")
    if not password:
        if not sys.stdin.isatty():
            raise SeedError(
                "原预览登录配置已清理。请提供隔离管理员的 EB_DEMO_ADMIN_PASSWORD"
            )
        password = getpass(f"隔离站 {username} 密码：")
    return username, password, runtime


def account_plan():
    for department in DEPARTMENTS:
        for job, role in (
            ("lead", "manager"),
            ("analyst", "staff"),
            ("staff", "staff"),
        ):
            yield f"{department}-{job}", role, department
    yield "auditor", "auditor", "finance"


def get_credentials(filename, existing):
    if filename.exists():
        return json.loads(filename.read_text(encoding="utf-8"))
    names = {f"{NAMESPACE}-{key}" for key, _, _ in account_plan()} | {
        f"{NAMESPACE}-finance-review"
    }
    if names.intersection(existing):
        raise SeedError("工作区已有同名前缀账号，请保留并复用上次生成的账号文件")
    values = {name: secrets.token_urlsafe(12) + "!9" for name in sorted(names)}
    filename.parent.mkdir(exist_ok=True, parents=True)
    with filename.open("x", encoding="utf-8") as handle:
        json.dump(values, handle, ensure_ascii=False, indent=2)
    return values


def configure(admin, credentials, runtime):
    saved_depts = {
        row["name"]: row["key"]
        for row in admin.call("GET", "/admin/departments")["departments"]
    }
    dept_keys = {}
    for key, (name, _, _) in DEPARTMENTS.items():
        label = f"澄川·{name}"
        dept_keys[key] = (
            saved_depts.get(label)
            or admin.call("POST", "/admin/departments", json={"name": label})["key"]
        )
    saved_users = {row["username"]: row for row in admin.call("GET", "/users")["users"]}
    passwords = get_credentials(credentials, saved_users)
    config = admin.call("GET", "/expense-workflows/config")
    existing_process = config.get("process")
    owned_finance = f"{NAMESPACE}-finance-review"
    existing_finance = existing_process and existing_process["approver"]
    if existing_finance and existing_finance != owned_finance:
        # Reuse the earlier preview's expressly created demonstration reviewer.
        # The company-wide assignment belongs to the environment and is never replaced.
        if runtime is None or existing_finance != "demo-finance":
            raise SeedError(
                "该隔离站已设置其他复核人。请用一个新的隔离预览，或先把验收环境的复核人设为样例账号"
            )
        previous = json.loads(
            (runtime / "role-journey-demo-logins.json").read_text(encoding="utf-8")
        )
        finance_password = previous["finance"]["password"]
        if previous["finance"]["username"] != existing_finance:
            raise SeedError("原验收财务账号与审批配置不一致")
    else:
        existing_finance = owned_finance
        finance_password = passwords[existing_finance]

    users = {}
    for job, role, team in [*account_plan(), ("finance-review", "staff", "finance")]:
        username = existing_finance if job == "finance-review" else f"{NAMESPACE}-{job}"
        password = finance_password if job == "finance-review" else passwords[username]
        old = saved_users.get(username)
        if old:
            allowed_previous = job == "finance-review" and username == "demo-finance"
            if old["role"] != role or (
                old["department"] != dept_keys[team] and not allowed_previous
            ):
                raise SeedError(f"{username} 的角色或部门已改动，请核对后重跑")
        else:
            admin.call(
                "POST",
                "/users",
                json={
                    "username": username,
                    "password": password,
                    "role": role,
                    "department": dept_keys[team],
                },
            )
        users[job] = Client(admin.base, username, password)
    if not existing_process:
        admin.call(
            "PUT",
            "/expense-workflows/config/process",
            json={
                "mode": "department",
                "approver": existing_finance,
                "expected_revision": 0,
                "grant_on_save": True,
            },
        )
    reviewers = {row["department"]: row for row in config["department_reviewers"]}
    for key, department in dept_keys.items():
        user = users[f"{key}-lead"].login["username"]
        current = reviewers.get(department)
        if current and current["approver"] != user:
            raise SeedError("保留已调整的一审配置，请核对这个验收部门的审批人")
        if not current:
            admin.call(
                "PUT",
                "/expense-workflows/config/department-reviewer",
                json={
                    "department": department,
                    "approver": user,
                    "expected_revision": 0,
                    "grant_on_save": True,
                },
            )
    return users, dept_keys


def ensure_expenses(users):
    result = Counter()
    cases = (
        ("first", "客户现场交通", 420.50),
        ("second", "联合项目培训", 1260.00),
        ("approved", "异地验收住宿", 1790.00),
        ("rejected", "缺票市内交通", 240.00),
        ("withdrawn", "改期工作会议", 780.00),
        ("approved", "现场调试差旅", 2180.00),
    )
    for number, team in enumerate(DEPARTMENTS):
        applicant, reviewer, finance = (
            users[f"{team}-staff"],
            users[f"{team}-lead"],
            users["finance-review"],
        )
        _, project, city, customer = PROJECTS[number]
        for index, (target, title, amount) in enumerate(cases, 1):
            key = f"{NAMESPACE}-v1-{team}-{index}"
            expense = applicant.call(
                "POST",
                "/expense-workflows/requests",
                json={
                    "amount": amount + number * 20,
                    "expense_type": artifact_name(title),
                    "expense_date": (
                        date(2026, 11, 25) + timedelta(days=index)
                    ).isoformat(),
                    "description": f"{city}的{project}项目为{customer}（虚构）办理{title}。"
                    + (
                        "市内交通凭证尚未补齐。"
                        if target == "rejected"
                        else "已登记项目、费用事由和经办信息。"
                    ),
                    "idempotency_key": key,
                },
            )
            endpoint = f"/expense-workflows/requests/{expense['id']}"
            if expense["status"] == "pending" and expense["current_step"] == 1:
                if target == "withdrawn":
                    expense = applicant.call(
                        "PUT",
                        endpoint + "/withdraw",
                        json={
                            "expected_step": 1,
                            "note": "会议改为远程，撤回差旅申请。",
                        },
                    )
                elif target != "first":
                    rejected = target == "rejected"
                    expense = reviewer.call(
                        "PUT",
                        endpoint + "/decision",
                        json={
                            "expected_step": 1,
                            "decision": "reject" if rejected else "approve",
                            "note": "请补齐交通凭证和发生日期后重新申请。"
                            if rejected
                            else "已核对项目安排、期间及费用用途。",
                        },
                    )
            if (
                target == "approved"
                and expense["status"] == "pending"
                and expense["current_step"] == 2
            ):
                expense = finance.call(
                    "PUT",
                    endpoint + "/decision",
                    json={
                        "expected_step": 2,
                        "decision": "approve",
                        "note": "已核对示例票据、金额和当期费用标准。",
                    },
                )
            result[
                f"pending-{expense['current_step']}"
                if expense["status"] == "pending"
                else expense["status"]
            ] += 1
    return dict(result)


def upload_dataset(client, name, rows, current=None):
    fields = {"classification": "1"}
    if current:
        fields.update(new_version="true", expected_version_id=current)
    return client.call(
        "POST",
        "/upload-excel",
        files={"file": (name, csv_bytes(rows), "text/csv")},
        data=fields,
        timeout=120,
    )


def ensure_datasets(users):
    stored = {}
    for team, title, rows in operating_tables():
        client = users[f"{team}-analyst"]
        name = artifact_name(title + ".csv")
        found = next(
            (
                row
                for row in client.call("GET", "/data-files")["files"]
                if row["filename"] == name
            ),
            None,
        )
        if team == "sales":
            # Resume an interrupted first run only when the bytes are our original fixture.
            old = [dict(row) for row in rows]
            adjusted = old[8 * len(PROJECTS) + 3]
            adjusted["成本"] -= 2500
            adjusted["毛利"] += 2500
            if found is None:
                found = upload_dataset(client, name, old)
            elif (
                hashlib.sha256(
                    client.call(
                        "GET",
                        f"/data-files/{quote(name, safe='')}/file",
                        output="bytes",
                    )
                ).digest()
                != hashlib.sha256(csv_bytes(old)).digest()
            ):
                stored[team] = (name, found["version_id"])
                continue
            found = upload_dataset(client, name, rows, found["version_id"])
        if found is None:
            found = upload_dataset(client, name, rows)
        stored[team] = (name, found["version_id"])
    return stored


def ensure_alerts(users, tables):
    for team, metric, threshold, name in (
        ("engineering", "故障分钟", 150, "设备巡检异常"),
        ("delivery", "逾期任务", 3, "交付逾期提醒"),
        ("purchasing", "实际到货天数", 10, "采购到货延期"),
    ):
        actor = users[f"{team}-lead"]
        filename, version = tables[team]
        title = artifact_name(name)
        rules = actor.call("GET", "/alerts/rules")["rules"]
        rule = next((row for row in rules if row["name"] == title), None)
        if rule is None:
            rule = actor.call(
                "POST",
                "/alerts/rules",
                json={
                    "name": title,
                    "metric": metric,
                    "op": "gt",
                    "threshold": threshold,
                    "data_filename": filename,
                    "expected_version_id": version,
                    "query": f"筛选{metric}大于{threshold}的记录",
                },
            )
        alerts = [
            row
            for row in actor.call("GET", "/alerts")["alerts"]
            if row.get("rule_id") == rule["id"]
        ]
        if not alerts:
            triggered = actor.call(
                "POST", "/alerts/check", json={"rule_ids": [rule["id"]]}, timeout=120
            )["triggered"]
            print(
                f"异常巡检 {name} · 新增 {len(triggered) if isinstance(triggered, list) else triggered}",
                flush=True,
            )
            alerts = [
                row
                for row in actor.call("GET", "/alerts")["alerts"]
                if row.get("rule_id") == rule["id"]
            ]
        if not alerts:
            raise SeedError(f"巡检后没有找到样例异常：{name}")
        if team == "engineering":
            continue
        alert = alerts[0]
        path = f"/alerts/{alert['id']}"
        if alert["status"] == "open":
            alert = actor.call("POST", path + "/ack")["alert"]
        if team == "purchasing" and alert["status"] == "acknowledged":
            actor.call(
                "POST",
                path + "/close",
                json={"note": "已核对到货凭证并补记供应商交付日期。"},
            )


def ensure_expense_checks(users):
    applicant = users["sales-staff"]
    receipts = applicant.call("GET", "/approval/prechecks")["receipts"]
    for index, (label, amount, effective) in enumerate(
        (
            ("杭州住宿旧标准", 450, "2026-10-20"),
            ("杭州住宿新标准", 450, "2026-11-20"),
            ("杭州住宿超标准", 520, "2026-11-26"),
        )
    ):
        title = artifact_name(label)
        if any(row["expense_type"] == title for row in receipts):
            continue
        standard = 420 if index == 0 else 480
        response = applicant.call(
            "POST",
            "/approval/precheck",
            json={
                "amount": amount,
                "standard": standard,
                "standard_source": "explicit",
                "expense_type": title,
                "expense_date": effective,
                "retain_result": True,
            },
        )
        if not response.get("receipt_id"):
            raise SeedError(f"费用自查未生成可回看的结果：{title}")


def ensure_report(admin, users):
    client = users["sales-lead"]
    title = artifact_name("秋季销售与毛利简报")
    existing = client.call("GET", "/artifacts")["artifacts"]
    report = next(
        (item for item in existing if item["filename"].startswith(title)), None
    )
    months = month_totals(sales_rows())
    if report is None:
        total = sum(sales for sales, _ in months.values())
        report = client.call(
            "POST",
            "/export",
            timeout=65,
            json={
                "title": title,
                "format": "pdf",
                "sections": [
                    {"type": "heading", "content": "当期经营", "level": 1},
                    {
                        "type": "text",
                        "content": f"澄川工业服务（验收样例）共计 72 条销售记录，销售额 {total:,} 元。",
                    },
                    {
                        "type": "table",
                        "headers": ["月份", "销售额（元）", "成本（元）", "毛利（元）"],
                        "rows": [
                            [month, f"{sales:,}", f"{cost:,}", f"{sales - cost:,}"]
                            for month, (sales, cost) in months.items()
                        ],
                    },
                    {
                        "type": "text",
                        "content": "数据从 2026 年 9 月中旬到 12 月初。首尾月份仅统计表内日期。毛利等于销售额减成本。",
                    },
                ],
            },
        )["artifact"]
    if not client.call(
        "GET", f"/artifacts/{report['artifact_id']}/download", output="bytes"
    ).startswith(b"%PDF-"):
        raise SeedError("样例 PDF 下载内容无效")
    if not any(
        item["artifact_type"] == "chart"
        and item.get("owner_id") == report.get("owner_id")
        for item in existing
    ):
        client.call(
            "POST",
            "/chart",
            timeout=65,
            json={
                "type": "line",
                "title": artifact_name("销售与毛利趋势"),
                "labels": list(months),
                "datasets": {
                    "销售额": [sales for sales, _ in months.values()],
                    "毛利": [sales - cost for sales, cost in months.values()],
                },
            },
        )
    # Management can inspect the same artifact on a workstation without changing access rules.
    if not any(
        item["artifact_id"] == report["artifact_id"]
        for item in admin.call("GET", "/artifacts")["artifacts"]
    ):
        raise SeedError("管理员成果列表未看到样例简报")
    return report["artifact_id"]


def read_corpus(manifest_path):
    config = load_manifest(manifest_path)
    folder = ROOT / config["corpus_directory"]
    present, missing = [], []
    for name in config["documents"]["files"]:
        if Path(name).name != name:
            raise SeedError("原始语料清单的文件名必须在同一目录")
        file = folder / name
        (present if file.is_file() else missing).append(
            file if file.is_file() else name
        )
    return present, missing


def upload_document(
    client, admin, name, payload, *, shared=False, publish_only=False, level=1
):
    if not publish_only:
        row = client.call(
            "POST",
            "/upload",
            files={"file": (name, payload, _content_type(name))},
            data={"classification": str(level)},
            timeout=180,
        )
        state = row.get("index_status") or "unreported"
    else:
        state = "indexed"
    if shared and state == "indexed":
        admin.call(
            "PUT",
            f"/documents/{quote(name, safe='')}/visibility",
            json={"visibility": "enterprise_shared"},
        )
    return state


def ensure_evidence(admin, users, library, limit):
    catalog = {
        row["filename"]: row
        for row in admin.call("GET", "/documents/catalog")["documents"]
    }
    counts = Counter()
    processed = 0
    for document in library:
        name = document.filename
        actor = users[f"{document.team}-{'lead' if document.level > 1 else 'analyst'}"]
        existing = catalog.get(name)
        recorded = 1 if existing else 0
        if existing and len(document.editions) > 1:
            path = f"/documents/{quote(name, safe='')}/versions"
            recorded = len(actor.call("GET", path)["versions"])
        pending = document.editions[recorded:]
        if pending and limit is not None and processed >= limit:
            break
        if pending:
            for edition in pending:
                result = upload_document(
                    actor,
                    admin,
                    name,
                    document.render(edition),
                    level=document.level,
                    shared=document.shared and edition == document.editions[-1],
                )
                if result != "indexed":
                    raise SeedError(f"证据文档未被索引：{name} · {result}")
                counts["uploaded versions"] += 1
            processed += 1
            print(f"证据文档已入库 · {name} · {len(pending)} 个版本", flush=True)
        else:
            if existing.get("index_status") != "indexed":
                raise SeedError(
                    f"现有专项资料未被索引：{name} · {existing.get('index_status', 'unknown')}"
                )
            counts["existing documents"] += 1
            # Resume a run that stopped after indexing but before publishing.
            if (
                document.shared
                and existing.get("index_status") == "indexed"
                and existing.get("visibility") != "enterprise_shared"
            ):
                upload_document(actor, admin, name, b"", shared=True, publish_only=True)
    return dict(counts)


def ensure_knowledge(admin, users, files, limit):
    catalog = {
        row["filename"]: row
        for row in admin.call("GET", "/documents/catalog")["documents"]
    }
    counts = Counter()
    editions = list(policy_editions())
    if POLICY not in catalog:
        counts[
            upload_document(
                users["finance-analyst"], admin, POLICY, editions[0].encode("utf-8")
            )
        ] += 1
    versions = users["finance-analyst"].call(
        "GET", f"/documents/{quote(POLICY, safe='')}/versions"
    )["versions"]
    if len(versions) == 1:
        counts[
            upload_document(
                users["finance-analyst"],
                admin,
                POLICY,
                editions[1].encode("utf-8"),
                shared=True,
            )
        ] += 1
    elif catalog.get(POLICY, {}).get("visibility") != "enterprise_shared":
        upload_document(
            users["finance-analyst"], admin, POLICY, b"", shared=True, publish_only=True
        )

    # Alternate between actual company fixtures and the original library.
    original = [
        ("finance" if file.name in VISIBLE_POLICIES else "people", file.name, file)
        for file in sorted(
            files, key=lambda file: (file.name not in VISIBLE_POLICIES, file.name)
        )
    ]
    generated = list(company_documents())
    work = []
    for index in range(max(len(original), len(generated))):
        if index < len(original):
            work.append(original[index])
        if index < len(generated):
            work.append(generated[index])
    processed = 0
    for team, name, content in work:
        existing = catalog.get(name)
        shared = name in VISIBLE_POLICIES
        if existing:
            counts["existing-" + str(existing.get("index_status", "unknown"))] += 1
            if (
                shared
                and existing.get("index_status") == "indexed"
                and existing.get("visibility") != "enterprise_shared"
            ):
                upload_document(
                    users[f"{team}-analyst"],
                    admin,
                    name,
                    b"",
                    shared=True,
                    publish_only=True,
                )
            continue
        if limit is not None and processed >= limit:
            break
        payload = content.read_bytes() if isinstance(content, Path) else content
        try:
            state = upload_document(
                users[f"{team}-analyst"], admin, name, payload, shared=shared
            )
            counts[state] += 1
            if state != "indexed":
                print(f"资料状态 {state} · {name}", flush=True)
        except SeedError as exc:
            counts["error"] += 1
            print(f"资料未完成 {name} · {exc}", flush=True)
            if exc.status == 503:
                raise SeedError(
                    "知识库索引当前不可用，保留已上传的资料，待服务恢复后重跑"
                ) from exc
        processed += 1
        if processed % 10 == 0:
            print(f"知识库本次处理 {processed} 份 · {dict(counts)}", flush=True)
    if counts["error"]:
        raise SeedError(f"有 {counts['error']} 份资料上传未完成")
    return dict(counts)


def ensure_questions(users):
    jobs = [
        (
            "sales-analyst",
            "sales",
            "2026年11月销售额合计是多少？",
            [],
            2,
        ),
        (
            "delivery-staff",
            "policy",
            "按照澄川现行差旅费用管理办法，2026 年 11 月在杭州住宿每晚报销上限是多少？请给出适用日期和原文。",
            [POLICY],
            1,
        ),
    ]
    results = {}
    for job, key, question, documents, edition in jobs:
        client = users[job]
        session_id = f"{NAMESPACE}-question-{key}-v{edition}"
        listing = client.call("GET", "/sessions")["sessions"]
        existing = any(item.get("id") == session_id for item in listing)
        data = {
            "message": question,
            "session_id": session_id,
            "document_filenames": documents,
            "idempotency_key": session_id,
        }
        if key == "sales":
            data.update(
                data_filename=artifact_name("销售与毛利台账.csv"), weekly_data_only=True
            )
        try:
            text = (
                ""
                if existing
                else client.call("POST", "/ask", timeout=330, output="text", json=data)
            )
            events = set(re.findall(r"^event:\s*([\w.]+)\r?$", text, re.MULTILINE))
            body = client.call("GET", f"/sessions/{session_id}")
            answer = " ".join(
                item.get("content", "") or ""
                for item in body.get("messages", [])
                if item.get("role") == "assistant"
            )
            expected = (
                "480"
                if key == "policy"
                else str(
                    sum(
                        item["销售额"]
                        for item in sales_rows()
                        if item["日期"].startswith("2026-11")
                    )
                )
            )
            results[key] = (
                "verified"
                if (
                    (existing or "request.completed" in events)
                    and expected in answer.replace(",", "")
                )
                else "needs review"
            )
        except SeedError as exc:
            print(f"问答 {key} · {exc}", flush=True)
            results[key] = "needs review"
        print(f"问答 {key} · {results[key]} · /chat?session={session_id}", flush=True)
    return results


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default=DEFAULT_URL)
    parser.add_argument(
        "--username",
        help="另一套隔离站的管理员用户名，密码读 EB_DEMO_ADMIN_PASSWORD 或交互输入",
    )
    parser.add_argument(
        "--state-file", type=Path, help="样例账号密码文件，默认放在隔离预览目录"
    )
    parser.add_argument("--manifest", type=Path, default=ROOT / DEFAULT_MANIFEST)
    parser.add_argument(
        "--stage", choices=STAGES, action="append", help="可重复，默认执行全部"
    )
    parser.add_argument(
        "--document-limit", type=int, help="每个资料导入阶段本次最多新上传的文件名数量"
    )
    parser.add_argument("--plan", action="store_true", help="只列样例规模，不连接站点")
    return parser.parse_args()


def main():
    args = arguments()
    original, missing = read_corpus(args.manifest)
    evidence = list(evidence_library())
    print(
        "澄川工业服务（虚构） · 6 个部门 · 20 个验收账号 · 36 张单据 · 6 份经营台账",
        flush=True,
    )
    print(
        f"原始知识库 {len(original)} 份可读、{len(missing)} 份缺源 · 新建 144 份业务资料和 1 份双版本制度",
        flush=True,
    )
    print(
        f"专项业务资料 {len(evidence)} 份、{sum(len(document.editions) for document in evidence)} 个版本",
        flush=True,
    )
    if missing:
        print("缺源文件 · " + "、".join(missing), flush=True)
    if args.plan:
        return 0
    target = urlsplit(args.base_url)
    if (
        target.scheme != "http"
        or target.hostname not in {"127.0.0.1", "localhost"}
        or target.username
        or target.password
        or target.path not in {"", "/"}
        or target.query
        or target.fragment
        or not target.port
    ):
        raise SeedError("只接受显式指定端口的本机隔离预览")
    if args.document_limit is not None and args.document_limit < 0:
        raise SeedError("--document-limit 需要非负整数")
    runtime = None
    restored_url = "http://127.0.0.1:18623"
    if args.base_url.rstrip("/") in (DEFAULT_URL, restored_url) and not args.username:
        name, password, runtime = local_preview(require_restored=args.base_url.rstrip("/") == restored_url)
    elif args.username and args.state_file:
        name, password = (
            args.username,
            os.environ.get("EB_DEMO_ADMIN_PASSWORD") or getpass("隔离站管理员密码："),
        )
    else:
        raise SeedError("另一套本机隔离站需指定 --username 和 --state-file")
    credentials = args.state_file or runtime / "chengchuan-demo-logins.json"
    admin = Client(args.base_url.rstrip("/"), name, password)
    if admin.login.get("role") != "admin":
        raise SeedError("验收准备需要使用隔离站管理员")
    stages = args.stage or STAGES
    users, _ = configure(admin, credentials, runtime)
    print(f"登录已核对 · {len(users)} 个账号 · 账号文件 {credentials}", flush=True)
    if "business" in stages:
        print(f"报销单状态 · {ensure_expenses(users)}", flush=True)
        ensure_expense_checks(users)
        tables = ensure_datasets(users)
        print(f"经营台账 · {len(tables)} 张表", flush=True)
        ensure_alerts(users, tables)
        print(f"简报已下载校验 · {ensure_report(admin, users)}", flush=True)
    if "knowledge" in stages:
        print(
            f"资料处理 · {ensure_knowledge(admin, users, original, args.document_limit)}",
            flush=True,
        )
    if "evidence" in stages:
        print(
            f"专项资料处理 · {ensure_evidence(admin, users, evidence, args.document_limit)}",
            flush=True,
        )
    if "questions" in stages:
        results = ensure_questions(users)
        print(f"问答检查 · {results}", flush=True)
        if "needs review" in results.values():
            return 1
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (SeedError, OSError, ValueError) as exc:
        print(f"准备未完成 · {exc}", flush=True)
        raise SystemExit(1)
