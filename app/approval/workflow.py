"""In-site expense submissions and explicit, versioned reviewer assignments."""

from datetime import datetime, timezone
from uuid import uuid4

from psycopg.types.json import Jsonb
from app.approval import attachments

from app.common import department_directory, job_roles
from app.common.permissions import BUSINESS_ROLES
from app.common.departments import canonical_department, department_aliases


class Forbidden(PermissionError):
    pass


class ApprovalUnavailable(job_roles.Conflict):
    """No request was created. The applicant can keep editing the draft."""


def _user(conn, username):
    return conn.execute('''
        SELECT id, username, role, department, department_ids, status, auth_version, must_change_password,
               COALESCE((SELECT jsonb_agg(jsonb_build_array(kind, department)) FROM expense_approver_grants
                         WHERE user_id = users.id), '[]') AS expense_grants
        FROM users WHERE username = %s FOR SHARE
    ''', (username,)).fetchone()


def _active(user):
    return user and user['status'] == 'active' and not user['must_change_password']


def _actor(conn, actor):
    user = _user(conn, actor.username)
    if not _active(user) or user['auth_version'] != actor.auth_version or user['role'] != actor.role:
        raise Forbidden('账号或权限已变化，请重新登录。')
    return user


def _can_hold_grant(user):
    return _active(user) and user['role'] in BUSINESS_ROLES


def _department_keys(user):
    return {canonical_department(key) for key in (user['department'], *user['department_ids'])} - {''}


def _has_grant(user, kind, department=''):
    if not _can_hold_grant(user) or [kind, department] not in user['expense_grants']:
        return False
    if kind == 'department':
        return department in _department_keys(user)
    return kind != 'finance' or bool(canonical_department(user['department']))


def _can_review(user):
    return _can_hold_grant(user) and any(_has_grant(user, kind, dept) for kind, dept in user['expense_grants'])


def access(actor):
    with job_roles.connection() as conn:
        user = _actor(conn, actor)
        return {'can_review': bool(_can_review(user)), 'can_configure': user['role'] == 'admin'}


def _rule_view(row):
    fields = ('department', 'first_approver', 'second_approver', 'threshold', 'revision')
    return {field: row[field] for field in fields}


def configuration(actor):
    with job_roles.connection() as conn:
        job_roles.verify_actor(conn, actor)
        rules = conn.execute('SELECT * FROM expense_workflow_rules ORDER BY department').fetchall()
        process = conn.execute('SELECT mode, approver, revision FROM expense_workflow_process').fetchone()
        reviewers = conn.execute('SELECT department, approver, revision FROM expense_workflow_department_reviewers '
                                 'ORDER BY department').fetchall()
        users = conn.execute('SELECT username, role, department, department_ids, status, must_change_password '
                             'FROM users ORDER BY username').fetchall()
        grants = conn.execute('SELECT username, kind, g.department FROM expense_approver_grants g '
                              'JOIN users u ON u.id = g.user_id ORDER BY username, kind, g.department').fetchall()
    accounts = [{'username': row['username'], 'role': row['role'], 'department': canonical_department(row['department']),
                 'department_ids': sorted(_department_keys(row))} for row in users if _can_hold_grant(row)]
    by_name = {account['username']: account for account in accounts}
    eligible_names = {grant['username'] for grant in grants if grant['username'] in by_name and (
        grant['kind'] == 'central' or
        (grant['kind'] == 'finance' and by_name[grant['username']]['department']) or
        grant['department'] in by_name[grant['username']]['department_ids']
    )}
    return {'departments': department_directory.list_departments(), 'rules': [_rule_view(row) for row in rules],
            'approvers': [account for account in accounts if account['username'] in eligible_names],
            'eligible_accounts': accounts, 'grants': grants, 'process': process, 'department_reviewers': reviewers}


def _known_department(department):
    valid = {entry['key'] for entry in department_directory.list_departments()}
    if department not in valid:
        raise ValueError('请选择有效的申请部门。')
    return canonical_department(department)


