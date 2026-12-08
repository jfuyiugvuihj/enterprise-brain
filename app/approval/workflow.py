"""In-site expense submissions and explicit, versioned reviewer assignments."""

from datetime import datetime, timezone
from uuid import uuid4

from psycopg.types.json import Jsonb

from app.common import department_directory, job_roles
from app.common.departments import canonical_department
from app.common.permissions import ACTION_APPROVE, permissions_for_role


class Forbidden(PermissionError):
    pass


def _user(conn, username):
    return conn.execute('SELECT id, username, role, department, department_ids, status, auth_version, '
                        'must_change_password FROM users WHERE username = %s FOR SHARE', (username,)).fetchone()


def _active(user):
    return user and user['status'] == 'active' and not user['must_change_password']


def _actor(conn, actor):
    user = _user(conn, actor.username)
    if not _active(user) or user['auth_version'] != actor.auth_version or user['role'] != actor.role:
        raise Forbidden('账号或权限已变化，请重新登录。')
    return user


def _approval_role(user):
    return _active(user) and ACTION_APPROVE in permissions_for_role(user['role'])


def _department_keys(user):
    return {canonical_department(key) for key in (user['department'], *user['department_ids'])} - {''}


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
    approvers = [
        {'username': row['username'], 'role': row['role'], 'department': canonical_department(row['department']),
         'department_ids': sorted(_department_keys(row))}
        for row in users if _approval_role(row)
    ]
    return {'departments': department_directory.list_departments(), 'rules': [_rule_view(row) for row in rules],
            'approvers': approvers, 'process': process, 'department_reviewers': reviewers}


def _known_department(department):
    valid = {entry['key'] for entry in department_directory.list_departments()}
    if department not in valid:
        raise ValueError('请选择有效的申请部门。')
    return canonical_department(department)


def save_rule(actor, *, department, first_approver, second_approver, threshold, expected_revision):
    department = _known_department(department)
    if first_approver == second_approver:
        raise ValueError('两级审批人须为不同账号。')
    with job_roles.connection() as conn:
        job_roles.verify_actor(conn, actor)
        conn.execute('LOCK TABLE expense_workflow_rules IN SHARE ROW EXCLUSIVE MODE')
        first = _user(conn, first_approver)
        second = _user(conn, second_approver)
        if not _approval_role(first) or department not in _department_keys(first):
            raise ValueError('第一审批人须为申请部门的有效审批账号。')
        if not _approval_role(second) or not canonical_department(second['department']):
            raise ValueError('第二审批人须为已设置主部门的有效审批账号。')
        existing = conn.execute('SELECT revision FROM expense_workflow_rules WHERE department = %s', (department,)).fetchone()
        if expected_revision != (existing['revision'] if existing else 0):
            raise job_roles.Conflict('该部门审批规则已更新，请重新读取。')
        row = conn.execute('''
            INSERT INTO expense_workflow_rules (department, first_approver_id, first_approver,
                second_approver_id, second_approver, threshold, revision) VALUES (%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (department) DO UPDATE SET first_approver_id=EXCLUDED.first_approver_id,
                first_approver=EXCLUDED.first_approver, second_approver_id=EXCLUDED.second_approver_id,
                second_approver=EXCLUDED.second_approver, threshold=EXCLUDED.threshold, revision=EXCLUDED.revision
            RETURNING *
        ''', (department, first['id'], first_approver, second['id'], second_approver, threshold, expected_revision + 1)).fetchone()
        return _rule_view(row)


def save_process(actor, *, mode, approver, expected_revision):
    with job_roles.connection() as conn:
        job_roles.verify_actor(conn, actor)
        conn.execute('LOCK TABLE expense_workflow_process IN SHARE ROW EXCLUSIVE MODE')
        current = conn.execute('SELECT revision FROM expense_workflow_process').fetchone()
        if expected_revision != (current['revision'] if current else 0):
            raise job_roles.Conflict('企业审批流程已更新，请重新读取。')
        user = _user(conn, approver)
        if not _approval_role(user):
            raise ValueError('请选择具备审批权限的有效账号。')
        if mode == 'department':
            if not canonical_department(user['department']):
                raise ValueError('请为财务复核人的账号设置主部门。')
            duplicate = conn.execute('SELECT 1 FROM expense_workflow_department_reviewers WHERE approver_id = %s LIMIT 1',
                                     (user['id'],)).fetchone()
            if duplicate:
                raise ValueError('该账号已负责部门一审，请另选一位财务复核人。')
        return conn.execute('''
            INSERT INTO expense_workflow_process (mode, approver, approver_id, revision)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (singleton) DO UPDATE SET mode = EXCLUDED.mode, approver = EXCLUDED.approver,
                approver_id = EXCLUDED.approver_id, revision = EXCLUDED.revision
            RETURNING mode, approver, revision
        ''', (mode, approver, user['id'], expected_revision + 1)).fetchone()


