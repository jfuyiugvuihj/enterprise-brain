"""Bounded, read-only probes for the administrator's current machine."""
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import shutil
import subprocess
import time


def activity_bounds(days, now):
    # Use the same civil days as the service, even when the UTC date differs.
    local = now.astimezone(timezone(timedelta(hours=8)))
    midnight = local.replace(hour=0, minute=0, second=0, microsecond=0)
    return midnight - timedelta(days=days - 1), local


def _cpu_times():
    if os.name == 'nt':
        import ctypes
        idle, kernel, user = (ctypes.c_ulonglong() for _ in range(3))
        if not ctypes.windll.kernel32.GetSystemTimes(*map(ctypes.byref, (idle, kernel, user))):
            raise OSError()
        return idle.value, kernel.value + user.value
    values = list(map(int, Path('/proc/stat').read_text().splitlines()[0].split()[1:9]))
    return values[3] + values[4], sum(values)


def _cpu_percent():
    idle, total = _cpu_times()
    time.sleep(0.15)
    after_idle, after_total = _cpu_times()
    if after_total > total:
        return round(100 * (1 - (after_idle - idle) / (after_total - total)), 1)


def _memory_percent():
    if os.name == 'nt':
        import ctypes
        data = (ctypes.c_uint32 * 16)()
        data[0] = ctypes.sizeof(data)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(data)):
            raise OSError()
        return data[1]
    memory = {line.split(':')[0]: int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines()}
    return round(100 * (1 - memory['MemAvailable'] / memory['MemTotal']), 1)


def _gpu_percent():
    if not shutil.which('nvidia-smi'):
        return None
    output = subprocess.check_output(
        ['nvidia-smi', '--query-gpu=memory.used,memory.total', '--format=csv,noheader,nounits'],
        timeout=2, stderr=subprocess.DEVNULL, text=True,
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
    )
    rows = [list(map(int, line.split(','))) for line in output.splitlines()]
    if rows:
        return round(100 * sum(i[0] for i in rows) / sum(i[1] for i in rows), 1)


def runtime_overview():
    from app.common.monitoring import _probe_ollama, _probe_postgres
    from app.common.reliable_queue import connect_reliable_queue
    from redis import Redis

    model = _probe_ollama()
    services = {
        'model': 'missing' if False in (model.get('model_present'), model.get('embedding_model_present'))
                 else model.get('status'),
        'database': _probe_postgres().get('status'),
        'queue': 'not_configured',
        'processing': None,
        'waiting': None,
    }
    if os.getenv('REDIS_URL'):
        try:
            queue = connect_reliable_queue(redis_factory=lambda url: Redis.from_url(
                url, socket_connect_timeout=1, socket_timeout=1))
            stats = queue.stats()
            services.update(queue='full' if stats['saturated'] else 'ok',
                            waiting=stats['queue_length'], processing=stats['processing'])
        except Exception:
            services['queue'] = 'unavailable'
    devices = {}
    data = Path(os.getenv('DATA_DIR', './data'))
    try:
        with os.scandir(data):
            services['files'] = 'ok'
        usage = shutil.disk_usage(data)
        devices['disk'] = round(100 * usage.used / usage.total, 1)
    except OSError:
        services['files'] = 'unavailable'
    for key, measure in [('cpu', _cpu_percent), ('memory', _memory_percent), ('gpu', _gpu_percent)]:
        try:
            devices[key] = measure()
        except (OSError, ValueError, IndexError, KeyError, ArithmeticError, subprocess.SubprocessError):
            devices[key] = None
    return {'services': services, 'devices': devices, 'at': datetime.now(timezone.utc).isoformat()}