def _lock_grants(conn, *, change=False):
    # A grant change waits for in-flight decisions that already checked the grant.
    conn.execute("SELECT pg_advisory_xact_lock(hashtext('enterprise-brain:expense-approval-grants'))" if change
                 else "SELECT pg_advisory_xact_lock_shared(hashtext('enterprise-brain:expense-approval-grants'))")


def _authorize_grant(conn, user, kind, department):
    if not _can_hold_grant(user):
        raise ValueError('请选择可办理费用业务的有效账号。')
    if kind == 'department' and department not in _department_keys(user):
        raise ValueError('部门一审授权仅适用于该部门成员。')
    if kind == 'finance' and not canonical_department(user['department']):
        raise ValueError('请先为财务复核人设置主部门。')
    return bool(conn.execute('INSERT INTO expense_approver_grants (user_id,kind,department) VALUES (%s,%s,%s) '
                             'ON CONFLICT DO NOTHING', (user['id'], kind, department)).rowcount)


def _ensure_assignment_grant(conn, user, kind, department, grant_on_save):
    if _has_grant(user, kind, department):
        return False
    if not grant_on_save:
        raise ValueError('请选择已获得本环节费用审批授权的有效账号。')
    return _authorize_grant(conn, user, kind, department)


def save_grant(actor, *, username, kind, department, enabled):
    if kind not in {'department', 'finance', 'central'} or (kind == 'department') != bool(department):
        raise ValueError('请选择有效的费用审批资格及部门范围。')
    if kind == 'department':
        department = _known_department(department) if enabled else canonical_department(department)
    with job_roles.connection() as conn:
        _lock_grants(conn, change=True)
        job_roles.verify_actor(conn, actor)
        user = _user(conn, username)
        if not user:
            raise job_roles.Missing('账号不存在。')
        key = (user['id'], kind, department)
        if enabled:
            _authorize_grant(conn, user, kind, department)
        else:
            conn.execute('DELETE FROM expense_approver_grants WHERE user_id = %s AND kind = %s AND department = %s', key)
    return {'username': username, 'kind': kind, 'department': department, 'enabled': enabled}


def save_process(actor, *, mode, approver, expected_revision, grant_on_save=False):
    if mode != 'department':
        raise ValueError('费用审批使用部门一审、财务复核流程。')
    with job_roles.connection() as conn:
        _lock_grants(conn, change=grant_on_save)
        job_roles.verify_actor(conn, actor)
        conn.execute('LOCK TABLE expense_workflow_process IN SHARE ROW EXCLUSIVE MODE')
        current = conn.execute('SELECT revision FROM expense_workflow_process').fetchone()
        if expected_revision != (current['revision'] if current else 0):
            raise job_roles.Conflict('企业审批流程已更新，请重新读取。')
        user = _user(conn, approver)
        grant_created = _ensure_assignment_grant(conn, user, 'finance', '', grant_on_save)
        duplicate = conn.execute('SELECT 1 FROM expense_workflow_department_reviewers WHERE approver_id = %s LIMIT 1',
                                 (user['id'],)).fetchone()
        if duplicate:
            raise ValueError('该账号已负责部门一审，请另选一位财务复核人。')
        saved = conn.execute('''
            INSERT INTO expense_workflow_process (mode, approver, approver_id, revision)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (singleton) DO UPDATE SET mode = EXCLUDED.mode, approver = EXCLUDED.approver,
                approver_id = EXCLUDED.approver_id, revision = EXCLUDED.revision
            RETURNING mode, approver, revision
        ''', (mode, approver, user['id'], expected_revision + 1)).fetchone()
        return {**saved, 'grant_created': True} if grant_created else saved


