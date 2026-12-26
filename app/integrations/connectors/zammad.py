"""Zammad customer questions in, agent-only notes out. No generic HTTP interface."""
from dataclasses import dataclass
from ipaddress import IPv4Address, IPv4Network
import json
import os
from pathlib import Path
import re
from urllib.parse import urlsplit

import requests


class Unavailable(RuntimeError):
    """Never surface remote payloads, credentials or ticket details."""


def _require(ok):
    if not ok:
        raise Unavailable("请核对工单范围、最新来信和内部备注。")


def _id(value):
    _require(type(value) is int and 0 < value < 2**63)
    return value


@dataclass(frozen=True)
class Spec:
    key: str
    name: str
    department: str
    origin: str
    group_id: int
    agent_id: int
    revision: int = 0
    app_id: str = ""

    def __post_init__(self):
        _require(isinstance(self.key, str) and re.fullmatch("[a-z][a-z0-9_-]{0,47}", self.key))
        for label in (self.name, self.department):
            _require(isinstance(label, str) and label.strip() == label and label.isprintable()
                     and 0 < len(label) <= 100)
        for value in (self.group_id, self.agent_id):
            _id(value)
        _require(isinstance(self.origin, str) and re.fullmatch(r"https://[0-9.]+(?::[0-9]{1,5})?", self.origin))
        url = urlsplit(self.origin)
        _require(url.port != 0 and any(IPv4Address(url.hostname) in IPv4Network(net)
                                       for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))


def configured():
    from app.integrations.connections.store import live
    from app.integrations.connections.legacy import filtered
    result=filtered(legacy(),"ticket")
    for row in live(["ticket"]):
        c=row["config"]
        g=row["resource"]
        key=row["binding_id"]
        _require(key not in result)
        result[key]=Spec(key,c["name"],c["department"],c["target"],int(g["id"]),g["agent_id"],row["revision"],c["app_id"])
    return result


def legacy():
    path = os.getenv("EB_ZAMMAD_CONFIG")
    if not path:
        return {}
    items = json.loads(Path(path).read_text("utf-8-sig"))
    _require(isinstance(items, list))
    result = {}
    targets = set()
    for item in items:
        spec = Spec(**item)
        target = spec.origin, spec.group_id
        _require(spec.key not in result and target not in targets)
        result[spec.key] = spec
        targets.add(target)
    return result


def _request(spec, path, payload=None):
    _require(configured().get(spec.key) == spec)
    if spec.revision:
        from app.integrations.connections.store import get_secret, success
        from app.integrations.connections.targets import trust
        token=get_secret(spec.key,spec.revision)
        result=exchange(spec.origin,path,token,trust("ticket",spec.origin),payload)
        success(spec.key,spec.revision)
        return result
    secret = Path(os.environ["EB_ZAMMAD_CONFIG"]).with_name(spec.key + ".token")
    ca = secret.with_suffix(".crt")
    try:
        token = secret.read_text("ascii").rstrip("\r\n")
    except OSError:
        raise Unavailable("工单凭据不可用。") from None
    return exchange(spec.origin,path,token,str(ca) if ca.exists() else True,payload)


def exchange(origin,path,token,ca,payload=None):
    try:
        _require(token and token.isprintable() and not any(c.isspace() for c in token))
        with requests.Session() as client:
            client.trust_env = False
            with client.request(
                "POST" if payload else "GET", origin + "/api/v1/" + path,
                headers={"Authorization": "Token token=" + token, "Accept-Encoding": "identity"},
                verify=ca, json=payload,
                allow_redirects=False, stream=True, timeout=(3, 10),
            ) as response:
                _require(response.status_code == (201 if payload else 200))
                data = bytearray()
                for part in response.iter_content(65536):
                    _require(len(data) + len(part) <= 4 * 1024 * 1024)
                    data.extend(part)
                return json.loads(data)
    except (ValueError, OSError, requests.RequestException):
        raise Unavailable("工单系统暂不可用，请先核对原工单。") from None


def _snapshot(spec, ticket_id):
    _id(ticket_id)
    me = _request(spec, "users/me")
    _require(_id(me["id"]) == spec.agent_id)
    ticket = _request(spec, f"tickets/{ticket_id}")
    _require(_id(ticket["id"]) == ticket_id and _id(ticket["group_id"]) == spec.group_id)
    customer = _id(ticket["customer_id"])
    _require(customer != spec.agent_id)
    rows = _request(spec, f"ticket_articles/by_ticket/{ticket_id}")
    _require(isinstance(rows, list) and rows)
    for row in rows:
        _require(_id(row["ticket_id"]) == ticket_id)
    rows.sort(key=lambda row: _id(row["id"]))
    _require(len({row["id"] for row in rows}) == len(rows))
    return customer, rows


def _question(customer, row):
    # Internal notes, system notifications, staff replies and proxy entries
    # must never initiate a new request. Do not read HTML or attachments.
    _require(row["sender"] == "Customer" and row["internal"] is False
             and _id(row["created_by_id"]) == customer
             and row.get("origin_by_id") in (None, customer)
             and row["content_type"] == "text/plain")
    body = row["body"]
    _require(isinstance(body, str) and 0 < len(body.strip()) <= 4000)
    return {"question": body.strip(), "article_id": row["id"]}


def fetch(spec, ticket_id: int):
    customer, rows = _snapshot(spec, ticket_id)
    return _question(customer, rows[-1])


def _verify_note(spec, row, ticket_id, subject):
    _require(_id(row["ticket_id"]) == ticket_id and row["internal"] is True
             and row["sender"] == "Agent" and row["type"] == "note"
             and _id(row["created_by_id"]) == spec.agent_id and row["subject"] == subject)
    return _id(row["id"])


def deliver(spec, ticket_id: int, article_id: int, suggestion: str, reference: str):
    _id(article_id)
    for value in (suggestion, reference):
        _require(isinstance(value, str) and 0 < len(value.strip()) <= 12000)
    customer, rows = _snapshot(spec, ticket_id)
    subject = f"企业智脑内部建议 · 来信 {article_id}"
    for row in rows:
        if row.get("created_by_id") == spec.agent_id and row.get("subject") == subject:
            note_id = _verify_note(spec, row, ticket_id, subject)
            return {"status": "already_written", "article_id": note_id}
    _require(_question(customer, rows[-1])["article_id"] == article_id)
    payload = {
        "ticket_id": ticket_id, "type": "note", "internal": True, "subject": subject,
        "content_type": "text/plain", "body": suggestion.strip() + "\n\n依据：" + reference.strip(),
    }
    # Exclusive, durable claim across API and scheduler. A timeout or crash
    # leaves the claim intact. Reconcile by reading the note, never repost.
    directory = Path(os.getenv("EB_ZAMMAD_CLAIMS", "/var/lib/brain-zammad"))
    claim = directory / f"{spec.key}-{ticket_id}-{article_id}"
    try:
        with claim.open("xb") as file:
            file.write(b"claimed\n")
            file.flush()
            os.fsync(file.fileno())
    except OSError:
        raise Unavailable("写入结果待核对，请先查看原工单，勿重复提交。") from None
    result = _request(spec, "ticket_articles", payload)
    note_id = _verify_note(spec, result, ticket_id, subject)
    return {"status": "written", "article_id": note_id}
