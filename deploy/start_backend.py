"""Load the configured local Ollama model before accepting the first API request."""

import json
import os
import sys
import time
from http.client import HTTPConnection


def preload():
    if os.getenv("LOCAL_MODEL_PRELOAD", "true").lower() not in {"1", "true", "yes", "on"}:
        return
    # Restrict the empty request to the bundled service, with no proxy or redirects.
    if os.getenv("LOCAL_MODEL_BASE_URL") != "http://ollama:11434/v1":
        return
    from app.common.model_config import get_local_model_settings, resolve_keep_alive

    policy = resolve_keep_alive()
    if not policy.seconds:
        return
    model = get_local_model_settings().model_name
    if not model:
        print("[startup] No local model installed; skipping preload", flush=True)
        return
    started = time.monotonic()
    connection = HTTPConnection("ollama", 11434, timeout=75)
    try:
        body = json.dumps({"model": model, "prompt": "", "stream": False,
                           "keep_alive": policy.wire}).encode()
        connection.request("POST", "/api/generate", body, {"Content-Type": "application/json"})
        response = connection.getresponse()
        if response.status != 200 or json.loads(response.read(65536)).get("done") is not True:
            raise RuntimeError("local model preload incomplete")
        print(f"[startup] Local model ready in {time.monotonic() - started:.2f}s", flush=True)
    finally:
        connection.close()


if __name__ == "__main__":
    try:
        preload()
    except Exception as exc:
        # Document management and administration remain available without AI.
        print(f"[startup] Local model preload unavailable ({type(exc).__name__})", flush=True)
    os.execv(sys.executable, [sys.executable, "-m", "uvicorn", "app.main:app",
                              "--host", "0.0.0.0", "--port", "8001"])