def save_department_reviewer(actor, *, department, approver, expected_revision, grant_on_save=False):
    department = _known_department(department)
    with job_roles.connection() as conn:
        _lock_grants(conn, change=grant_on_save)
        job_roles.verify_actor(conn, actor)
        conn.execute('LOCK TABLE expense_workflow_process IN SHARE ROW EXCLUSIVE MODE')
        current = conn.execute('SELECT revision FROM expense_workflow_department_reviewers WHERE department = %s',
                               (department,)).fetchone()
        if expected_revision != (current['revision'] if current else 0):
            raise job_roles.Conflict('部门一审人员已更新，请重新读取。')
        user = _user(conn, approver)
        grant_created = _ensure_assignment_grant(conn, user, 'department', department, grant_on_save)
        process = conn.execute('SELECT mode, approver_id FROM expense_workflow_process').fetchone()
        if process and process['mode'] == 'department' and process['approver_id'] == user['id']:
            raise ValueError('请另选一位部门一审人，财务复核由不同账号处理。')
        saved = conn.execute('''
            INSERT INTO expense_workflow_department_reviewers (department, approver, approver_id, revision)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (department) DO UPDATE SET approver = EXCLUDED.approver,
                approver_id = EXCLUDED.approver_id, revision = EXCLUDED.revision
            RETURNING department, approver, revision
        ''', (department, approver, user['id'], expected_revision + 1)).fetchone()
        return {**saved, 'grant_created': True} if grant_created else saved


def _step_kind(step):
    return step.get('scope') or ('department' if step['sequence'] == 1 else 'finance')


def _eligible(user, step, department):
    kind = _step_kind(step)
    return bool(user and user['id'] == step['approver_id']
                and _has_grant(user, kind, department if kind == 'department' else '')
                and (kind != 'finance' or canonical_department(user['department']) == step['approver_department']))


def _request_view(row, user, department_name, *, blocked=False):
    steps = row['steps']
    current = steps[row['current_step'] - 1]
    pending = row['status'] == 'pending'
    last_assignments = current.get('reassignments') or []
    assigned_at = last_assignments[-1]['at'] if last_assignments else (
        steps[row['current_step'] - 2].get('decided_at') if row['current_step'] > 1 else row['created_at'])
    fields = ('id', 'department', 'applicant', 'amount', 'expense_type', 'expense_date', 'description',
              'status', 'current_step', 'created_at', 'rule_revision')
    return {**{field: row[field] for field in fields}, 'department_name': department_name,
            'steps': [{**{key: step.get(key) for key in ('sequence', 'approver', 'status', 'note', 'decided_at')},
                       'scope': _step_kind(step)} for step in steps],
            'blocked': blocked,
            'assigned_at': assigned_at if pending else None,
            'current_approver': current['approver'] if pending else None,
            'can_withdraw': pending and row['applicant_id'] == user['id'],
            'can_decide': pending and row['applicant_id'] != user['id'] and _eligible(user, current, row['department'])}


def _view(conn, row, user):
    blocked = False
    if row['status'] == 'pending':
        step = row['steps'][row['current_step'] - 1]
        blocked = not _eligible(_user(conn, step['approver']), step, row['department'])
    return _request_view(row, user, department_directory.display_name_for(row['department']), blocked=blocked)


def _request_rows(conn, authorized, params, order, page):
    # Legacy callers use one extra row to detect the next page.
    if page is None:
        return conn.execute(authorized + ' ORDER BY ' + order + ' LIMIT 101 OFFSET %(offset)s', params).fetchall()
    direction = 'ASC' if page['oldest'] else 'DESC'
    # Count and page in one snapshot, including after the last row on a page is decided.
    rows = conn.execute('''
        WITH allowed AS (''' + authorized + '''),
        filtered AS (
            SELECT a.* FROM allowed a
            LEFT JOIN department_directory d ON d.scope_key = a.department
            WHERE (%(since)s::date IS NULL OR a.expense_date >= %(since)s)
              AND (%(until)s::date IS NULL OR a.expense_date <= %(until)s)
              AND (%(state)s = 'all' OR (a.status = 'pending') = (%(state)s = 'pending'))
              AND NOT EXISTS (
                SELECT FROM unnest(%(terms)s::text[]) term
                WHERE strpos(lower(concat_ws(' ', a.applicant, a.id, a.expense_type,
                    COALESCE(d.display_name, a.department), a.description, a.amount, a.expense_date)), lower(term)) = 0
              )
        ), counts AS (SELECT count(*) AS total FROM filtered),
        start AS (SELECT total, LEAST(%(offset)s::bigint, greatest(0, total - 1) / %(limit)s * %(limit)s) AS first FROM counts)
        SELECT start.*, part.* FROM start LEFT JOIN LATERAL (
            SELECT * FROM filtered ORDER BY sort_at ''' + direction + ''', id ''' + direction + '''
            LIMIT %(limit)s OFFSET start.first
        ) part ON true ORDER BY part.sort_at ''' + direction + ''', part.id ''' + direction,
        {**params, **page}).fetchall()
    return [row for row in rows if row['id'] is not None], rows[0]['total'], rows[0]['first']


