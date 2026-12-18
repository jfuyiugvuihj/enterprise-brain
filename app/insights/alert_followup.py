"""Handling state for dataset findings, separate from the business observation history."""
from datetime import datetime
from hashlib import sha256

from fastapi import HTTPException
from pydantic import BaseModel, Field
from typing import Literal


class Decision(BaseModel):
    action: Literal['claim', 'transfer', 'submit', 'return', 'close', 'replace_owner', 'replace_reviewer']
    revision: str = Field(max_length=64)
    target: str = Field(default='', max_length=160, pattern=r'^[^\x00]*$')
    note: str = Field(default='', max_length=300, pattern=r'^[^\x00]*$')


def applies(row):
    return bool(row.get('finding_key') and (row.get('evidence') or {}).get('version_id'))


def workflow(row):
    return (row.get('evidence') or {}).get('followup', {})


def version(row):
    # A new observation invalidates an open form even if it has the same value.
    inputs = [row['id'], row.get('status'), row.get('assignee'), row.get('last_observed_at'),
              (row.get('evidence') or {}).get('calculation_run_id'), len(workflow(row).get('events', []))]
    return sha256(repr(inputs).encode()).hexdigest()


def stage(row):
    if row.get('status') == 'closed':
        return 'closed'
    return workflow(row).get('stage') or ('handling' if owner(row) else 'open')


def owner(row):
    return row.get('assignee') or row.get('acknowledged_by') or ''


def assigned(row, username, user_id):
    state = stage(row)
    if state == 'open':
        return False
    review = state == 'review'
    flow = workflow(row)
    name = flow.get('reviewer') if review else owner(row)
    identity = flow.get('reviewer_id' if review else 'owner_id')
    return bool(username and name == username and (not identity or str(user_id) == identity))


def recovery(row, principal, eligible, *, admin=False):
    """Return a recovery action only for viewers who can still access this finding."""
    if not applies(row) or stage(row) in ('open', 'closed'):
        return ''
    flow = workflow(row)
    if not eligible(owner(row), flow.get('owner_id')):
        return 'replace_owner' if admin else 'owner_missing'
    if stage(row) == 'review' and not eligible(flow.get('reviewer'), flow.get('reviewer_id')):
        if owner(row) == principal.username and flow.get('owner_id') in (None, principal.user_id):
            return 'replace_reviewer'
        return 'reviewer_missing'
    return ''


def describe(row, principal, *, rescue=''):
    if not applies(row):
        return {}
    state = stage(row)
    mine = assigned(row, principal.username, principal.user_id)
    actions = []
    if rescue:
        if rescue in ('replace_owner', 'replace_reviewer'):
            actions = [rescue]
    elif state == 'open':
        actions = ['claim']
    elif mine and state == 'review':
        actions = ['return', 'close']
    elif mine and state in ('handling', 'returned'):
        actions = ['submit', 'transfer']
    return {'followup': {'stage': state, 'revision': version(row), 'actions': actions, 'recovery': rescue,
                         'owner': owner(row), 'reviewer': workflow(row).get('reviewer', ''),
                         'events': workflow(row).get('events', [])}}


def transition(row, actor, decision, target, now, *, rescue=""):
    """Call under the alert row lock and after rechecking both parties' access."""
    flow = workflow(row)
    events = flow.get('events', [])
    action = decision.action
    note = decision.note.strip()
    if not applies(row):
        raise HTTPException(404, 'resource_not_found')
    if decision.revision != version(row):
        # Lost response: the same actor can recover the last committed receipt only.
        if (events and events[-1]['revision'] == decision.revision
                and events[-1]['actor_id'] == actor.user_id and events[-1]['action'] == action
                and events[-1]['note'] == note and events[-1]['target'] == decision.target):
            return None
        raise HTTPException(409, 'conflict')
    if action not in describe(row, actor, rescue=rescue)['followup']['actions']:
        raise HTTPException(409, 'conflict')
    if action in ('submit', 'return', 'close', 'replace_owner', 'replace_reviewer') and not note:
        raise HTTPException(400, 'validation_error')
    if action in ('submit', 'transfer', 'replace_reviewer', 'replace_owner'):
        if (not target or target.username != decision.target
                or (action != 'replace_owner' and (target.user_id == actor.user_id or target.username == actor.username))
                or (action == 'replace_reviewer' and target.username == owner(row))):
            raise HTTPException(400, 'validation_error')
    elif decision.target:
        raise HTTPException(400, 'validation_error')
    event = dict(action=action, actor=actor.username, actor_id=actor.user_id,
                 target=decision.target, note=note, at=now, revision=decision.revision)
    updated = {**flow, 'events': [*events, event], 'reviewer': '', 'reviewer_id': ''}
    fields = {'status': 'acknowledged'}
    if action in ('claim', 'transfer', 'replace_owner'):
        person = actor if action == 'claim' else target
        updated.update(stage='handling', owner_id=person.user_id)
        fields.update(assignee=person.username, assigned_at=now, assigned_by=actor.username)
        if action == 'claim':
            fields.update(acknowledged_by=actor.username, acknowledged_at=now)
    elif action in ('submit', 'replace_reviewer'):
        updated.update(stage='review', reviewer=target.username, reviewer_id=target.user_id, owner_id=actor.user_id)
    elif action == 'return':
        updated.update(stage='returned')
    else:
        updated.update(stage='closed')
        fields.update(status='closed', closed_by=actor.username, closed_at=now, close_note=note)
    return {**fields, 'evidence': {**row['evidence'], 'followup': updated}}


def notice(row, username, user_id):
    flow = workflow(row)
    rescue = row.get('followup', {}).get('recovery')
    if rescue:
        title = {'replace_owner': '巡检负责人已无法处理，请重新指派',
                 'replace_reviewer': '巡检复核人已无法处理，请改选复核人'}.get(rescue)
        if not title:
            return None
        at = (flow.get('events') or [{}])[-1].get('at') or row.get('assigned_at') or row.get('created_at')
        key = sha256(str((row['id'], rescue, len(flow.get('events', [])))).encode()).hexdigest()[:24]
        return title, str(at), key
    if not assigned(row, username, user_id):
        return None
    state = stage(row)
    title = {'review': '有一条异常需要你复核', 'returned': '异常已退回，请补充处理结果',
             'closed': '你处理的异常已复核关闭', 'handling': '有一条异常由你处理'}[state]
    last = (flow.get('events') or [{}])[-1]
    at = last.get('at') or row.get('assigned_at') or row.get('created_at')
    if state != 'closed' and row.get('recovered_at') and (
        not at or datetime.fromisoformat(str(row['recovered_at'])).timestamp() > datetime.fromisoformat(str(at)).timestamp()
    ):
        at = row['recovered_at']
        title = '巡检已恢复正常，请复核' if state == 'review' else '巡检已恢复正常，请核实'
    key = sha256(str((at, state, len(flow.get('events', [])))).encode()).hexdigest()[:24]
    return title, str(at), key