def save_department_reviewer(actor, *, department, approver, expected_revision):
    department = _known_department(department)
    with job_roles.connection() as conn:
        job_roles.verify_actor(conn, actor)
        conn.execute('LOCK TABLE expense_workflow_process IN SHARE ROW EXCLUSIVE MODE')
        current = conn.execute('SELECT revision FROM expense_workflow_department_reviewers WHERE department = %s',
                               (department,)).fetchone()
        if expected_revision != (current['revision'] if current else 0):
            raise job_roles.Conflict('部门一审人员已更新，请重新读取。')
        user = _user(conn, approver)
        if not _approval_role(user) or department not in _department_keys(user):
            raise ValueError('第一审批人须为申请部门的有效审批账号。')
        process = conn.execute('SELECT mode, approver_id FROM expense_workflow_process').fetchone()
        if process and process['mode'] == 'department' and process['approver_id'] == user['id']:
            raise ValueError('请另选一位部门一审人，财务复核由不同账号处理。')
        return conn.execute('''
            INSERT INTO expense_workflow_department_reviewers (department, approver, approver_id, revision)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (department) DO UPDATE SET approver = EXCLUDED.approver,
                approver_id = EXCLUDED.approver_id, revision = EXCLUDED.revision
            RETURNING department, approver, revision
        ''', (department, approver, user['id'], expected_revision + 1)).fetchone()


def _eligible(user, step, department):
    if not _approval_role(user) or user['id'] != step['approver_id']:
        return False
    if step.get('scope') == 'central':
        return True
    if step['sequence'] == 1:
        return department in _department_keys(user)
    return canonical_department(user['department']) == step['approver_department']


def _request_view(row, user, department_name):
    steps = row['steps']
    current = steps[row['current_step'] - 1]
    pending = row['status'] == 'pending'
    fields = ('id', 'department', 'applicant', 'amount', 'expense_type', 'expense_date', 'description',
              'status', 'current_step', 'created_at', 'rule_revision')
    return {**{field: row[field] for field in fields}, 'department_name': department_name,
            'steps': [{key: step.get(key) for key in ('sequence', 'approver', 'scope', 'status', 'note', 'decided_at')}
                      for step in steps],
            'current_approver': current['approver'] if pending else None,
            'can_withdraw': pending and row['applicant_id'] == user['id'],
            'can_decide': pending and row['applicant_id'] != user['id'] and _eligible(user, current, row['department'])}


def _view(row, user):
    return _request_view(row, user, department_directory.display_name_for(row['department']))


def list_requests(actor, offset=0):
    with job_roles.connection() as conn:
        user = _actor(conn, actor)
        if user['role'] == 'admin':
            rows = conn.execute("SELECT * FROM expense_workflow_requests "
                                "ORDER BY (status = 'pending') DESC, created_at DESC, id LIMIT 101 OFFSET %s",
                                (offset,)).fetchall()
        else:
            rows = conn.execute('''
                SELECT * FROM expense_workflow_requests WHERE applicant_id = %s
                    OR (%s AND steps @> %s::jsonb AND EXISTS (
                        SELECT 1 FROM jsonb_array_elements(steps) AS item(step)
                        WHERE step->>'approver_id' = %s
                          AND step->>'status' IN ('pending', 'approved', 'rejected', 'withdrawn')
                          AND ((step->>'scope' = 'central')
                               OR (step->>'sequence' = '1' AND department = ANY(%s))
                               OR (step->>'sequence' = '2' AND step->>'approver_department' = %s))
                    ))
                ORDER BY (status = 'pending' AND steps->(current_step - 1)->>'approver_id' = %s) DESC,
                         (status = 'pending') DESC, created_at DESC, id LIMIT 101 OFFSET %s
            ''', (user['id'], bool(_approval_role(user)), Jsonb([{'approver_id': user['id']}]),
                  str(user['id']), sorted(_department_keys(user)), canonical_department(user['department']),
                  str(user['id']), offset)).fetchall()
    keys = sorted({row['department'] for row in rows})
    names = {entry['key']: entry['name'] for entry in department_directory.display_names_for(keys)} if keys else {}
    return [_request_view(row, user, names[row['department']]) for row in rows]