def _handled_rows(conn, user, offset, expense_type='', search='', page=None):
    # JSONB containment uses the existing steps index before inspecting the decision itself.
    identity = {'approver_id': user['id'], 'approver': user['username']}
    department_grants = sorted(department for kind, department in user['expense_grants']
                               if kind == 'department' and _has_grant(user, kind, department))
    finance_department = canonical_department(user['department']) if _has_grant(user, 'finance') else ''
    return _request_rows(conn, '''
        SELECT r.*, FALSE AS blocked, handled.position AS handled_position,
               handled.decided_at::timestamptz AS sort_at
        FROM expense_workflow_requests AS r
        CROSS JOIN LATERAL (
            SELECT item.position, item.step->>'decided_at' AS decided_at
            FROM jsonb_array_elements(r.steps) WITH ORDINALITY AS item(step, position)
            CROSS JOIN LATERAL (SELECT COALESCE(item.step->>'scope',
                CASE item.position WHEN 1 THEN 'department' ELSE 'finance' END) AS kind) AS scope
            WHERE item.step @> %(identity)s
                AND item.step->>'status' IN ('approved', 'rejected')
                AND NULLIF(item.step->>'decided_at', '') IS NOT NULL
                AND CASE scope.kind
                    WHEN 'department' THEN r.department = ANY(%(department_grants)s)
                    WHEN 'finance' THEN item.step->>'approver_department' = NULLIF(%(finance_department)s, '')
                    WHEN 'central' THEN %(central_grant)s
                    ELSE FALSE
                END
            ORDER BY decided_at DESC, item.position DESC
            LIMIT 1
        ) AS handled
        WHERE r.steps @> %(assignment)s AND r.applicant_id <> %(user_id)s
          AND (%(expense_type)s = '' OR r.expense_type = %(expense_type)s)
          AND (%(search)s = '' OR strpos(lower(concat_ws(' ', r.applicant, r.expense_date::text,
              r.description, r.id::text)), lower(%(search)s)) > 0)
    ''', {'identity': Jsonb(identity), 'assignment': Jsonb([identity]), 'user_id': user['id'],
          'department_grants': department_grants, 'finance_department': finance_department,
          'central_grant': _has_grant(user, 'central'), 'offset': offset,
          'expense_type': expense_type, 'search': search.strip()}, 'handled.decided_at DESC, r.id', page)


def _request_views(rows, user):
    keys = sorted({row['department'] for row in rows})
    names = {entry['key']: entry['name'] for entry in department_directory.display_names_for(keys)} if keys else {}
    result = []
    for row in rows:
        view = _request_view(row, user, names[row['department']], blocked=row['blocked'])
        if (position := row.get('handled_position')) is not None:
            steps = view['steps'][:position]
            view.update(handled_step=steps[-1]['sequence'], steps=steps, current_approver=None,
                        can_withdraw=False, can_decide=False)
        result.append(view)
    return result


