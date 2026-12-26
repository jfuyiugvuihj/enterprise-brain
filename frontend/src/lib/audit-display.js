import { auditOperationName, auditOperationResult, auditResourceLabel, auditActorName } from './auditEvents'
import { ERROR_CODES, errorText } from './errcodes'
import { diagnosticTime } from './diagnostic-time'

const statuses = {
  open: '待处理', acknowledged: '已确认收到', closed: '已关闭', pending: '待审批',
  approved: '已通过', rejected: '已驳回', withdrawn: '已撤回', active: '已启用', disabled: '已停用',
}
const roles = { admin: '管理员', manager: '部门负责人', staff: '普通员工', auditor: '审计员' }
const reasons = {
  authentication_required: '需要先登录才能操作。', clearance_insufficient: '当前账号权限不足。',
  permission_denied: '当前账号权限不足。', source_scope_denied: '这个账号无权使用相关资料。',
  department_scope_denied: '操作对象超出了这个账号可查看的部门范围。',
  expense_approval_reviewer_denied: '当前账号未获授权处理这张单据。',
}
export function description(row) {
  if (row.reason?.endsWith('_notification')) return '这里记录的是通知状态，不能据此判断业务是否办完。'
  if (row.reason === 'operation_document_source') return '这份资料出现在回答的依据列表中。不能据此判断用户是否打开了原文。'
  if (row.catalogFilter) return '系统整理资料列表时，按权限隐藏了这份资料。这条记录不能说明用户主动打开过它。'
  if (row.reason === 'authentication_required' && row.credential === 'invalid') return '登录状态无法验证。'
  if (row.outcomeRaw === 'confirmed') return '用户已确认，实际执行结果单独记录。'
  if (row.reason === 'operation_execution_result' && row.outcomeRaw === 'failed') {
    const code = row.after.error_code
    if (code === 'internal_error') return '系统处理时遇到异常。已确认执行，但这次任务没有完成。'
    if (Object.hasOwn(ERROR_CODES, code)) return errorText(code)
  }
  if (Object.hasOwn(reasons, row.reason)) return reasons[row.reason]
  if (['denied', 'failed', 'failure'].includes(row.outcomeRaw)) return '原记录没有说明具体原因。'
  if (auditOperationResult(row) === '访问获准') return '只记录了权限检查通过，无法据此判断后续操作是否完成。'
  return ''
}

const reviewStates = { pending:'待核实', normal:'已核实正常', resolved:'已处理', '':'未核实' }
export function changes(snapshot, action) {
  const details = []
  const visibility = { private:'未向全企业共享，实际可见范围取决于部门、密级和权限', enterprise_shared:'企业共享', department_shared:'部门共享' }
  if (Object.hasOwn(visibility, snapshot.visibility)) details.push(visibility[snapshot.visibility])
  if (snapshot.deleted === true) details.push('已删除')
  if (snapshot.username && typeof snapshot.enabled === 'boolean') {
    details.push(snapshot.username + (snapshot.enabled ? ' 获得' : ' 取消') + (snapshot.kind === 'department' ? '部门一审资格' : '财务复核资格'))
  }
  if (snapshot.job_role_id) details.push('岗位尾号 ' + String(snapshot.job_role_id).slice(-8))
  if (snapshot.department_ids?.type === 'list') details.push('归属 ' + snapshot.department_ids.length + ' 个部门')
  if (snapshot.original && snapshot.note) details.push(snapshot.note)
  const outcomes = { failed: '执行失败', completed: '执行完成', cancelled: '已取消', rejected: '已拒绝' }
  if (Object.hasOwn(outcomes, snapshot.execution_status)) details.push(outcomes[snapshot.execution_status])
  if (action === 'audit:review' && Object.hasOwn(reviewStates, snapshot.status)) details.push(reviewStates[snapshot.status])
  else if (Object.hasOwn(statuses, snapshot.status)) details.push(statuses[snapshot.status])
  if (Object.hasOwn(roles, snapshot.role)) details.push(roles[snapshot.role])
  const labels = { name:'名称', assignee:'负责人', approver:'审批人', revision:'版本', rule_revision:'规则版本' }
  for (const [key, label] of Object.entries(labels)) {
    const value = snapshot[key]
    if ((typeof value === 'string' && value.trim()) || Number.isFinite(value)) details.push(label + '　' + value)
  }
  if (Number.isInteger(snapshot.step)) details.push('审批步骤 ' + snapshot.step)
  return details.join(' · ') || '未记录'
}

export function subject(row) {
  if (row.document) return row.document + (row.version ? ' · 第 ' + row.version + ' 版' : '')
  if (row.confirmation) return '智能助手待确认操作 · 尾号 ' + row.confirmation.slice(-8)
  if (row.reason === 'expense_approval_grant_updated' && row.after.username) {
    return row.after.username + (row.after.kind === 'department' ? ' · 部门一审' : ' · 财务复核')
  }
  if (row.action === 'resource:delete' && row.before.filename) return row.before.filename
  if (row.reason.startsWith('operation_')) return '智能助手待确认操作'
  if (['resource:download','resource:delete'].includes(row.action) && /^[a-f0-9]{32}$/i.test(row.resource)) return '资料尾号 ' + row.resource.slice(-8)
  if (row.reason === 'audit_review_recorded') return (row.after.title || '操作核实') + ' · 尾号 ' + row.resource.slice(-8)
  if (row.alertId) return '异常提醒 ' + row.alertId
  if (/^[a-f0-9]{32}$/i.test(row.resource) && row.reason.startsWith('expense_approval_')) return '费用申请 · 尾号 ' + row.resource.slice(-8)
  return auditResourceLabel(row.resource) || '未记录具体对象'
}

// The export uses the same allowlisted fields as the detail screen, never raw event payloads.
export function exportAudit(rows) {
  const header = ['时间','操作人','所属部门','操作','对象','结果','处理前','处理后','说明','记录编号']
  const values = rows.map(row => [diagnosticTime(row.timestamp, row.stampText), auditActorName(row.username, row.role),
    row.actorDepartments, auditOperationName(row), subject(row), auditOperationResult(row),
    changes(row.before, row.action), changes(row.after, row.action), description(row), row.eventId])
  const quote = value => {
    let text = String(value || '未记录')
    if (/^\s*[=+@-]/.test(text)) text = "'" + text
    return '"' + text.replaceAll('"', '""') + '"'
  }
  const csv = [header, ...values].map(row => row.map(quote).join(',')).join('\r\n')
  const url = URL.createObjectURL(new Blob(['\uFEFF', csv], { type: 'text/csv;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url
  link.download = '操作记录-本页' + rows.length + '条.csv'
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 10000)
}
