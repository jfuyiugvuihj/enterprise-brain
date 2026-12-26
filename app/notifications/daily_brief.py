"""Live, personal daily brief. Do not persist a second copy of confidential work."""
from datetime import date, datetime, timedelta, timezone

from fastapi import HTTPException
from starlette.concurrency import run_in_threadpool

from app.common.auth import principal_current_reason
from app.notifications.contracts import notification_order
from app.notifications.sources import approval_candidates, document_candidates, alert_notification, review_notices

_LOCAL = timezone(timedelta(hours=8))


def is_overdue(evidence, now):
    task = evidence.get('project') or {}
    if task.get('status') == '逾期':
        return True
    raw = str(task.get('deadline') or '').strip().replace('/', '-')
    try:
        if len(raw) == 10:
            return date.fromisoformat(raw) < now.date()
        due = datetime.fromisoformat(raw)
        return (due if due.tzinfo else due.replace(tzinfo=_LOCAL)) < now
    except ValueError:
        pass
    # A threshold violation on a count of days is not itself proof of lateness.
    if (evidence.get('metric') in ('逾期任务', '逾期任务数', '逾期订单数', '逾期笔数')
            and not evidence.get('check_mode') and not evidence.get('missing')):
        return (evidence.get('current') or 0) > 0
    return (evidence.get('metric') in ('逾期天数', '超期天数')
            and evidence.get('check_mode') == 'row' and evidence.get('op') in ('gt', 'gte')
            and (evidence.get('current') or 0) > 0)


def _pending(ref):
    from app.api.v1.chat import _approval_matches, _approval_row_status
    from app.agents.orchestrator import check_interrupt
    from app.storage import pending_approvals

    row = pending_approvals.get_row(ref['session_id'], approval_id=ref['approval_id'])
    return (row and _approval_row_status(row) == pending_approvals.AWAITING
            and _approval_matches(row, check_interrupt(row.session_id)))


async def build_brief(principal, request):
    from app.api.v1 import alerts
    from app.common.policy import authorization_decision
    from app.common.permissions import ACTION_MANAGE_ALERTS
    from app.insights import alert_followup as follow

    now = datetime.now(_LOCAL)
    rows = {}
    partial = False

    def include(item, todo=False, overdue=False, title=None, detail=None):
        stamp = notification_order(item)[0]
        today = stamp > float('-inf') and datetime.fromtimestamp(stamp, _LOCAL).date() == now.date()
        if not (todo or today or overdue):
            return
        rows[item.id] = dict(id=item.id, title=title or item.title,
                             detail=detail if detail is not None else item.detail,
                             at=item.created_at, reference=item.reference, todo=bool(todo),
                             overdue=bool(overdue), today=today, order=stamp if stamp > float('-inf') else 0)

    approvals = await approval_candidates(principal, full=True)
    partial |= not approvals.included or approvals.truncated
    for item in approvals.items:
        ref = item.reference
        if ref.get('approval_id'):
            try:
                if await run_in_threadpool(_pending, ref):
                    include(item, True, title='助手等待你的确认', detail='查看本轮操作，确认后才会执行')
            except Exception:
                partial = True
        else:
            include(item, bool(ref.get('expense_request_id')))

    if authorization_decision(principal, None, action=ACTION_MANAGE_ALERTS).allowed:
        try:
            payload = await run_in_threadpool(alerts._list_alerts, request, for_notifications=True)
            for row in payload['alerts']:
                notice = alert_notification(row, principal.username, principal.user_id)
                if not notice:
                    continue
                flow = row.get('followup') or {}
                actions = set(flow.get('actions') or [])
                todo = (bool(actions - {'claim'}) if follow.applies(row)
                        else row.get('assignee') == principal.username and row.get('status') != 'closed')
                evidence = row.get('evidence') or {}
                overdue = (not row.get('recovered_at') and row.get('status') != 'closed'
                           and is_overdue(evidence, now))
                if evidence.get('kind') == 'project':
                    label = {'closed':'跟进已关闭','review':'待复核','handling':'待处理',
                             'returned':'退回补充'}.get(flow.get('stage'), '待核实')
                    task = evidence['project']
                    include(notice, todo, overdue, f"{task['project']} · {task['title']}",
                            f"项目跟进 · {label} · 原表状态 {task['status']}")
                else:
                    include(notice, todo, overdue)
            for item in await review_notices(principal):
                include(item, True)
        except HTTPException as exc:
            if exc.status_code != 503:
                raise
            partial = True

    documents = await document_candidates(request, full=True)
    partial |= not documents.included or documents.truncated
    for item in documents.items:
        include(item, title=item.title if item.reference.get('sharing_ended') else '新资料可查阅')

    stale = await run_in_threadpool(principal_current_reason, principal)
    if stale:
        raise HTTPException(503 if stale == 'storage_unavailable' else 403, stale)
    ordered = sorted(rows.values(), key=lambda row: (row['order'], row['id']), reverse=True)
    return {'day': now.date().isoformat(), 'items': ordered, 'partial': partial}