def list_requests(actor, offset=0, view=None, *, request_id=None, expense_type='', search='', page=None):
    with job_roles.connection() as conn:
        if view == 'handled':
            _lock_grants(conn)
        user = _actor(conn, actor)
        if view == 'blocked' and user['role'] != 'admin':
            raise Forbidden('仅管理员可以查看受阻单据。')
        if view in {'assigned', 'handled'} and not _can_review(user):
            raise Forbidden('当前账号没有费用审批资格。')
        if view == 'handled':
            result = _handled_rows(conn, user, offset, expense_type, search, page)
            return _request_page(result, user, page)
        own = view is None or view == 'own'
        assigned = view is None or view == 'assigned'
        all_requests = view is None and user['role'] == 'admin'
        rows = _request_rows(conn, '''
            SELECT r.*, (r.status = 'pending' AND NOT matched.eligible) AS blocked,
              CASE WHEN %(order_by_assignment)s THEN COALESCE(
                (node.step->'reassignments'->-1->>'at')::timestamptz,
                CASE WHEN r.current_step > 1 THEN (r.steps->(r.current_step - 2)->>'decided_at')::timestamptz END,
                r.created_at
              ) ELSE r.created_at END AS sort_at
            FROM expense_workflow_requests AS r
            CROSS JOIN LATERAL (SELECT steps->(r.current_step - 1) AS step) AS node
            CROSS JOIN LATERAL (SELECT COALESCE(node.step->>'scope',
                CASE r.current_step WHEN 1 THEN 'department' ELSE 'finance' END) AS kind) AS scope
            LEFT JOIN users AS reviewer ON reviewer.id = (node.step->>'approver_id')::BIGINT
                AND reviewer.username = node.step->>'approver'
                AND reviewer.status = 'active' AND NOT reviewer.must_change_password
                AND reviewer.role = ANY(%(business_roles)s)
            LEFT JOIN expense_approver_grants AS grant_row ON grant_row.user_id = reviewer.id
                AND grant_row.kind = scope.kind
                AND grant_row.department = CASE WHEN scope.kind = 'department' THEN r.department ELSE '' END
            CROSS JOIN LATERAL (SELECT (
                grant_row.user_id IS NOT NULL AND CASE scope.kind
                    WHEN 'department' THEN EXISTS (
                        SELECT 1 FROM unnest(ARRAY[reviewer.department] || reviewer.department_ids) AS member(key)
                        WHERE COALESCE(%(aliases)s::JSONB->>btrim(member.key), btrim(member.key)) = r.department
                    )
                    WHEN 'finance' THEN COALESCE(%(aliases)s::JSONB->>btrim(reviewer.department),
                                                  btrim(reviewer.department)) = node.step->>'approver_department'
                        AND btrim(reviewer.department) <> ''
                    ELSE true END
                ) AS eligible) AS matched
            WHERE (%(request_id)s::text IS NULL OR r.id = %(request_id)s)
              AND (%(all_requests)s OR (%(own)s AND r.applicant_id = %(user_id)s)
                OR (%(assigned)s AND r.status = 'pending' AND matched.eligible AND reviewer.id = %(user_id)s
                    AND r.applicant_id <> %(user_id)s)
                OR (%(blocked)s AND r.status = 'pending' AND NOT matched.eligible))
        ''', {'user_id': user['id'], 'aliases': Jsonb(department_aliases()), 'own': own, 'assigned': assigned,
              'blocked': view == 'blocked', 'all_requests': all_requests, 'offset': offset,
              'business_roles': sorted(BUSINESS_ROLES),
              'request_id': request_id, 'order_by_assignment': view == 'assigned'},
            "(r.status = 'pending') DESC, sort_at DESC, r.created_at DESC, r.id", page)
    return _request_page(rows, user, page)


def _request_page(result, user, page):
    if page is None:
        return _request_views(result, user)
    rows, total, offset = result
    next_offset = offset + len(rows)
    return {'requests': _request_views(rows, user), 'total': total, 'offset': offset,
            'next_offset': next_offset if next_offset < total else None}


def applicant_decisions(actor, request_id=None):
    """Read only the applicant's own completed steps, including intermediate approvals."""
    with job_roles.connection() as conn:
        user = _actor(conn, actor)
        return conn.execute('''
            SELECT id, expense_type, amount, steps FROM expense_workflow_requests
            WHERE applicant_id = %s AND (%s::text IS NULL OR id = %s)
              AND (current_step > 1 OR status IN ('approved','rejected','withdrawn')
                   OR steps->0 ? 'reassignments')
        ''', (user['id'], request_id, request_id)).fetchall()


