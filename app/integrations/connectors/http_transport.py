"""Private HTTPS only. Resolve once per call, pin the socket and keep SNI."""

import base64
import hashlib
import hmac
import secrets
import threading
from collections import OrderedDict

import ipaddress
import json
import os
import re
import socket
import time
from urllib.parse import quote, urlencode, urlsplit

import urllib3


# Process-local, bounded cache. Credential fingerprints are keyed with a
# process-local secret and never exposed to callers or logs.
_token_salt = secrets.token_bytes(32)
_tokens = OrderedDict()
_token_lock = threading.Lock()


def _token_key(target, credential):
    certificates = {}
    for name in ("ca", "cert", "key_file"):
        if target.get(name):
            with open(target[name], "rb") as stream:
                certificates[name] = hashlib.sha256(stream.read()).hexdigest()
    identity = json.dumps(
        [target, credential, certificates], sort_keys=True, default=str
    ).encode()
    return hmac.new(_token_salt, identity, hashlib.sha256).digest()


def _access_token(cache_key, fetch):
    with _token_lock:
        now = time.monotonic()
        entry = _tokens.get(cache_key)
        if entry and entry[1] > now:
            _tokens.move_to_end(cache_key)
            return entry[0]
        _tokens.pop(cache_key, None)
        started = time.monotonic()
        response = fetch()
        token = response.get("access_token")
        if not isinstance(token, str) or not token or re.search(r"[\r\n]", token):
            raise TransportError("对方没有返回有效的访问令牌。")
        if str(response.get("token_type", "bearer")).lower() != "bearer":
            raise TransportError("对方返回的令牌类型不支持。")
        try:
            ttl = min(float(response.get("expires_in", 0)), 60.0)
        except (TypeError, ValueError, OverflowError):
            ttl = 0
        # Do not cache tokens without a usable expiry.
        deadline = started + ttl - min(5.0, ttl * 0.1)
        if ttl > 0 and deadline > time.monotonic():
            _tokens[cache_key] = (token, deadline)
            while len(_tokens) > 256:
                _tokens.popitem(last=False)
        return token


def _invalidate_token(cache_key, token):
    with _token_lock:
        entry = _tokens.get(cache_key)
        if entry and entry[0] == token:
            _tokens.pop(cache_key, None)


class TransportError(ValueError):
    def __init__(self, message="无法连接，请检查网络、证书及账号。", status=502):
        super().__init__(message)
        self.status = status


def endpoint(origin):
    try:
        u = urlsplit(origin)
        port = u.port or 443
        if not re.fullmatch(
            r"https://[a-zA-Z0-9.-]+(?::[1-9]\d{0,4})?/?", origin
        ) or str(port) not in os.getenv("EB_HTTP_PORTS", "443").split(","):
            raise ValueError
        ranges = [
            ipaddress.ip_network(c.strip())
            for c in os.getenv(
                "EB_HTTP_NETWORKS", "10.0.0.0/8,172.16.0.0/12,192.168.0.0/16"
            ).split(",")
        ]
        ips = {
            ipaddress.ip_address(a[4][0])
            for a in socket.getaddrinfo(u.hostname, port, type=socket.SOCK_STREAM)
        }
        if not ips or any(
            not any(i in r for r in ranges)
            or not any(
                i in ipaddress.ip_network(c)
                for c in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
            )
            for i in ips
        ):
            raise ValueError
        return u, str(min(ips)), port
    except Exception:
        raise TransportError("请选择部署允许的内网 HTTPS 地址和端口。", 403) from None


def validate_origin(origin):
    return "https://" + endpoint(origin)[0].netloc


def validate_operation(op):
    if op.get("method") not in ("GET", "POST", "PUT", "PATCH") or op.get(
        "format", "json"
    ) not in ("json", "form"):
        raise TransportError("请求方式或格式不支持。", 422)
    for p in [op.get("path")] + ([op["verify_path"]] if op.get("verify_path") else []):
        if (
            not p
            or not re.fullmatch(r"/(?:[\w.~/-]|\{\w+\}){1,255}", p)
            or "//" in p
            or set(p.split("/")) & {".", ".."}
        ):
            raise TransportError("请填写固定的接口路径。", 422)


def header(name):
    if not re.fullmatch(r"(?i)(?:X-[a-z0-9-]+|Idempotency-Key)", name) or re.search(
        "(?i)forward|original|rewrite|override|real-ip", name
    ):
        raise TransportError("请求头未获允许。", 422)
    return name


