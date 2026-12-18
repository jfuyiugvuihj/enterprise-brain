"""Monitor runtime dependencies without creating a second incident or inbox store."""
import json
import hashlib
import logging
import os
from datetime import datetime
from pathlib import Path

from app.common.runtime_overview import runtime_overview
from app.storage.persistence import JsonPersistenceAdapter, PersistenceWriteError

# A restart discards isolated glitches. Keep confirmed failures until alerts commits.
_first_failure: dict[str, str] = {}
_confirmed_outage: dict[str, str] = {}
_SERVICES = {
    'model': ('模型服务', '检查模型是否已启动，所需模型是否齐全。'),
    'database': ('数据库', '检查数据库连接和数据读取是否已恢复。'),
    'files': ('数据文件目录', '检查存放数据的目录是否存在，服务能否读取。'),
    'queue': ('任务队列', '检查排队服务和后台任务是否仍在处理。'),
}
_FAILURES = {'missing': '缺少所需模型', 'unavailable': '无法访问', 'degraded': '部分异常', 'full': '队列已满'}


def _outage_store():
    from psycopg.conninfo import conninfo_to_dict

    data = Path(os.getenv('DATA_DIR', './data'))
    # Never repair the directory being monitored by creating the journal.
    if not data.is_dir():
        return None
    config = conninfo_to_dict(os.environ['DATABASE_URL'])
    # Never persist credentials, and don't lose the incident on password rotation.
    scope = [config.get(k, '') for k in ('host', 'hostaddr', 'port', 'dbname')]
    key = hashlib.sha256(json.dumps(scope).encode()).hexdigest()[:24]
    return JsonPersistenceAdapter(data / '.runtime' / f'outage-{key}.json')


def check_services():
    if not os.getenv('DATABASE_URL'):
        return
    snapshot = runtime_overview()
    try:
        store = _outage_store()
        saved = (store.get('monitor', 'confirmed') if store else None) or {}
        for key, since in saved.items():
            if key in _SERVICES and isinstance(since, str) and datetime.fromisoformat(since).tzinfo:
                _confirmed_outage[key] = min(since, _confirmed_outage.get(key, since))
                _first_failure[key] = _confirmed_outage[key]
    except (OSError, PersistenceWriteError, ValueError):
        logging.getLogger(__name__).exception('暂时无法读取服务故障记录，继续本次巡检')
        store = None
    observe_services(snapshot['services'], snapshot['at'])
    if store and saved != _confirmed_outage:
        store.upsert('monitor', 'confirmed', _confirmed_outage)


def observe_services(services, at):
    from app.api.v1.alerts import _conn

    confirmed = {}
    for key in _SERVICES:
        state = services.get(key)
        if state in _FAILURES:
            if key in _first_failure:
                confirmed[key] = _first_failure[key]
            else:
                _first_failure[key] = at
        else:
            _first_failure.pop(key, None)
    if services.get('database') == 'unavailable':
        _confirmed_outage.update(confirmed)
        return  # A database outage can only be recorded once storage returns.
    with _conn() as conn:
        for key, (name, guidance) in _SERVICES.items():
            state = services.get(key)
            if state != 'ok' and key not in confirmed:
                if state not in _FAILURES:
                    _first_failure.pop(key, None)
                continue
            finding = 'service:' + key
            conn.execute('SELECT pg_advisory_xact_lock(hashtext(%s))', (finding,))
            last = conn.execute(
                'SELECT id, recovered_at, evidence FROM alerts WHERE finding_key=%s ORDER BY id DESC LIMIT 1 FOR UPDATE',
                (finding,),
            ).fetchone()
            active = last and not last['recovered_at']
            if last and last['evidence']['observed_at'] >= at:
                continue
            # The database may have committed just before a restart prevented journal cleanup.
            if last and not active and key in _confirmed_outage and (
                _confirmed_outage[key] <= last['evidence']['observed_at']
            ):
                continue
            healthy = state == 'ok'
            if healthy and not active and key not in _confirmed_outage:
                continue
            description = '已恢复' if healthy else _FAILURES[state]
            evidence = {'kind': 'runtime', 'service': key, 'observed_at': at, 'state': state,
                        'description': description, 'breached': not healthy,
                        'since': last['evidence']['since'] if active else confirmed.get(key, _confirmed_outage.get(key))}
            payload = json.dumps(evidence, ensure_ascii=False)
            if active:
                conn.execute(
                    """UPDATE alerts SET evidence=%s::jsonb, last_observed_at=%s, recovered_at=%s,
                       observations=CASE WHEN evidence->>'state'=%s THEN observations
                                      ELSE observations || jsonb_build_array(%s::jsonb) END
                       WHERE id=%s""",
                    (payload, at, at if healthy else '', state, payload, last['id']),
                )
            else:
                conn.execute(
                    """INSERT INTO alerts (finding_key,message,ai_analysis,evidence,observations,last_observed_at,recovered_at)
                       VALUES (%s,%s,%s,%s::jsonb,jsonb_build_array(%s::jsonb),%s,%s)""",
                    (finding, name + '持续异常', guidance, payload, payload, at, at if healthy else ''),
                )
    for key in _SERVICES:
        if services.get(key) == 'ok' or key in confirmed:
            _confirmed_outage.pop(key, None)
        if services.get(key) == 'ok':
            _first_failure.pop(key, None)


def incidents(username):
    from app.api.v1.alerts import _conn

    with _conn() as conn:
        rows = conn.execute(
            """SELECT id, message, created_at, assignee, recovered_at FROM alerts
               WHERE finding_key LIKE 'service:%%' AND status IN ('open','acknowledged')
                 AND (COALESCE(assignee,'')='' OR assignee=%s)
               ORDER BY id DESC""", (username,)
        ).fetchall()
    return [dict(row) for row in rows]
