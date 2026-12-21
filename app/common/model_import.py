"""Import one trusted local GGUF. Never accept a URL, path or Modelfile."""
import re
from urllib.parse import urlsplit

import httpx

from app.common.model_config import get_local_model_settings, _native_base_url
from app.common.model_policy import ModelServiceError, PolicyConflict, installed_models, preserve_selection, _read, _initial


def import_name(value: str) -> str:
    if (not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", value)
            or value == "auto" or "cloud" in value):
        raise ValueError("名称请用 1 至 64 位小写字母、数字、短横线或下划线，以字母或数字开头，避开 auto 和 cloud。")
    return value + ":latest"


def check_name(target: str, names) -> None:
    for entry in names:
        name = entry.lower().removeprefix("registry.ollama.ai/").removeprefix("library/")
        if name == target or name + ":latest" == target:
            raise PolicyConflict("模型名称已存在或已在使用，请换一个名称。")


def check_size(size: int, limit: int) -> None:
    if not 0 < size <= limit * 1_000_000_000:
        raise ValueError(f"请选择非空文件，大小不能超过已保存的单模型上限 {limit} GB。")


def local_service() -> str:
    base = _native_base_url(get_local_model_settings(model_name="").base_url)
    url = urlsplit(base)
    if (url.scheme not in {"http", "https"} or url.username or url.query or url.fragment or url.path
            or url.hostname not in {"127.0.0.1", "ollama", "host.docker.internal"}):
        raise ModelServiceError("仅支持导入到本机 Ollama，请检查本地模型服务地址。")
    return base


def preflight(target: str, size: int, *, registering=False):
    base = local_service()
    # Include hidden, non-chat and stale enabled names in the collision check.
    tags = httpx.get(f"{base}/api/tags", timeout=5, trust_env=False)
    tags.raise_for_status()
    check_name(target, [item["name"] for item in tags.json()["models"]])
    installed = installed_models()
    policy = _read() or _initial(installed)
    check_name(target, policy.enabled)
    check_size(size, policy.max_gb)
    if registering:
        return preserve_selection(installed)
    return policy


def store_weights(stream, size: int, digest: str) -> None:
    """Only the computed checksum crosses into the registry as an identifier."""
    url = f"{local_service()}/api/blobs/sha256:{digest}"
    with httpx.Client(trust_env=False, timeout=900) as client:
        status = client.head(url)
        if status.status_code == 200:
            return
        if status.status_code != 404:
            status.raise_for_status()
        response = client.post(url, content=iter(lambda: stream.read(1024 * 1024), b""),
                               headers={"Content-Length": str(size), "Content-Type": "application/octet-stream"})
        response.raise_for_status()


def create_local(target: str, digest: str) -> int:
    # 'files' only. A 'from' reference could cause a pull from a registry.
    result = httpx.post(f"{local_service()}/api/create", trust_env=False, timeout=900,
                        json={"model": target, "files": {"model.gguf": "sha256:" + digest}, "stream": False})
    if result.status_code == 400:
        raise ValueError("本机无法识别此 GGUF，请核对模型架构、量化格式和文件完整性。")
    result.raise_for_status()
    if result.json().get("status") != "success":
        raise ModelServiceError("导入结果尚未确认，请返回管理并重新读取模型列表。")
    size = installed_models().get(target)
    if not size:
        raise ModelServiceError("本机未识别到可用的对话模型，请核对模型类型与服务版本。")
    return size
