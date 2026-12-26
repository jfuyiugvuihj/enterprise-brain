"""One request-local model choice and one bounded device queue for all workers."""
from contextlib import contextmanager, ExitStack
from contextvars import ContextVar
import math
import os
from pathlib import Path
from time import monotonic

from app.common.model_budget import LocalModelBudget, ModelBudgetExhausted
from app.storage.persistence import _AdvisoryFileLock, PersistenceWriteError


_selected = ContextVar("selected_chat_model", default="")


def selected_model() -> str:
    return _selected.get()


@contextmanager
def using_model(name: str):
    """Scope a resolved model to a turn without mutating shared graph clients."""
    token = _selected.set(name.strip())
    try:
        yield
    finally:
        _selected.reset(token)


class _DeviceSlot(ExitStack):
    wait_ms: int

    def release(self) -> None:
        self.close()


def acquire_slot(budget: LocalModelBudget, wait_seconds: float | None = None):
    """Spend a single wait budget on the process semaphore and the shared device.

    Compose mounts the same local DATA_DIR in the API, scheduler and workers.
    The OS also releases the advisory lock if a worker exits during generation.
    """
    directory = os.getenv("DATA_DIR", "").strip()
    if not directory:
        return budget.acquire(wait_seconds=wait_seconds)

    wait = budget.default_wait_seconds if wait_seconds is None else wait_seconds
    wait = max(0.0, wait) if math.isfinite(wait) else 0.0
    started = monotonic()
    slot = _DeviceSlot()
    try:
        slot.enter_context(budget.acquire(wait_seconds=wait))
        remaining = max(0.0, wait - (monotonic() - started))
        lock = _AdvisoryFileLock(Path(directory) / ".inference.lock", timeout=remaining)
        slot.enter_context(lock)
    except PersistenceWriteError as exc:
        slot.release()
        raise ModelBudgetExhausted(int((monotonic() - started) * 1000)) from exc
    except BaseException:
        slot.release()
        raise
    slot.wait_ms = int((monotonic() - started) * 1000)
    return slot
