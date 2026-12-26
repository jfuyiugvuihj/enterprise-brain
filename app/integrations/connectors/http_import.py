"""Import only a subset of local descriptions, never execute extensions."""

import json
import re

import yaml

from .http_transport import TransportError, validate_operation


def parse_spec(text, *, report=False):
    if len(text.encode()) > 262144:
        raise ValueError("接口说明不能超过 256 KB。")
    try:
        if text.strip().startswith("{"):
            doc = json.loads(text)
        else:
            for event in yaml.parse(text, Loader=yaml.SafeLoader):
                if getattr(event, "anchor", None) or getattr(event, "tag", None):
                    raise ValueError
            doc = yaml.safe_load(text)

        def check(x, d=0):
            if d > 22:
                raise ValueError
            if isinstance(x, dict):
                for k, v in x.items():
                    if not isinstance(k, str) or re.search(
                        r"password|authorization|api[_-]?key|secret|cookie|^script$|token|callbacks|webhooks",
                        k,
                        re.I,
                    ):
                        raise ValueError
                    if k == "$ref" and not str(v).startswith("#/components/schemas/"):
                        raise ValueError
                    check(v, d + 1)
            elif isinstance(x, list):
                for v in x:
                    check(v, d + 1)
            elif isinstance(x, str) and re.search(
                r"Bearer\s|-----BEGIN|https?://[^/]*@", x, re.I
            ):
                raise ValueError

        check(doc)

        remaining = 4000

        def leaves(s, path, required=True, depth=0):
            nonlocal remaining
            remaining -= 1
            if depth > 10 or remaining < 0:
                raise ValueError
            if "$ref" in s:
                return leaves(
                    doc["components"]["schemas"][s["$ref"].split("/")[-1]],
                    path,
                    required,
                    depth + 1,
                )
            if set(s) & {"anyOf", "oneOf", "allOf", "not", "additionalProperties"}:
                raise ValueError
            if "items" in s:
                return leaves(s["items"], path + "[]", required, depth + 1)
            if "properties" in s:
                return [
                    f
                    for k, v in s["properties"].items()
                    for f in leaves(
                        v, path + "." + k, k in s.get("required", []), depth + 1
                    )
                ]
            kind = s.get("type", "string")
            if kind not in ("integer", "number", "string", "boolean"):
                raise ValueError
            return [dict(to=path, type=kind, required=required)]

        def schema(x):
            if isinstance(x, dict):
                return {"properties": {k: schema(v) for k, v in x.items()}}
            if isinstance(x, list):
                return {"items": schema(x[0])}
            return {
                "type": "string"
                if isinstance(x, str)
                else "boolean"
                if isinstance(x, bool)
                else "number"
            }

        result = []
        issues = []
        gaps = []

        def add(method, path, label, ins, outs):
            op = dict(
                method=method.upper(),
                path=path,
                name=label,
                write=method.lower() != "get",
                inputs=ins,
                outputs=[
                    {"from": r["to"], "as": r["to"].split(".")[-1], "type": r["type"]}
                    for r in outs
                ],
            )
            validate_operation(op)
            result.append(op)

        if "openapi" in doc:
            if not str(doc["openapi"]).startswith(("3.0.", "3.1.")):
                raise ValueError
            for path, methods in doc["paths"].items():
                for method, o in methods.items():
                    if method == "parameters":
                        continue
                    if len(result) + len(issues) >= 60:
                        raise ValueError
                    try:
                        if method.lower() not in ("get", "post", "put", "patch"):
                            raise ValueError
                        if report:
                            schemes = doc.get("components", {}).get("securitySchemes", {})
                            security = o.get("security", doc.get("security", []))
                            for option in security:
                                for name in option:
                                    auth = schemes.get(name, {})
                                    if not (auth.get("type") == "apiKey" and auth.get("in") == "header"
                                            or auth.get("type") == "http" and auth.get("scheme") == "bearer"
                                            or auth.get("type") == "mutualTLS"):
                                        raise ValueError
                        ins = []
                        for p in methods.get("parameters", []) + o.get("parameters", []):
                            loc = {"header": "headers", "query": "query", "path": "path"}[
                                p["in"]
                            ]
                            ins += leaves(
                                p["schema"], loc + "." + p["name"], p.get("required", False)
                            )
                        if "requestBody" in o:
                            ins += leaves(
                                o["requestBody"]["content"]["application/json"]["schema"],
                                "body",
                            )
                        response = next(
                            v for k, v in o["responses"].items() if str(k).startswith("2")
                        )
                        add(
                            method,
                            path,
                            o.get("summary", "新操作"),
                            ins,
                            leaves(
                                response["content"]["application/json"]["schema"], "body"
                            ),
                        )
                    except (ValueError, TypeError, KeyError, IndexError, StopIteration, AttributeError, TransportError):
                        if not report:
                            raise
                        gaps.append(len(result)+len(issues)+1)
                        issues.append(f"第 {len(result)+len(issues)+1} 项需要补充资料。请管理员核对认证、请求方式及 JSON 返回格式。")
        else:
            add(
                doc["method"],
                doc["path"],
                "从样例创建",
                leaves(schema(doc.get("request", {})), "body"),
                leaves(schema(doc["response"]), "body"),
            )
        if report and 1 <= len(result) + len(issues) <= 60:
            return {"operations": result, "issues": issues, "gaps": gaps}
        if not 1 <= len(result) <= 60:
            raise ValueError
        return result
    except Exception:
        raise ValueError(
            "请上传不含密钥的本地 OpenAPI 3 JSON、YAML 或请求响应样例，检查引用和请求方式。"
        ) from None
