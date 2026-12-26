"""Company-specific, synchronous intranet expense prechecks. No ERP or user data beyond body()."""
from decimal import Decimal, InvalidOperation
import hashlib
import hmac
from http.client import HTTPConnection, HTTPException
from ipaddress import IPv4Address, IPv4Network
import json
import os
from pathlib import Path
import re
import socket
import ssl
import time
from urllib.parse import urlsplit


_NETWORKS = tuple(map(IPv4Network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))
_CENT = Decimal("0.01")
_MANUAL = "本次未取得可核实的预审结果，请财务人工复核。"
_AUTH = "授权不可用，请管理员检查企业智脑的应用权限，财务请人工复核。"


def _private(address):
    ip = IPv4Address(address)
    if not any(ip in network for network in _NETWORKS):
        raise ValueError("仅能连接指定内网地址")
    return str(ip)


def settings(raw):
    """The single system parameter is replaced atomically. Never accept an inline secret."""
    config = json.loads(raw) if raw else {}
    if not isinstance(config, dict):
        raise ValueError("请检查公司配置")
    if config.get("enabled", False) is False:
        return None
    required = {"enabled", "url", "app_id", "secret_ref", "city_code", "currency", "trigger", "writeback"}
    if (config.get("enabled") is not True or set(config) != required
            or any(not isinstance(config[k], str) or not config[k].strip() for k in required - {"enabled"})
            or config["currency"] != "CNY" or config["trigger"] not in ("all", "submit", "line")
            or config["writeback"] not in ("sheet", "lines", "both")
            or not re.fullmatch(r"[A-Z0-9_]{1,48}", config["secret_ref"])
            or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", config["app_id"])):
        raise ValueError("请检查公司配置")
    # Restrict aliases to local names. A DNS answer is checked and pinned at connection time.
    match = re.fullmatch(
        r"https?://([a-zA-Z][a-zA-Z0-9-]{0,62}|[0-9.]+)(?::[0-9]{1,5})?/?", config["url"])
    if not match or urlsplit(config["url"]).port == 0:
        raise ValueError("请使用内网地址或内部服务别名")
    if match[1][0].isdigit():
        _private(match[1])
    return config


def group_totals(items):
    totals = {}
    for day, category, currency, value in items:
        key = (day, category, currency)
        previous = totals.get(key, Decimal(0))
        try:
            amount = Decimal(str(value))
            if previous is None or not amount.is_finite() or amount <= 0 or amount.quantize(_CENT) != amount:
                totals[key] = None
            else:
                totals[key] = (previous + amount).quantize(_CENT)
        except InvalidOperation:
            totals[key] = None
    return totals


def body(day, amount):
    return json.dumps({
        "expense_type": "市内交通费", "amount": format(amount, ".2f"), "currency": "CNY",
        "expense_date": day.isoformat(), "policy_mode": "effective_date",
    }, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _post(config, payload, path_url="/api/v1/open/approval/preview"):
    ref = config["secret_ref"]
    path = Path("/run/secrets") / ("brain_expense_" + ref)
    secret = path.read_bytes().strip() if path.exists() else os.getenv("BRAIN_EXPENSE_SECRET_" + ref, "").encode()
    if not secret:
        return 401, None
    app_id, ts = config["app_id"], str(int(time.time()))
    signature = hmac.new(secret, f"{app_id}.{ts}.".encode() + payload, hashlib.sha256).hexdigest()
    url = urlsplit(config["url"])
    port = url.port or (443 if url.scheme == "https" else 80)
    answers = socket.getaddrinfo(url.hostname, port, socket.AF_INET, socket.SOCK_STREAM)
    addresses = [_private(info[4][0]) for info in answers]
    if not addresses:
        raise OSError("没有内网地址")
    # Connect to the validated IP once, without proxy, redirect, retry or a second hostname lookup.
    conn = HTTPConnection(addresses[0], port, timeout=3)
    try:
        conn.connect()
        if url.scheme == "https":
            conn.sock = ssl.create_default_context().wrap_socket(conn.sock, server_hostname=url.hostname)
        conn.sock.settimeout(12)
        conn.request("POST", path_url, payload, headers={
            "Content-Type": "application/json", "Host": url.netloc, "X-Open-App-Id": app_id,
            "X-Open-Timestamp": ts, "X-Open-Signature": signature,
        })
        response = conn.getresponse()
        if response.status != 200:
            return response.status, None
        reply = response.read(65537)
        if len(reply) > 65536:
            raise ValueError("结果过长")
        return 200, json.loads(reply)
    finally:
        conn.close()


def describe(data, amount, day):
    """Keep only verified amounts, version information and a human review instruction."""
    if not isinstance(data, dict):
        return _MANUAL
    if data.get("standard") is None or data.get("manual_review") is True:
        reason = data.get("reason")
        if not isinstance(reason, str) or not reason.strip():
            reason = "未查到唯一适用的市内交通标准"
        return reason[:100] if "人工核对" in reason[:100] else f"{reason[:100]}，请财务人工复核。"
    versions = data.get("policy_versions")
    if (data.get("manual_review") is not False or not isinstance(versions, list)
            or data.get("expense_date") != day.isoformat() or data.get("policy_date_status") != "matched"
            or data.get("policy_mode") != "effective_date" or data.get("standard_source") != "auto_from_knowledge_base"
            or len(versions) != 1 or not isinstance(versions[0], dict)):
        return _MANUAL
    filename, version = versions[0].get("filename"), versions[0].get("version")
    if (not isinstance(filename, str) or not filename.strip() or type(version) is not int or version <= 0
            or data.get("currency") != "CNY"):
        return _MANUAL
    try:
        limit = Decimal(str(data["standard"]))
        extra = Decimal(str(data["excess_amount"]))
        if (not limit.is_finite() or limit <= 0 or limit.quantize(_CENT) != limit
                or Decimal(str(data["amount"])) != amount or extra != max(0, amount - limit)):
            return _MANUAL
    except (InvalidOperation, KeyError):
        return _MANUAL
    advice = "需部门负责人及财务复核" if extra else "金额未超限，仍须人工复核凭证和用途"
    return f"限额 {limit:.2f} 元，超出 {extra:.2f} 元。制度依据为《{filename[:120]}》第 {version} 版。{advice}。"


def preview(config, group, amount):
    day, category, currency = group
    if category != config["city_code"]:
        return "暂不支持此费用类别，请人工复核。"
    if currency != config["currency"]:
        return "暂不支持此币种，仅支持人民币，请人工复核。"
    if not day:
        return "缺少费用发生日期，请人工复核。"
    if amount is None or amount <= 0:
        return "存在金额异常的费用，请人工复核。"
    try:
        status, data = _post(config, body(day, amount))
        if status in (401, 403):
            return _AUTH
        return describe(data, amount, day) if status == 200 else _MANUAL
    except (OSError, ValueError, HTTPException, RecursionError):
        return _MANUAL
