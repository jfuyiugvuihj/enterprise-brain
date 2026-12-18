"""Route a confirmed project task to the existing inspection workflow."""
import json

from fastapi import HTTPException

from app.agents.contracts import Principal
from app.common.auth import USER_LOOKUP_COLUMNS
from app.insights.alert_followup import stage
from app.insights.project_progress import finding_key


def manager_for(actor):
    from app.api.v1 import alerts
    if not actor.department or not alerts._database_available():
        return None
    with alerts._conn() as conn:
        records = conn.execute('SELECT ' + ', '.join(USER_LOOKUP_COLUMNS) +
                               " FROM users WHERE department=%s AND role='manager' AND status='active'"
                               " AND NOT must_change_password LIMIT 2", (actor.department,)).fetchall()
    if len(records) != 1 or records[0]['username'] == actor.username:
        return None
    return Principal.from_user(records[0])


def add_receipts(actor, items):
    from app.api.v1 import alerts
    pending = {finding_key(i['key'], actor.department): i for i in items if i['state'] == 'pending'}
    if not pending or not alerts._database_available():
        return
    with alerts._conn() as conn:
        rows = conn.execute("SELECT id, finding_key, status, evidence FROM alerts WHERE finding_key=ANY(%s)",
                            (list(pending),)).fetchall()
    for row in rows:
        pending[row['finding_key']]['receipt'] = {'id': row['id'], 'stage': stage(row)}


def request_followup(actor, manager, source, item):
    from app.api.v1 import alerts
    from app.storage.department_mapping import observation_allowed

    key = finding_key(item['key'], actor.department)
    now = alerts._alert_disposal_now()
    evidence = dict(kind='project', project=item, version_id=item['version_id'], filename=item['filename'],
                    department_mapping_revision=source['revision'], dataset_id=source['dataset_id'],
                    observed_at=now, finding_key=key,
                    scope=dict(role=manager.role, department=manager.department,
                               department_ids=sorted(manager.department_ids)),
                    followup=dict(stage='handling', owner_id=manager.user_id, events=[
                        dict(action='request', actor=actor.username, actor_id=actor.user_id,
                             target=manager.username, at=now, note='请核实项目事项及验收影响', revision=key)]))
    with alerts._conn() as conn:
        conn.execute('SELECT pg_advisory_xact_lock(%s)', (int(key[:15], 16),))
        dataset = conn.execute("SELECT current_version_id FROM datasets WHERE dataset_id=%s AND status='active' FOR SHARE",
                               (source['dataset_id'],)).fetchone()
        if (not dataset or dataset['current_version_id'] != item['version_id']
                or not observation_allowed(item['version_id'], source['revision'])):
            raise HTTPException(409, 'dataset_version_changed')
        users = conn.execute('SELECT ' + ', '.join(USER_LOOKUP_COLUMNS) +
                             " FROM users WHERE username=ANY(%s) AND status='active' AND NOT must_change_password"
                             " ORDER BY username FOR SHARE", ([actor.username, manager.username],)).fetchall()
        roster = {u['username']: Principal.from_user(u) for u in users}
        for person in (actor, manager):
            locked = roster.get(person.username)
            if not locked or (locked.auth_version, locked.department, locked.department_ids, locked.role) != (
                    person.auth_version, person.department, person.department_ids, person.role):
                raise HTTPException(409, 'access_changed')
        if not alerts.alert_assignee_can_handle(manager, dict(department=actor.department, evidence=evidence)):
            raise HTTPException(403, 'recipient_unavailable')
        prior = conn.execute('SELECT id,status,evidence FROM alerts WHERE finding_key=%s FOR UPDATE',
                             (key,)).fetchone()
        if prior:
            return {'id': prior['id'], 'stage': stage(prior)}
        row = conn.execute("INSERT INTO alerts (message,department,finding_key,evidence,last_observed_at,status,"
                           "assignee,assigned_at,assigned_by) VALUES (%s,%s,%s,%s::jsonb,%s,'acknowledged',%s,%s,%s)"
                           " RETURNING id", (f"{item['project']} · {item['title']} · 请跟进", actor.department, key,
                                             json.dumps(evidence), now, manager.username, now, actor.username)).fetchone()
        return {'id': row['id'], 'stage': 'handling'}