def execute(target, secret, operation, fields, key="", verify=False):
    validate_operation(operation)
    u, ip, port = endpoint(target["origin"])
    path = operation.get("verify_path") if verify else operation["path"]
    if verify and (not path or not key):
        raise TransportError("缺少查证资料。", 422)

    def replace(m):
        value = str(fields.get("path", {}).get(m[1], ""))
        if not re.fullmatch(r"[\w.-]{1,120}", value) or value in (".", ".."):
            raise TransportError("单号或路径参数无效。", 422)
        return quote(value, safe="")

    path = re.sub(r"\{(\w+)\}", replace, path)
    if fields.get("query"):
        path += "?" + urlencode(fields["query"], doseq=True)
    headers = {
        "Host": u.netloc,
        "Accept": "application/json",
        "Accept-Encoding": "identity",
    }
    try:
        with urllib3.HTTPSConnectionPool(
            ip,
            port,
            server_hostname=u.hostname,
            assert_hostname=u.hostname,
            cert_reqs="CERT_REQUIRED",
            ca_certs=target.get("ca") or None,
            cert_file=target.get("cert") or None,
            key_file=target.get("key_file") or None,
            timeout=urllib3.Timeout(connect=3, read=6, total=10),
        ) as pool:

            def send(method, route, data=None, form=False, attempt=0):
                h = headers.copy()
                body = None
                if data is not None:
                    h["Content-Type"] = (
                        "application/x-www-form-urlencoded"
                        if form
                        else "application/json"
                    )
                    body = (
                        urlencode(data) if form else json.dumps(data, allow_nan=False)
                    ).encode()
                    if len(body) > 65536:
                        raise TransportError("发送内容过大。", 413)
                r = pool.urlopen(
                    method,
                    route,
                    body=body,
                    headers=h,
                    retries=False,
                    redirect=False,
                    preload_content=False,
                )
                try:
                    if r.status in (401, 403):
                        raise TransportError(
                            "对方拒绝访问，请更新登录授权和读取权限。", 403
                        )
                    if r.status == 429:
                        delay = r.headers.get("Retry-After", "1")
                        if (
                            method == "GET"
                            and attempt < 2
                            and delay.isdigit()
                            and int(delay) <= 3
                        ):
                            r.close()
                            time.sleep(max(1, int(delay)))
                            return send(method, route, data, form, attempt + 1)
                        raise TransportError("对方请求过多，请稍后再试。", 429)
                    if r.status == 202:
                        raise TransportError("对方已受理，请稍后查证。", 409)
                    if (
                        not 200 <= r.status < 300
                        or r.headers.get("Content-Encoding", "identity") != "identity"
                    ):
                        raise TransportError("对方没有返回成功结果，请核对单据和接口。")
                    raw = r.read(65537, decode_content=False)
                    if len(raw) > 65536:
                        raise TransportError("响应过大，请缩小查询范围。", 413)
                    x = json.loads(raw)
                    if isinstance(x, list):
                        return {"items": x}
                    if type(x) is int and 0 < x < 2**63:
                        return {"value": x}
                    if not isinstance(x, dict):
                        raise TransportError("对方返回格式有变化，请重新选择字段。")
                    return x
                finally:
                    r.close()

            auth = target.get("auth", "bearer")
            if auth == "oauth2":
                token = target["token_path"]
                validate_operation({"method": "POST", "path": token})
                cache_key = _token_key(target, secret)
                secret = _access_token(
                    cache_key,
                    lambda: send(
                        "POST",
                        token,
                        dict(
                            grant_type="client_credentials",
                            client_id=target["client_id"],
                            client_secret=secret,
                        ),
                        True,
                    ),
                )
                auth = "bearer"
            if auth == "bearer":
                headers["Authorization"] = "Bearer " + secret
            elif auth == "basic":
                headers["Authorization"] = (
                    "Basic " + base64.b64encode(secret.encode()).decode()
                )
            elif auth == "api_key":
                key_name = target["header"]
                headers["DOLAPIKEY" if key_name == "DOLAPIKEY" else header(key_name)] = secret
            elif auth != "mtls":
                raise TransportError("请检查认证方式。", 422)
            for k, v in list(fields.get("headers", {}).items()) + (
                [(operation.get("idempotency_header") or "Idempotency-Key", key)]
                if key
                else []
            ):
                if k.lower() in {h.lower() for h in headers} or re.search(
                    r"[\r\n]", str(v)
                ):
                    raise TransportError("请求头重复或含非法字符。", 422)
                headers[header(k)] = str(v)
            try:
                result = send(
                    "GET" if verify else operation["method"],
                    path,
                    fields.get("body"),
                    operation.get("format") == "form",
                )
            except TransportError as exc:
                if target.get("auth") == "oauth2" and exc.status == 403:
                    _invalidate_token(cache_key, secret)
                # Never replay a potentially mutating request after rejection.
                raise
            if operation.get("success_path"):
                from .http_mapping import lookup

                if str(lookup({"body": result}, operation["success_path"])) != str(
                    operation["success_value"]
                ):
                    raise TransportError("对方未确认业务成功，请核对原单。", 409)
            return result
    except TransportError:
        raise
    except Exception:
        raise TransportError() from None
