"""One local chat catalog and one versioned allowlist shared by API and workers."""
from __future__ import annotations

import os
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

import httpx
from filelock import FileLock
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.common.model_config import _native_base_url, get_local_model_settings

_GB = 1_000_000_000
_UNAVAILABLE = "该模型未启用、已卸载或超过大小上限，请重新选择模型。"


class PolicyConflict(ValueError):
    pass


class ModelServiceError(ValueError):
    pass


class Policy(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: str = Field(max_length=64)
    enabled: list[str] = Field(max_length=512)
    default: str
    fast: str
    deep: str
    max_gb: int = Field(ge=1, le=512)


def _local(entry: dict) -> bool:
    return not (entry.get("remote_model") or entry.get("remote_host"))


@lru_cache(maxsize=256)
def _chat_capable(base: str, name: str, digest: str) -> bool:
    # A locally named alias may still be a remote or embedding model. Cache the
    # capability check only for an immutable manifest, never the installed list.
    response = httpx.post(f"{base}/api/show", json={"model": name},
                          timeout=5, trust_env=False)
    if response.status_code == 404:
        return False
    response.raise_for_status()
    info = response.json()
    return _local(info) and "completion" in (info.get("capabilities") or [])


def installed_models() -> dict[str, int]:
    base = _native_base_url(get_local_model_settings(model_name="").base_url)
    try:
        response = httpx.get(f"{base}/api/tags", timeout=3, trust_env=False)
        response.raise_for_status()
        result = {}
        for item in response.json()["models"]:
            name, size, digest = item["name"], item["size"], item.get("digest")
            if (not name or name == "auto" or "cloud" in name.lower() or not _local(item)
                    or not digest or type(size) is not int or size <= 0):
                continue
            if _chat_capable(base, name, digest):
                result[name] = size
        return result
    except (httpx.HTTPError, KeyError, AttributeError, TypeError, ValueError) as exc:
        raise ModelServiceError("本地模型服务暂不可用，请稍后重试。") from exc


def _file() -> Path:
    return Path(os.getenv("DATA_DIR", "./data")) / ".model-policy" / "current.json"


def _read() -> Policy | None:
    try:
        data = _file().read_bytes()
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise ModelServiceError("模型设置暂时无法读取，请联系管理员。") from exc
    try:
        return Policy.model_validate_json(data)
    except ValidationError:
        # Don't re-enable the deployment default on corruption. An administrator
        # can still replace the broken revision through the normal editor.
        return Policy(revision=sha256(data).hexdigest(), enabled=[], default="", fast="", deep="", max_gb=16)


def _configured() -> str:
    return (os.getenv("LOCAL_MODEL_NAME") or "").strip() or (os.getenv("OLLAMA_MODEL") or "").strip()


def _initial(installed: dict[str, int]) -> Policy:
    name = _configured() or next(iter(installed), "")
    if name not in installed and f"{name}:latest" in installed:
        name = f"{name}:latest"
    size = installed.get(name, 0)
    limit = min(512, max(16, (size + _GB - 1) // _GB))
    return Policy(revision="", enabled=[name] if name else [], default=name,
                  fast=name, deep=name, max_gb=limit)


def _allowed(policy: Policy, installed: dict[str, int]) -> list[str]:
    return [n for n in policy.enabled if 0 < installed.get(n, 0) <= policy.max_gb * _GB]


def catalog(installed: dict[str, int], admin: bool, policy: Policy | None = None) -> dict:
    policy = policy or _read() or _initial(installed)
    enabled = _allowed(policy, installed)
    visible = policy.model_dump()
    visible["enabled"] = enabled
    for field in ("default", "fast", "deep"):
        if visible[field] not in enabled:
            visible[field] = ""
    return {
        "admin": admin,
        "models": [{"name": n, "size_bytes": size} for n, size in sorted(installed.items())
                   if admin or n in enabled],
        "policy": visible,
    }


def save(edit: Policy, installed: dict[str, int]) -> Policy:
    if len(set(edit.enabled)) != len(edit.enabled):
        raise ValueError("请勿重复启用同一个模型。")
    if not {edit.default, edit.fast, edit.deep} <= set(edit.enabled):
        raise ValueError("默认、日常问答和深入分析都需要选择已启用的模型。")
    if _allowed(edit, installed) != edit.enabled:
        raise ValueError(_UNAVAILABLE)
    return _persist(edit)


def preserve_selection(installed: dict[str, int]) -> Policy:
    """Freeze implicit discovery before Ollama changes listing order on create."""
    policy = _read()
    if policy is not None:
        return policy
    initial = _initial(installed)
    if _configured():
        return initial
    return _persist(initial)


def _persist(edit: Policy) -> Policy:
    target = _file()
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with FileLock(str(target.with_suffix(".lock")), timeout=3):
            current = _read()
            if edit.revision != (current.revision if current else ""):
                raise PolicyConflict("其他管理员已更改模型设置，请重新读取后再保存。")
            saved = edit.model_copy(update={"revision": uuid4().hex})
            temp = target.with_suffix(".tmp")
            with temp.open("w", encoding="utf-8") as stream:
                stream.write(saved.model_dump_json())
                stream.flush()
                os.fsync(stream.fileno())
            temp.replace(target)
            return saved
    except OSError as exc:
        raise ModelServiceError("模型设置未保存，请稍后重试。") from exc


def choose(policy: Policy, choice: str, deep: bool, installed: dict[str, int]) -> str:
    name = policy.default if not choice else choice
    if choice == "auto":
        name = policy.deep if deep else policy.fast
    if name not in _allowed(policy, installed):
        raise ValueError(_UNAVAILABLE)
    return name


def resolve_model(choice: str, deep: bool) -> str:
    policy = _read()
    if not choice and policy is None:
        # Legacy explicitly configured OpenAI-compatible deployments have no
        # Ollama catalog. Don't require discovery for their default path.
        name = _configured()
        if name and "cloud" not in name.lower():
            return name
    installed = installed_models()
    return choose(policy or _initial(installed), choice, deep, installed)


def configured_default() -> str:
    policy = _read()
    if policy is None:
        return ""
    if not policy.default:
        raise ModelServiceError("模型设置失效，请联系管理员重新设置。")
    return policy.default


def validate_model(name: str) -> None:
    """Reject a queued choice revoked after dispatch, and recheck the installed size."""
    policy = _read()
    if policy is not None:
        if name not in policy.enabled:
            raise ValueError(_UNAVAILABLE)
        # A tag can be replaced with larger weights while a request waits.
        choose(policy, name, False, installed_models())