def read_request(actor, request_id):
    rows = list_requests(actor, request_id=request_id)
    if not rows:
        raise job_roles.Missing('无法查看这份费用单据。')
    return {**rows[0], "can_decide": False, "can_withdraw": False}


def read_submission(actor, idempotency_key):
    with job_roles.connection() as conn:
        user = _actor(conn, actor)
        row = conn.execute('SELECT * FROM expense_workflow_requests WHERE applicant_id = %s AND idempotency_key = %s',
                           (user['id'], idempotency_key)).fetchone()
        if row is None:
            raise job_roles.Missing('暂未查到这次提交的单据。')
        return _view(conn, row, user)


def _approval_path(conn, department):
    if not department:
        raise ApprovalUnavailable('你的账号还没有主部门，请联系管理员设置主部门。')
    process = conn.execute('''
        SELECT process.mode, process.approver, process.approver_id, process.revision,
               reviewer.approver AS department_approver, reviewer.approver_id AS department_approver_id
        FROM expense_workflow_process AS process
        LEFT JOIN expense_workflow_department_reviewers AS reviewer ON reviewer.department = %s
    ''', (department,)).fetchone()
    if not process or process['mode'] != 'department':
        raise ApprovalUnavailable('还没有设置财务复核人，请联系管理员设置。')
    if process['department_approver_id'] is None:
        raise ApprovalUnavailable('你的部门还没有一审人，请联系管理员指定。')
    return [
        (process['department_approver'], process['department_approver_id'], 'department'),
        (process['approver'], process['approver_id'], 'finance'),
    ], process['revision']


def submit(actor, *, amount, expense_type, expense_date, description, idempotency_key, attachment_ids=()):
    expense_type, description = expense_type.strip(), description.strip()
    if not expense_type or not description:
        raise ValueError('请填写费用类型和用途说明。')
    with job_roles.connection() as conn:
        _lock_grants(conn)
        user = _actor(conn, actor)
        department = canonical_department(user['department'])
        identity = (user['id'], idempotency_key)
        prior = conn.execute('SELECT * FROM expense_workflow_requests WHERE applicant_id = %s AND idempotency_key = %s', identity).fetchone()
        if prior:
            return _existing_request(conn, prior, user, (amount, expense_type, expense_date, description), attachment_ids), False
        path, revision = _approval_path(conn, department)
        steps = []
        for sequence, (username, approver_id, scope) in enumerate(path, 1):
            approver = _user(conn, username)
            step = {'sequence': sequence, 'approver': username, 'approver_id': approver_id, 'scope': scope,
                    'status': 'pending' if sequence == 1 else 'waiting', 'note': '', 'decided_at': None,
                    'approver_department': canonical_department(approver['department']) if approver else ''}
            if not _eligible(approver, step, department):
                role = '部门一审人' if scope == 'department' else '财务复核人'
                raise ApprovalUnavailable(f'{role}目前无法审批，请联系管理员重新指定。')
            if user['id'] == approver['id']:
                raise ApprovalUnavailable('你不能审批自己的申请，请联系管理员另选审批人。')
            steps.append(step)
        inserted = conn.execute('''
            INSERT INTO expense_workflow_requests (id, applicant_id, applicant, department, idempotency_key,
                amount, expense_type, expense_date, description, status, current_step, rule_revision, steps)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'pending',1,%s,%s)
            ON CONFLICT (applicant_id, idempotency_key) DO NOTHING RETURNING *
        ''', (uuid4().hex, user['id'], actor.username, department, idempotency_key, amount, expense_type,
              expense_date, description, revision, Jsonb(steps))).fetchone()
        if inserted is None:
            prior = conn.execute('SELECT * FROM expense_workflow_requests WHERE applicant_id = %s AND idempotency_key = %s', identity).fetchone()
            return _existing_request(conn, prior, user, (amount, expense_type, expense_date, description), attachment_ids), False
        attachments.bind(conn, user['id'], inserted['id'], attachment_ids)
        return _view(conn, inserted, user), True