def read_submission(actor, idempotency_key):
    with job_roles.connection() as conn:
        user = _actor(conn, actor)
        row = conn.execute('SELECT * FROM expense_workflow_requests WHERE applicant_id = %s AND idempotency_key = %s',
                           (user['id'], idempotency_key)).fetchone()
    if row is None:
        raise job_roles.Missing('暂未查到这次提交的单据。')
    return _view(row, user)


def _approval_path(conn, department, amount):
    process = conn.execute('''
        SELECT process.mode, process.approver, process.approver_id, process.revision,
               reviewer.approver AS department_approver, reviewer.approver_id AS department_approver_id
        FROM expense_workflow_process AS process
        LEFT JOIN expense_workflow_department_reviewers AS reviewer ON reviewer.department = %s
    ''', (department,)).fetchone()
    if process and process['mode'] == 'central':
        return [(process['approver'], process['approver_id'], 'central')], process['revision']
    if not department:
        raise ValueError('请先联系管理员设置主部门。')
    if process:
        if process['department_approver_id'] is None:
            raise job_roles.Conflict('该部门尚未指定第一审批人，请联系管理员。')
        return [
            (process['department_approver'], process['department_approver_id'], 'department'),
            (process['approver'], process['approver_id'], 'finance'),
        ], process['revision']
    rule = conn.execute('SELECT * FROM expense_workflow_rules WHERE department = %s', (department,)).fetchone()
    if not rule:
        raise job_roles.Conflict('该部门尚未配置费用审批，请联系管理员。')
    path = [(rule['first_approver'], rule['first_approver_id'], 'department')]
    if amount >= rule['threshold']:
        path.append((rule['second_approver'], rule['second_approver_id'], 'finance'))
    return path, rule['revision']


def submit(actor, *, amount, expense_type, expense_date, description, idempotency_key):
    expense_type, description = expense_type.strip(), description.strip()
    if not expense_type or not description:
        raise ValueError('请填写费用类型和用途说明。')
    with job_roles.connection() as conn:
        user = _actor(conn, actor)
        department = canonical_department(user['department'])
        identity = (user['id'], idempotency_key)
        prior = conn.execute('SELECT * FROM expense_workflow_requests WHERE applicant_id = %s AND idempotency_key = %s', identity).fetchone()
        if prior:
            return _existing_request(prior, user, (amount, expense_type, expense_date, description)), False
        path, revision = _approval_path(conn, department, amount)
        steps = []
        for sequence, (username, approver_id, scope) in enumerate(path, 1):
            approver = _user(conn, username)
            step = {'sequence': sequence, 'approver': username, 'approver_id': approver_id, 'scope': scope,
                    'status': 'pending' if sequence == 1 else 'waiting', 'note': '', 'decided_at': None,
                    'approver_department': canonical_department(approver['department']) if approver else ''}
            if not _eligible(approver, step, department):
                raise job_roles.Conflict('审批人当前不可用，请联系管理员调整规则。')
            if user['id'] == approver['id']:
                raise job_roles.Conflict('申请人不能审批自己的单据，请联系管理员调整规则。')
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
            return _existing_request(prior, user, (amount, expense_type, expense_date, description)), False
    return _view(inserted, user), True


def _existing_request(row, user, payload):
    if tuple(row[key] for key in ('amount', 'expense_type', 'expense_date', 'description')) != payload:
        raise job_roles.Conflict('该提交编号已用于另一份申请，请重新提交。')
    return _view(row, user)


def decide(actor, request_id, *, decision, expected_step, note):
    note = note.strip()
    with job_roles.connection() as conn:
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
            if not _eligible(_user(conn, following['approver']), following, row['department']):
                raise job_roles.Conflict('下一位审批人当前不可用，请通知申请人撤回后重新提交。')
            following['status'] = 'pending'
            next_step += 1
            final_status = 'pending'
        elif final_status in {'rejected', 'withdrawn'}:
            for future in steps[next_step:]:
                future['status'] = 'skipped'
        updated = conn.execute('UPDATE expense_workflow_requests SET steps = %s, status = %s, current_step = %s '
                               'WHERE id = %s RETURNING *', (Jsonb(steps), final_status, next_step, request_id)).fetchone()
    return _view(updated, user)
