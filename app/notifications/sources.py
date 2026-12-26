"""R299 · 三条源的适配器：收件箱里的每一枚候选，都来自一本已经存在的账。

这是本期判据②的落点，也是本单最容易写歪的地方。跟进单原文禁止「自造事件源」与「开第二本待办
账」，AGENTS.md 又禁止平行实现，所以本文件只守一条很窄的规矩：一枚候选通知的「有没有」与「归
谁看」，全部由那本账自己的读路径回答，本文件一个字都不参与裁。落到代码上就是三行：

- 审批待办 -> app.storage.pending_approvals.open_items(owner_user_id=...) —— 与
  GET /api/v1/hitl/pending 逐字相同的那一次读，归属谓词在账本层，不在这里；
- 告警 -> app.api.v1.alerts.list_alerts(request) —— 直接调那个端点本身。资源级闸门
  _require_alert_management、行级归属 alert_row_visible / alert_row_scope_sql、行投影
  alert_ledger_row 三件事因此各只有一份定义，本文件不重抄任何一件；
- 文档索引完成 -> app.api.v1.chat.list_document_catalog(request) —— 与看板同一份读，看得见与
  否由 app/common/policy.py 的 authorization_decision 判完才回到这里。

为什么不去问图、也不新开一张事件表：R278 把顶栏那枚「待办」徽标摘掉，理由正是宁可无数也不要一
本没人复核的账。本期把同一句话执行到写侧：没有第四本账，也就不会有第四种说法。

唯一一处本文件自己下的判断是「什么算完成」：三枚各取自己那本账已经写下的那一格（awaiting 且未
过期 / status 不在 ALERT_TERMINAL_STATUSES / index_status 恰为 INDEX_STATUS_INDEXED），用的都是
那侧公开的常量，不新造第二份词表。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from typing import Any

from fastapi import HTTPException
from fastapi.concurrency import run_in_threadpool

from app.api.v1 import alerts as alerts_api
from app.api.v1 import chat as chat_api
from app.approval import workflow as expense_workflow
from app.common import auth, department_directory, job_roles
from app.common.authorization import principal_from_request
from app.documents.index_policy import INDEX_STATUS_INDEXED
from app.notifications.contracts import (
    SOURCE_ALERT,
    APPROVAL_SOURCE_PREFIX,
    EXPENSE_SOURCE_PREFIX,
    EXPENSE_RESULT_PREFIX,
    TASK_RESULT_PREFIX,
    SHARING_PREFIX,
    SOURCE_APPROVAL,
    SOURCE_DOCUMENT,
    Notification,
    notification_order,
    make_notification_id,
)
from app.storage import pending_approvals

#: 每枚源最多向本次读模型供多少枚候选。这是一个读侧代价上限，不是业务口径：三本账都不保证行数
#: 上界，收件箱也不许把自己变成一次全表扫描。被这一格裁掉的条数由 is_exact 说出去（见
#: app/notifications/inbox.py），所以它是看得见的边界，不是静默的截断。
SOURCE_WINDOW = 50

#: GET /alerts 那一腿自己永远只交 100 行。这一层界比 SOURCE_WINDOW 更早生效，所以本文件把它
#: 写成常量而不是裸数字：撞上了要在 is_exact 上留一笔，而不是让收件箱显得「查过了，只有这些」。
ALERT_LEG_PAGE = 100

#: 存储拒答时这一格的说法。本文件不发明这个词：它就是 ErrorEnvelope.code 里那一枚，也是
#: chat / dashboard / 通知出口三处对同一件事已经在吐的那一枚，R366 已经用它登记过告警腿。
#: 三枚源的 reason 词表因此一枚都没有长，兜底写的字面量也只剩这一处。
STORAGE_UNAVAILABLE = 'storage_unavailable'
STORAGE_SCHEMA_MISSING = 'storage_schema_missing'


@dataclass
class SourceBundle:
    """一枚源这一轮交回的东西：候选、有没有供数、被什么挡住、有没有被窗口裁过。

    reason_code 恒有一格：供数时是 ok，被拒时是那本账自己给出的稳定码。这里不新造码 —— 告警那
    一格的 403 交回什么就写什么，契约里也照抄那一个词。
    """

    source_type: str
    items: list[Notification] = field(default_factory=list)
    included: bool = True
    reason_code: str = 'ok'
    truncated: bool = False
    scanned: int = 0

    def as_projection(self) -> dict[str, Any]:
        return {
            'included': self.included,
            'reason_code': self.reason_code,
            'candidates': len(self.items),
            'scanned': self.scanned,
            'truncated': self.truncated,
        }


def _omitted(source_type: str, reason_code: str) -> SourceBundle:
    """这一格没有供数，而且说得出为什么：空列表不许伪装成「查过了，确实没有」。"""
    return SourceBundle(source_type=source_type, included=False, reason_code=reason_code)


def _sorted_window(
    items: list[Notification], window: int = SOURCE_WINDOW
) -> tuple[list[Notification], bool]:
    """新在前，截成一页读得动的长度，并如实报告有没有因此丢东西。"""
    ordered = sorted(items, key=notification_order, reverse=True)
    if len(ordered) <= window:
        return ordered, False
    return ordered[:window], True


def _approval_detail(record: Any) -> tuple[str, str]:
    actions = {'chart': '生成图表', 'export': '导出报告'}
    steps = getattr(record, 'parked_steps', None) or []
    title = '请确认是否' + '、'.join(actions[s] for s in steps) if (
        steps and all(s in actions for s in steps)
    ) else '有一项操作等你确认'
    detail = f'编号尾号 {record.approval_id[-8:]}'
    try:
        expires = datetime.fromisoformat(str(record.expires_at))
    except (AttributeError, ValueError):
        return title, detail
    if expires.tzinfo is not None:
        local = expires.astimezone(timezone(timedelta(hours=8)))
        detail += f' · 请在 {local:%Y-%m-%d %H:%M} 前确认（北京时间）'
    return title, detail


def expense_notice(row: dict) -> Notification:
    identity = str(row['id'])
    step = row['current_step']
    stamp = row['assigned_at']
    assigned = stamp.isoformat() if isinstance(stamp, datetime) else stamp
    revision = sha256(str(assigned).encode('utf-8')).hexdigest()[:24]
    source_id = f'{EXPENSE_SOURCE_PREFIX}{identity}:{step}:{revision}'
    stage = '部门一审' if step == 1 else '财务复核'
    return Notification(
        id=make_notification_id(SOURCE_APPROVAL, source_id),
        source_type=SOURCE_APPROVAL,
        source_id=source_id,
        title=f'有一笔费用待{stage}',
        detail=f"{row['applicant']} · {row['expense_type']} · {row['amount']} 元 · 单号尾号 {identity[-8:]}",
        created_at=str(assigned or '-'),
        reference={'expense_request_id': identity},
    )


async def assigned_expenses(principal, request_id: str | None = None, *, offset: int = 0) -> list[dict]:
    """Use the same current approval eligibility as the actual assigned list."""
    if auth._using_memory_store():
        return []
    try:
        return await run_in_threadpool(
            expense_workflow.list_requests, principal, view='assigned', request_id=request_id, offset=offset,
        )
    except (expense_workflow.Forbidden, job_roles.ActorChanged):
        return []
    except (auth.UserStoreUnavailable, department_directory.DirectoryUnavailable) as exc:
        raise HTTPException(status_code=503, detail=STORAGE_UNAVAILABLE) from exc


async def expense_results(principal, request_id=None) -> list[Notification]:
    if auth._using_memory_store():
        return []
    try:
        rows = await run_in_threadpool(expense_workflow.applicant_decisions, principal, request_id)
    except (expense_workflow.Forbidden, job_roles.ActorChanged):
        return []
    except (auth.UserStoreUnavailable, department_directory.DirectoryUnavailable) as exc:
        raise HTTPException(status_code=503, detail=STORAGE_UNAVAILABLE) from exc
    items = []
    for row in rows:
        for step in row['steps']:
            key = f"{EXPENSE_RESULT_PREFIX}{row['id']}:{step['sequence']}"
            stage = {'department': '部门一审', 'finance': '财务复核', 'central': '公司审批'}.get(
                step.get('scope'), '部门一审' if step['sequence'] == 1 else '财务复核')
            detail = f"{row['expense_type']} · {row['amount']} 元 · 单号尾号 {row['id'][-8:]}"
            for change in step.get('reassignments') or []:
                revision = sha256(change['at'].encode()).hexdigest()[:24]
                assignment = f'{key}:transfer:{revision}'
                items.append(Notification(
                    id=make_notification_id(SOURCE_APPROVAL, assignment), source_type=SOURCE_APPROVAL,
                    source_id=assignment, title=f'{stage}已改派', detail=detail,
                    created_at=change['at'], reference={'expense_result_id': row['id']}))
            if step['status'] not in {'approved', 'rejected', 'withdrawn'} or not step.get('decided_at'):
                continue
            status = {'approved':'已通过', 'rejected':'已驳回', 'withdrawn':'已撤回'}[step['status']]
            items.append(Notification(
                id=make_notification_id(SOURCE_APPROVAL, key), source_type=SOURCE_APPROVAL, source_id=key,
                title='费用申请已撤回' if step['status'] == 'withdrawn' else f'{stage}{status}', detail=detail,
                created_at=step['decided_at'], reference={'expense_result_id': row['id']},
            ))
    return items


def task_results(principal, approval_id=None):
    """Tie each receipt to the confirmed run. Never include a source name or download URL."""
    if auth._using_memory_store() or not principal.user_id:
        return []
    with job_roles.connection() as conn:
        rows = conn.execute("""
            SELECT p.approval_id, p.session_id, p.parked_steps, p.status, t.created_at, a.artifact_id,
                   t.payload->>'error_code' AS reason
            FROM pending_approvals p
            JOIN sessions s ON s.id=p.session_id AND s.user_id=p.owner_user_id
            JOIN users u ON u.username=p.owner_user_id AND u.created_at::timestamptz<=p.created_at
            JOIN trace_events t ON t.request_id=p.claimed_request_id AND t.owner_id=p.owner_user_id
            LEFT JOIN LATERAL (
                SELECT artifact_id FROM artifacts WHERE request_id=p.claimed_request_id
                  AND owner_id=p.owner_user_id AND status='active' AND deleted_at IS NULL
                  AND (expires_at IS NULL OR expires_at>now())
                  AND metadata->>'artifact_type'=CASE WHEN p.parked_steps='["export"]'::jsonb
                                                     THEN 'report' ELSE 'chart' END
                ORDER BY created_at DESC, artifact_id LIMIT 1
            ) a ON true
            WHERE p.owner_user_id=%s AND (%s::text IS NULL OR p.approval_id=%s)
              AND t.created_at>=p.created_at AND (
                (p.status='failed' AND t.event_type='request.failed') OR
                (p.status='resumed' AND t.event_type='request.completed' AND t.status='completed'
                 AND a.artifact_id IS NOT NULL))
        """, (principal.user_id, approval_id, approval_id)).fetchall()
    items = {}
    for row in rows:
        if row['parked_steps'] not in (['chart'], ['export']):
            continue
        report = row['parked_steps'] == ['export']
        task = '报告导出' if report else '图表生成'
        key = TASK_RESULT_PREFIX + row['approval_id']
        detail = '确认编号尾号 ' + row['approval_id'][-8:]
        if row['artifact_id']:
            # The results page checks the current file and all source permissions again.
            ref = {'result_artifact': row['artifact_id']}
            title = task + '完成'
            if row['status'] == 'failed':
                title = ('报告' if report else '图表') + '已生成，后续处理异常'
                detail += ' · 请先核对已有成果'
        else:
            from app.storage.sessions import session_registry
            owned = session_registry.is_owned_by(row['session_id'], principal)
            ref = {'result_session': row['session_id']} if owned else {'result_unavailable': True}
            title = task + '失败'
            reason = {'model_unavailable': '当时模型不可用', 'task_timeout': '处理超时',
                      'queue_timeout': '排队超时'}.get(row['reason'], '未能完成本次操作')
            detail += ' · ' + reason + ('，请回到原对话核对。' if owned else '，原对话已无法查看。')
        items[key] = Notification(
            id=make_notification_id(SOURCE_APPROVAL, key), source_type=SOURCE_APPROVAL, source_id=key,
            title=title, detail=detail, created_at=row['created_at'].isoformat(), reference=ref)
    return list(items.values())


def setup_notices(principal):
    """Read the same department-filtered inbox as the application setup page."""
    from datetime import datetime
    from app.common.policy import is_administrator
    from app.api.v1 import http_operations as ops

    if not ops.enabled() or not is_administrator(principal) or "configure" not in ops.roles(principal):
        return []
    items = []
    with ops.db() as conn:
        rows = ops.setup.requests(conn, principal, True)
    for row in rows:
        mine = row["requester"] == principal.user_id
        if row["outdated"] or row["state"] == "cancelled":
            continue
        if row["state"] == "pending":
            if mine:
                continue
            title, status = "有一项软件接入需要协助", "pending"
        elif mine and row["state"] == "returned":
            title, status = "接入申请已退回，请核对资料", "returned"
        elif mine and row["state"] == "resolved":
            title, status = (("接入申请已处理，请核对软件", "resolved") if row["available"]
                             else ("原授权已到期或停用，请重新申请", "expired"))
        else:
            continue
        key = "setup:" + row["id"] + ":" + status
        stamp = row["changed_at"]
        if status == "expired" and row.get("expires_at") and row["expires_at"] <= datetime.now(row["expires_at"].tzinfo):
            stamp = row["expires_at"]
        items.append(Notification(
            id=make_notification_id(SOURCE_APPROVAL, key), source_type=SOURCE_APPROVAL,
            source_id=key, title=title, detail=row["department"] + " · " + row["name"],
            created_at=stamp.isoformat(), reference={"setup_request_id": row["id"]},
        ))
    return items


async def approval_candidates(principal, *, full: bool = False) -> SourceBundle:
    """审批待办：账本层已经按 owner 裁过，所以 A 的挂起不会出现在 B 的收件箱里。

    这一格刻意不向图复核（check_interrupt）。看板早就把这条口径写死并钉了用例：不复核的那本账
    只能高估、不会低估，所以收件箱里多挂一条其实已经办完的待办，与看板上多数一条是同一种偏差。
    要把这一格变精确的是 R289（复核过的聚合数），不在本期里顺手做半截。

    R373 接的是这一腿的存储拒答。`_require_table` 在「PG 起着而那张表不在」时吐领域异常
    `PendingApprovalStoreMissing`，本文件此前一个字都不接，于是整页收件箱撞成裸 500：一条腿
    问不出，其余两格一起没了。现在折进同一枚 `_omitted`，说法取那本账对同一件事已经给出的
    那一枚码，与 chat / dashboard / 通知出口三处同源，零新增错误码、零新增 reason 词。
    捕获只认这一枚具名类型 —— 它是 RuntimeError 的子类，而驱动缺失那枚裸 RuntimeError、SQL 层
    的列错与连接错都不是它的实例，所以那些错照旧上抛，本文件不替真正的 bug 打掩护。
    """
    owner = str(getattr(principal, 'user_id', '-') or '-')
    try:
        records = await run_in_threadpool(pending_approvals.open_items, owner_user_id=owner)
    except pending_approvals.PendingApprovalStoreMissing:
        # R373：账本缺表是「这一格问不出」，不是「这一格没有新事项」，两张脸各自留名。
        return _omitted(SOURCE_APPROVAL, STORAGE_SCHEMA_MISSING)
    items: list[Notification] = []
    for record in records:
        session_id = record.session_id
        approval_id = record.approval_id
        if not session_id or not approval_id:
            continue
        source_id = APPROVAL_SOURCE_PREFIX + approval_id
        title, detail = _approval_detail(record)
        items.append(
            Notification(
                id=make_notification_id(SOURCE_APPROVAL, source_id),
                source_type=SOURCE_APPROVAL,
                source_id=source_id,
                title=title,
                detail=detail,
                created_at=str(getattr(record, 'created_at', '-') or '-'),
                reference={'session_id': session_id, 'approval_id': approval_id},
            )
        )
    expense_unavailable = False
    try:
        assigned = await assigned_expenses(principal)
        items.extend(expense_notice(row) for row in assigned)
        offset = len(assigned)
        while full and len(assigned) == 101:
            assigned = await assigned_expenses(principal, offset=offset)
            items.extend(expense_notice(row) for row in assigned)
            offset += len(assigned)
        items.extend(await expense_results(principal))
        items.extend(await run_in_threadpool(task_results, principal))
    except auth.UserStoreUnavailable:
        expense_unavailable = True
    except HTTPException as exc:
        if exc.status_code != 503:
            raise
        expense_unavailable = True
    windowed, truncated = (items, False) if full else _sorted_window(items)
    return SourceBundle(
        source_type=SOURCE_APPROVAL,
        items=windowed,
        truncated=truncated or expense_unavailable,
        scanned=len(items),
    )


def alert_notification(row: dict, username: str, user_id: str = '') -> Notification | None:
    status = str(row.get('status') or alerts_api.ALERT_STATUS_OPEN)
    alert_id = row.get('id')
    from app.insights import alert_followup as follow
    if alert_id is not None and follow.applies(row) and follow.stage(row) != 'open':
        item = follow.notice(row, username, user_id)
        if not item:
            return None
        title, at, key = item
        return Notification(id=make_notification_id(SOURCE_ALERT, f'{alert_id}#a{key}'),
                            source_type=SOURCE_ALERT, source_id=str(alert_id), title=title,
                            detail=str(row.get('message') or '-'), created_at=at,
                            reference={'alert_id': int(alert_id)})
    if alert_id is None or status in alerts_api.ALERT_TERMINAL_STATUSES:
        return None
    runtime = (row.get('evidence') or {}).get('kind') == 'runtime'
    recipient = (row.get('evidence') or {}).get('recipient')
    if recipient and not row.get('assignee') and (row['evidence'].get('recipient_id') != user_id or recipient != username):
        return None
    if recipient and row.get('assignee') and row['assignee'] != username:
        return None
    if runtime and row.get('assignee') and row['assignee'] != username:
        return None
    recovered = row.get('recovered_at')
    if recovered and not runtime:
        return None
    assigned_at = row.get('assigned_at')
    assigned_here = username and row.get('assignee') == username and assigned_at
    identity = str(alert_id)
    if recovered:
        identity += '#a' + sha256(str(recovered).encode('utf-8')).hexdigest()[:24]
    elif assigned_here:
        revision = sha256(str(assigned_at).encode('utf-8')).hexdigest()[:24]
        identity += f'#a{revision}'
    detail = str(row.get('message') or '-')
    if recovered and detail.endswith('持续异常'):
        detail = detail.removesuffix('持续异常') + '已恢复，请核对服务是否正常。'
    return Notification(
        id=make_notification_id(SOURCE_ALERT, identity),
        source_type=SOURCE_ALERT,
        source_id=str(alert_id),
        title='服务已恢复，请复核' if recovered else '有一条异常提醒派给你' if assigned_here
              else '系统服务持续异常' if runtime else '有一条告警还没关闭',
        detail=detail,
        created_at=str(recovered or (assigned_at if assigned_here else row.get('created_at') or '-')),
        reference={'alert_id': int(alert_id)},
    )


async def review_notices(principal):
    from app.common import audit_review
    from app.common.permissions import ACTION_AUDIT
    from app.common.policy import authorization_decision

    if (getattr(principal, "role", "") != "admin" or getattr(principal, "status", "") != "active"
            or not authorization_decision(principal, None, action=ACTION_AUDIT).allowed):
        return []
    try:
        items = await run_in_threadpool(audit_review.pending)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=STORAGE_UNAVAILABLE) from exc
    return [Notification(
        id=make_notification_id(SOURCE_ALERT, "review-" + item["revision"]),
        source_type=SOURCE_ALERT, source_id="review-" + item["revision"],
        title="操作待核实", detail=item["title"] + " · " + item["actor"] + " · 尾号 " + item["event_id"][-8:],
        created_at=item["created_at"], reference={"review_id": item["event_id"]},
    ) for item in items]


async def alert_candidates(request, username: str = '', *, full: bool = False, user_id: str = '') -> SourceBundle:
    """告警：直接调那个端点本身，于是闸门、行级归属与行投影都只有一份定义。

    staff 走到这里会被 list_alerts 内的资源级闸门拒成 403。处理方式沿用看板那一条：这一格不供
    数并说出原因，而不是回一枚 0 —— 0 会长成「你们部门今天很平安」那张脸。

    R359 之后同一枚端点还会吐出第二张脸：生产环境而 PG 不在位时 `_require_ready_store()` 回
    503 `storage_unavailable`。这一支今天原样上抛，于是整页收件箱跟着黑掉 —— 一条腿问不出，
    其余几格也一并没了。这里把它折成同一枚 `_omitted`，理由码取那本账自己给出的那一枚（读
    `exc.detail`，它不是字符串才兜底写 `storage_unavailable`），零新增错误码、零新增 reason 词。
    「这一格不供数」与「这一类今天没有事」仍然是两张脸；403 那一支一个字都没动，权限的答案
    与存储的答案各自留名，不许被一次顺手统一并进同一格。
    """
    try:
        payload = (await run_in_threadpool(alerts_api._list_alerts, request, for_notifications=True)
                   if full else await alerts_api.list_alerts(request))
    except HTTPException as exc:
        if exc.status_code == 403:
            reason = exc.detail if isinstance(exc.detail, str) else 'permission_denied'
            return _omitted(SOURCE_ALERT, reason)
        if exc.status_code == 503:
            # R366：存储拒答折成「这一格不供数」，不折成「这里真的没有东西」。
            reason = exc.detail if isinstance(exc.detail, str) else STORAGE_UNAVAILABLE
            return _omitted(SOURCE_ALERT, reason)
        raise
    rows = [dict(row) for row in (payload.get('alerts') or [])]
    items = [notice for row in rows if (notice := alert_notification(row, username, user_id)) is not None]
    windowed, truncated = (items, False) if full else _sorted_window(items)
    return SourceBundle(
        source_type=SOURCE_ALERT,
        items=windowed,
        # 台账那一腿的 LIMIT 100 比 SOURCE_WINDOW 更早生效，两个数都要看：谁先撞上都得留一笔。
        truncated=truncated or (not full and len(rows) >= ALERT_LEG_PAGE),
        scanned=len(rows),
    )


def _ended_shares(username, filenames):
    # Require the same uploader at event time and a current, visible document.
    with job_roles.connection() as conn:
        return conn.execute("""
            SELECT a.event_id, a.resource, a.created_at
            FROM audit_events a
            JOIN users u ON u.username=%s AND u.created_at::timestamptz<=a.created_at
            JOIN LATERAL (
                SELECT d.owner_id FROM document_versions d
                WHERE d.filename=a.resource AND d.created_at::timestamptz<=a.created_at
                ORDER BY d.version DESC LIMIT 1
            ) doc ON doc.owner_id=u.username
            WHERE a.reason_code='document_visibility_updated' AND a.outcome='allowed'
              AND a.resource=ANY(%s) AND (a.expires_at IS NULL OR a.expires_at>now())
              AND a.before_summary->>'visibility'='enterprise_shared'
              AND a.after_summary->>'visibility'='private'
        """, (username, filenames)).fetchall()


async def sharing_notices(request, rows):
    if auth._using_memory_store():
        return []
    principal = principal_from_request(request)
    visible = {row['filename']: row for row in rows if row.get('filename') and row.get('version')}
    if not principal or not visible:
        return []
    try:
        events = await run_in_threadpool(_ended_shares, principal.username, list(visible))
    except auth.UserStoreUnavailable as exc:
        raise HTTPException(status_code=503, detail=STORAGE_UNAVAILABLE) from exc
    result = []
    for event in events:
        key = SHARING_PREFIX + event['event_id']
        name = event['resource']
        current = visible[name]
        scope = {'enterprise_shared': '目前已重新共享', 'private': '目前未向全公司共享'}.get(current.get('visibility'))
        result.append(Notification(
            id=make_notification_id(SOURCE_DOCUMENT, key), source_type=SOURCE_DOCUMENT, source_id=key,
            title='已撤回企业共享', detail=name + (' · ' + scope if scope else ''),
            created_at=event['created_at'].isoformat(), reference={'filename': name, 'version': str(current['version']),
                                                                  'sharing_ended': True}))
    return result


async def document_candidates(request, *, full: bool = False) -> SourceBundle:
    """文档索引完成：读的就是这份调用者自己的文档面板，不另起一次目录查询。

    判定链只有一条：list_document_catalog 已经跑过 _classify_document_rows 到
    authorization_decision，所以「同部门不同密级」那一格在这里是结构性做不到的越权 —— 能到得了
    这一行的，本来就是他在文档屏上看得见的文档。这里只再问一句这篇进索引了没有，用的还是
    catalog 自己写下的那一格。

    R373 给这一腿补的是同一道边界：这一本账一旦回 503（仓里对「存储问不出」已有的那一枚答案，
    R359 给告警腿装的闸就是这个形状），这里折成缺席登记，其余两条腿逐字照读；401 那一支一字
    未动，仍按它本来的脸走出口，也不与存储那一支并成一支。今天这一腿的存储失败还没长到 503
    那一格 —— catalog 在更深处把 SQL 失败折成了本地扫描，那是另一单的事，本文件不越过自己去
    另装一枚探针。
    """
    try:
        payload = await chat_api.list_document_catalog(request)
    except HTTPException as exc:
        if exc.status_code == 503:
            # R373：与告警腿同构的折叠，reason 取那本账自己给出的那一枚；其余状态码原样上抛。
            reason = exc.detail if isinstance(exc.detail, str) else STORAGE_UNAVAILABLE
            return _omitted(SOURCE_DOCUMENT, reason)
        raise
    rows = [dict(row) for row in (payload.get('documents') or [])]
    items: list[Notification] = []
    for row in rows:
        if str(row.get('index_status') or '-') != INDEX_STATUS_INDEXED:
            # 没有这一格是历史行（R49 之前入库），不等于「没进索引」。这一区分来自
            # catalog.public_document_row 的口径，收件箱不许把它读成一条坏消息。
            continue
        filename = str(row.get('filename') or '-')
        version = str(row.get('version') or '-')
        if not filename or not version:
            continue
        source_id = f'{filename}#v{version}'
        items.append(
            Notification(
                id=make_notification_id(SOURCE_DOCUMENT, source_id),
                source_type=SOURCE_DOCUMENT,
                source_id=source_id,
                title='一份文档已经可以检索了',
                detail=filename,
                created_at=str(row.get('created_at') or '-'),
                reference={'filename': filename, 'version': version},
            )
        )
    partial = False
    try:
        items.extend(await sharing_notices(request, rows))
    except HTTPException as exc:
        if exc.status_code != 503:
            raise
        partial = True
    windowed, truncated = (items, False) if full else _sorted_window(items)
    return SourceBundle(
        source_type=SOURCE_DOCUMENT,
        items=windowed,
        truncated=truncated or partial,
        scanned=len(items),
    )