def _existing_request(conn, row, user, payload, attachment_ids):
    files = conn.execute('SELECT id FROM expense_attachments WHERE request_id=%s ORDER BY position', (row['id'],)).fetchall()
    if ([item['id'] for item in files] != list(attachment_ids)
            or tuple(row[key] for key in ('amount', 'expense_type', 'expense_date', 'description')) != payload):
        raise job_roles.Conflict('该提交编号已用于另一份申请，请重新提交。')
    return _view(conn, row, user)


def decide(actor, request_id, *, decision, expected_step, note):
    note = note.strip()
    with job_roles.connection() as conn:
        _lock_grants(conn)
        user = _actor(conn, actor)
        row = conn.execute('SELECT * FROM expense_workflow_requests WHERE id = %s FOR UPDATE', (request_id,)).fetchone()
        if row is None:
            raise job_roles.Missing('申请不存在。')
        steps = row['steps']
        current = steps[row['current_step'] - 1]
        withdrawing = decision == 'withdraw'
        if withdrawing:
            entitled = row['applicant_id'] == user['id']
        else:
            entitled = row['applicant_id'] != user['id'] and _eligible(user, current, row['department'])
        if not entitled:
            raise Forbidden('该申请当前不由此账号处理。')
        if row['status'] != 'pending' or expected_step != row['current_step']:
            raise job_roles.Conflict('申请已处理或进入下一环节，请重新读取。')
        if decision == 'reject' and not note:
            raise ValueError('请写明驳回理由。')
        final_status = {'approve': 'approved', 'reject': 'rejected', 'withdraw': 'withdrawn'}[decision]
        current.update(status=final_status, note=note, decided_at=datetime.now(timezone.utc).isoformat())
        next_step = row['current_step']
        if decision == 'approve' and next_step < len(steps):
            following = steps[next_step]
            following['status'] = 'pending'
            next_step += 1
            final_status = 'pending'
        elif final_status in {'rejected', 'withdrawn'}:
            for future in steps[next_step:]:
                future['status'] = 'skipped'
        updated = conn.execute('UPDATE expense_workflow_requests SET steps = %s, status = %s, current_step = %s '
                               'WHERE id = %s RETURNING *', (Jsonb(steps), final_status, next_step, request_id)).fetchone()
        return _view(conn, updated, user)


def reassign(actor, request_id, *, approver, expected_step, expected_approver, note):
    note = note.strip()
    if not note:
        raise ValueError('请填写改派原因。')
    with job_roles.connection() as conn:
        _lock_grants(conn)
        job_roles.verify_actor(conn, actor)
        user = _actor(conn, actor)
        row = conn.execute('SELECT * FROM expense_workflow_requests WHERE id = %s FOR UPDATE', (request_id,)).fetchone()
        if row is None:
            raise job_roles.Missing('申请不存在。')
        steps = row['steps']
        step = steps[row['current_step'] - 1]
        previous = step['approver']
        if row['status'] != 'pending' or expected_step != row['current_step'] or previous != expected_approver:
            raise job_roles.Conflict('单据状态或审批人已变化，请重新读取。')
        if _eligible(_user(conn, previous), step, row['department']):
            raise job_roles.Conflict('当前审批人仍可处理该单据。')
        replacement = _user(conn, approver)
        kind = _step_kind(step)
        department = row['department'] if kind == 'department' else ''
        if not _has_grant(replacement, kind, department):
            raise ValueError('候选人须具备当前环节及部门范围的审批授权。')
        if replacement['id'] == row['applicant_id'] or any(
                item is not step and item['approver_id'] == replacement['id'] for item in steps):
            raise ValueError('改派人选不能是申请人或同一单据的另一环节审批人。')
        step.setdefault('reassignments', []).append({'from': previous, 'to': approver, 'by': actor.username,
                                                    'note': note, 'at': datetime.now(timezone.utc).isoformat()})
        step.update(approver=approver, approver_id=replacement['id'],
                    approver_department=canonical_department(replacement['department']))
        updated = conn.execute('UPDATE expense_workflow_requests SET steps = %s WHERE id = %s RETURNING *',
                               (Jsonb(steps), request_id)).fetchone()
        return _view(conn, updated, user), previous
