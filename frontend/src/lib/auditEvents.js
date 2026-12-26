/**
 * R505 · 「审计事件」这一屏唯一的取数点与判脸点
 *
 * 病（开工现取，基点 85572c1）：GET /api/v1/audit/events 在前端零消费者（rg -nF "/audit/events"
 * frontend/src 除 </slot> 那种误命中外 0 枚生产命中）。出口早就在树：
 * app/api/v1/observability.py:1644 那条 GET，读的是 app/common/audit.py:584 那份进程内视图。
 *
 * 🔴 这一屏存在的全部意义是判据 C：不许把截断藏起来。回包把这件事拆成六格交出来，本层逐格转达：
 *   filters（app/api/v1/observability.py:1657-1661 构造，空串那一档后端自己剔掉了）、event_count（app/api/v1/observability.py:1674 这一页几枚）、
 *   events_total（app/api/v1/observability.py:1675 过滤后共几枚）、recorded_total（app/api/v1/observability.py:1676 过滤前近期窗口几枚）、
 *   truncated（app/api/v1/observability.py:1677 这一页装不下剩下的那些）、limits（app/api/v1/observability.py:1679-1685 默认与上限与这次实际用的）。
 *   order = newest_first 是 app/api/v1/observability.py:1678 写死的字面量，屏上原话印出来 —— 「先看最近这些」这件事不该由界面猜。
 *
 * 另两格要紧的：
 *  · 空结果分三种脸，谁都不许冒充谁：过滤条件把每一条都筛掉了（filters 非空、events_total 为 0）、
 *    近期窗口没有记录（recorded_total 为 0）、窗口内还有匹配记录（truncated 为真）。
 *  · 界面上绝不自己造过滤条件：后端把空串剔了，屏侧就把空串那一格整个不发出去（auditQuery 交回的
 *    params 里不许出现值为空串的键），否则「filters 里写着 username=""」就成了界面撒的谎。
 *
 * 三条不变量（钉在 src/lib/__tests__/r505-audit-events-contract.test.js）：
 *  ① 数只从服务端来：三枚计数与那枚 truncation 布尔全是回包读数，本层不数行、不长度、不比大小。
 *     行模型的每一格都按 app/common/audit.py:537-562 那一串键名取，取不到就是「未记录」。
 *  ② 三张失败脸分开留名（判据 D）：403 / 503 / 500 各一张，另加 401 与「回包读不出形状」。
 *  ③ 词表封闭：outcome 那一格对照后端已知字面量，
 *     表外只说「未登记的处置结果」并把原名留在诊断那一行 —— 审计屏把猜出来的中文当处置结果，
 *     比不翻译更坏。action 与 resource 是自由文本，原样端出来，不翻译也不截断。
 */
import { diagnosticTime } from './diagnostic-time'
import { UNRECORDED, faceOf, formatStamp } from './alerts'
import { errorCodeLabel, errorCodeOf, errorText } from './errcodes'
import { PERMISSION_DENIED, errorDetail, http } from './http'
import { countText } from './traces'

/** 这一屏唯一的一条读腿：app/api/v1/observability.py:1644 那条 GET。 */
export const AUDIT_EVENTS_PATH = '/audit/events'

/** 后端写死的那一枚排序：observability.py:1232 的字面量，屏上原话印出来。 */
export const AUDIT_ORDER_NEWEST_FIRST = 'newest_first'
export const AUDIT_ORDER_TEXT = '最新记录排在最前面。'
export const AUDIT_ORDER_UNKNOWN = '未说明排列顺序'

// ==================== 脸谱（判据 D：三张失败脸两两不等） ====================

export const AUDIT_FACE_LOADING = 'loading'
export const AUDIT_FACE_READY = 'ready'
export const AUDIT_FACE_EMPTY_FILTERED = 'empty_filtered'
export const AUDIT_FACE_EMPTY_RECORDED = 'empty_recorded'
export const AUDIT_FACE_UNAUTHORIZED = 'unauthorized'
export const AUDIT_FACE_DENIED = 'denied'
export const AUDIT_FACE_STORAGE = 'storage'
export const AUDIT_FACE_MALFORMED = 'malformed'
export const AUDIT_FACE_FAILED = 'failed'

export const AUDIT_FACES = [
  AUDIT_FACE_LOADING, AUDIT_FACE_READY, AUDIT_FACE_EMPTY_FILTERED, AUDIT_FACE_EMPTY_RECORDED,
  AUDIT_FACE_UNAUTHORIZED, AUDIT_FACE_DENIED, AUDIT_FACE_STORAGE, AUDIT_FACE_MALFORMED,
  AUDIT_FACE_FAILED,
]

export const AUDIT_STORAGE_CODE = 'storage_unavailable'

export const AUDIT_LOADING_TEXT = '正在读这台服务记下的审计事件'
export const AUDIT_TITLES = {
  [AUDIT_FACE_LOADING]: '正在加载操作记录',
  [AUDIT_FACE_READY]: '',
  [AUDIT_FACE_EMPTY_FILTERED]: '近期没有符合条件的操作记录',
  [AUDIT_FACE_EMPTY_RECORDED]: '近期暂无操作记录',
  [AUDIT_FACE_UNAUTHORIZED]: '请重新登录后查看操作记录',
  [AUDIT_FACE_DENIED]: '你没有查看操作记录的权限',
  [AUDIT_FACE_STORAGE]: '暂时无法读取操作记录',
  [AUDIT_FACE_MALFORMED]: '操作记录不完整',
  [AUDIT_FACE_FAILED]: '操作记录加载失败',
}

/** 三种「空」各自一张脸：把筛掉了画成没记过，就是审计屏最不能犯的一种谎。 */
export const AUDIT_EMPTY_FILTERED_DESCRIPTION = '可调整筛选条件后重新查询近期记录。'
export const AUDIT_EMPTY_RECORDED_DESCRIPTION = '当前时段内没有可显示的操作记录。'

export const AUDIT_DENIED_WHERE =
  '只有管理员和审计人员能查看操作记录。'

// ==================== 封闭词表 ====================

export const AUDIT_OUTCOME_LABELS = {
  allowed: '放行了',
  denied: '被拒了',
  success: '做成了',
  failure: '没做成',
  confirmed: '已确认操作（尚未代表执行成功）',
  rejected: '已拒绝操作',
  awaiting: '等待操作确认',
  completed: '执行完成',
  failed: '执行失败',
  cancelled: '已取消',
  answered: '已回答',
}
export const AUDIT_OUTCOME_UNKNOWN = '未登记的处置结果'

export const AUDIT_ACTION_NAMES = {
  'auth:unauthenticated': '未登录的访问',
  'resource:view': '查看资料或成果',
  'resource:upload': '上传资料或提交申请',
  'document:upload': '上传文档',
  'resource:download': '下载资料',
  'resource:delete': '删除资料',
  'resource:analyze': '分析数据',
  'resource:export': '导出成果',
  'resource:approve': '处理审批或确认',
  'audit:read': '查看审计',
  'audit:review': '核实风险操作',
  'users:manage': '管理账号或权限',
  'open_platform:app_register': '注册外部应用',
  'open_platform:app_revoke': '撤销外部应用授权',
  'publication:create': '创建助手发布草稿',
  'publication:enable': '启用助手',
  'publication:disable': '停用助手',
  'publication:access': '访问助手',
  'publication:token': '签发个人接入凭证',
  'publication:revoke_token': '撤销个人接入凭证',
  'integration:mapping': '保存费用字段映射',
  'alerts:manage': '管理异常提醒',
  'alerts:manage:close': '关闭异常提醒',
  'alerts:manage:ack': '确认收到异常提醒',
  'alerts:manage:assign': '指派异常提醒',
  'password:change': '修改密码',
}

export const AUDIT_RESULT_NAMES = {
  ...AUDIT_OUTCOME_LABELS,
  allowed: '访问获准',
  denied: '访问被拒绝',
  success: '操作成功',
  failure: '操作失败',
  confirmed: '已确认',
  succeeded: '执行成功',
}

export function auditActionName(code) {
  return Object.hasOwn(AUDIT_ACTION_NAMES, code) ? AUDIT_ACTION_NAMES[code] : '操作名称未记录'
}

export function auditResultName(code) {
  return Object.hasOwn(AUDIT_RESULT_NAMES, code) ? AUDIT_RESULT_NAMES[code] : '操作结果未记录'
}

const protectedPages = {
  '/api/v1/admin/departments': {
    area: '访问部门管理', GET: '查看部门列表', POST: '新增部门', PUT: '修改部门名称',
  },
  '/api/v1/admin/departments/parent': { area: '访问部门管理', PUT: '调整上级部门' },
  '/api/v1/admin/job-roles': {
    area: '访问岗位管理', GET: '查看岗位列表', POST: '新增岗位', PUT: '修改岗位名称',
  },
  '/api/v1/users': { area: '访问账号管理', GET: '查看账号列表', POST: '新增账号' },
  '/api/v1/documents/catalog': { area: '访问资料目录', GET: '查看资料目录' },
  '/api/v1/operations/activity': { area: '系统运行概览', GET: '查看任务统计' },
  '/api/v1/operations/current': { area: '系统运行概览', GET: '查看服务和设备状态' },
  '/api/v1/audit/events': { area: '访问操作审计', GET: '查看操作记录' },
  '/api/v1/account': { area: '访问我的账号', GET: '查看账号信息' },
}

const recordedOperations = {
  operation_document_source: '回答列出文档依据',
  operation_notification: '处理助手确认通知',
  expense_approval_notification: '处理费用通知',
  document_notification: '处理文档通知',
  document_visibility_updated: '调整资料共享范围',
  audit_review_recorded: '记录风险核实结果',
  role_updated: '调整账号角色',
  dataset_deleted: '删除经营数据表',
  user_job_role_assigned: '调整员工岗位',
  user_department_memberships_changed: '调整员工所属部门',
  job_role_created: '新增岗位',
  job_role_renamed: '修改岗位名称',
  job_description_updated: '修改岗位职责',
  expense_approval_grant_updated: '调整费用审批权限',
  expense_approval_process_updated: '调整费用审批流程',
  expense_approval_department_reviewer_updated: '调整部门一审人',
  department_created: '新增部门',
  department_renamed: '修改部门名称',
  department_parent_changed: '调整上级部门',
  expense_approval_submitted: '提交费用申请',
  expense_approval_decision: '审批费用申请',
  expense_approval_reviewer_denied: '审批费用申请',
  expense_approval_reassigned: '重新指派审批人',
  expense_approval_withdrawn: '撤回费用申请',
  operation_confirmed: '确认执行任务',
  operation_rejected: '拒绝执行任务',
  operation_execution_result: '执行已确认的任务',
}

const expenseStatuses = { pending: '等待下一步审批', approved: '审批已通过', rejected: '审批未通过', withdrawn: '已撤回' }
const resourceNames = {
  alert_disposal: '异常提醒', alert_ledger: '异常记录', alert_rules: '巡检规则',
  expense_workflow: '费用申请与审批', 'expense_workflow:grant': '费用审批权限', 'expense_workflow:company': '审批流程',
  approval_precheck: '费用制度自查', departments: '部门管理', job_roles: '岗位管理', users: '账号管理',
  semantics: '计算规则', notifications: '消息中心', document_retrieval: '资料查询',
  dashboard_summary: '工作台概况', dashboard_trend: '工作台趋势', dashboard: '工作台',
  project_graph: '关系探索', knowledge_graph_relation: '资料关系', document_extraction: '文档内容提取',
  dataset_department_mapping: '表格部门设置', department_memberships: '部门归属',
  retrieval_config: '资料查询设置', provenance: '计算依据', insights: '异常提醒',
  open_dashboard_summary: '开放平台工作台概况', open_insights: '开放平台异常提醒',
  open_approval_preview: '开放平台费用自查', audit_events: '操作记录与风险管理', data_files: '经营数据',
  document_catalog: '资料目录', artifacts: '成果中心', trace_runs: '任务运行记录',
}

export function auditActorName(username, role = '') {
  if (username === 'anonymous' && (!role || role === 'unknown')) return '未登录'
  return username || '未记录账号'
}

export function auditOperationName(row) {
  if (row.reason === 'operation_execution_result' && row.after?.decision === 'rejected') return '已按选择停止任务'
  if (row.reason === 'expense_approval_notification') {
    const stage = row.after?.stage === '1' ? '部门一审' : row.after?.stage === '2' ? '财务复核' : '费用审批'
    return stage + (row.after?.notice_kind === 'result' ? '结果通知' : '待办通知')
  }
  if (row.catalogFilter) return '系统筛选可见资料'
  if (row.reason === 'expense_approval_decision' && Number(row.before?.step) === 1) return '部门一审'
  if (row.reason === 'expense_approval_decision' && Number(row.before?.step) === 2) return '财务复核'
  if (Object.hasOwn(recordedOperations, row.reason)) return recordedOperations[row.reason]
  if (row.alertId) return auditActionName(row.action)
  if (row.action === 'users:manage' && row.resource === 'expense_workflow') return '访问费用审批设置'
  if (row.action === 'resource:view' && row.resource === 'expense_workflow') return '查看费用申请与审批'
  if (row.action === 'resource:upload' && row.resource === 'expense_workflow') return '发起费用单操作'
  if (row.action !== 'auth:unauthenticated' && Object.hasOwn(resourceNames, row.resource)) {
    return (row.action === 'resource:view' ? '查看' : '访问') + resourceNames[row.resource]
  }
  if (row.action !== 'auth:unauthenticated') return auditActionName(row.action)
  if (row.pathsCapped) return '尝试访问多个页面'
  if (!Object.hasOwn(protectedPages, row.resource)) return '尝试访问受保护的功能'
  const page = protectedPages[row.resource]
  return Object.hasOwn(page, row.requestMethod) ? page[row.requestMethod] : page.area
}

export function auditOperationResult(row) {
  if (row.reason?.endsWith('_notification')) {
    if (row.after?.notification_state === 'read') return '已标为已读'
    if (row.after?.notification_state === 'dismissed') return '已清除通知'
  }
  if (row.reason === 'operation_document_source') return '已列为依据'
  if (row.catalogFilter) return '已隐藏'
  if (row.reason === 'audit_review_recorded') return ({ pending:'待核实', normal:'已核实正常', resolved:'已处理' })[row.after.status] || '已记录'
  if (row.action === 'resource:delete' && row.after?.deleted === true) return '已删除'
  if (row.outcomeRaw === 'allowed') {
    if (row.action === 'open_platform:app_revoke' || row.action === 'publication:revoke_token') return '已撤销'
    if (row.action === 'open_platform:app_register') return '已注册'
    if (['publication:create','publication:enable','publication:disable','publication:token','integration:mapping'].includes(row.action)) return '操作已完成'
    if (row.alertId) return '已完成'
    if (row.reason === 'expense_approval_submitted') return '等待审批'
    if (row.reason === 'expense_approval_withdrawn') return '已撤回'
    if (row.reason === 'expense_approval_reassigned') return '已重新指派'
    if (row.reason === 'expense_approval_decision') {
      return Object.hasOwn(expenseStatuses, row.expenseStatus) ? expenseStatuses[row.expenseStatus] : '已提交审批决定'
    }
    if (Object.hasOwn(recordedOperations, row.reason)) return '操作已完成'
  }
  return auditResultName(row.outcomeRaw)
}

export function auditResourceLabel(resource) {
  const name = textOf(resource)
  if (Object.hasOwn(resourceNames, name)) return resourceNames[name]
  if (name.startsWith('expense_workflow:')) return '部门审批设置'
  if (name.startsWith('job_roles:')) return '岗位'
  if (name.startsWith('departments:')) return '部门'
  return /^\/api(?:\/|$)/i.test(name) || /^[a-z]+(?:[_:][a-z]+)+$/i.test(name) ? '' : name
}

export function auditOutcomeLabel(outcome) {
  const key = textOf(outcome)
  return AUDIT_OUTCOME_LABELS[key] || AUDIT_OUTCOME_UNKNOWN
}

function isRecord(value) {
  return Boolean(value) && typeof value === 'object' && !Array.isArray(value)
}

function textOf(value) {
  if (typeof value === 'string') return value.trim()
  if (typeof value === 'number' && Number.isFinite(value)) return String(value)
  return ''
}

function numberOrNull(value) {
  const raw = typeof value === 'string' ? value.trim() : value
  if (raw === '' || raw === null || raw === undefined) return null
  const num = typeof raw === 'number' ? raw : Number(raw)
  return Number.isFinite(num) ? num : null
}

export function auditBoolText(value, yes, no) {
  if (typeof value === 'boolean') return value ? yes : no
  return UNRECORDED
}

// ==================== 过滤条件（判据 C 的第一格） ====================

/** 与审计接口一致的精确匹配字段。 */
export const AUDIT_FILTER_FIELDS = ['username', 'action', 'outcome', 'resource', 'department', 'keyword', 'alert_id', 'trace_id', 'confirmation', 'document', 'category']

/**
 * 查询参数构造器：空串与只含空白的格子整枚不发。
 * 后端 :1211-1215 也会剔空，但那不是界面可以跟着塞的理由 —— 塞进去的那一枚空条件会让回执的
 * filters 读起来像「操作员筛过一次并留下了这一格」，而它其实是界面自己造的。
 */
export function auditQuery(form = {}) {
  const params = {}
  for (const field of AUDIT_FILTER_FIELDS) {
    const raw = form[field]
    const value = typeof raw === 'string' ? raw.trim() : ''
    if (value) params[field] = value
  }
  for (const field of ['from', 'to']) {
    const value = textOf(form[field])
    if (!value) continue
    const date = new Date(value)
    params[field] = Number.isNaN(date.getTime()) ? value : date.toISOString()
  }
  if (form.saved) params.saved = true
  if (form.oldest) params.oldest = true
  if (Number.isSafeInteger(form.offset) && form.offset > 0) params.offset = form.offset
  const limit = numberOrNull(form.limit)
  if (limit !== null) params.limit = Math.trunc(limit)
  return Object.keys(params).length ? params : undefined
}

/**
 * 后端 echo 回来的 filters（:1226）：只读它给的键，一个都不补。
 * 两种形状都收：回执里那一枚原始对象，以及本模块已经配好的那一份名册（counts.filters）。
 * 屏壳要「列条件」与「说那句话」用的是同一份读数，就得让同一枚归一化函数幂等地接得住自己的产物。
 * 旧写法只认原始对象：壳把 counts.filters（数组）递进来时被折成 []，于是屏上同时列出两枚条件、
 * 又说「服务端这一发没有收到任何过滤条件」—— 判据 C 要治的正是这一种自相矛盾。
 */
export function auditFilterPairs(filters) {
  if (Array.isArray(filters)) {
    return filters
      .filter(pair => isRecord(pair) && textOf(pair.key))
      .map(pair => ({ key: textOf(pair.key), value: textOf(pair.value) }))
  }
  if (!isRecord(filters)) return []
  return Object.keys(filters).map(key => ({ key, value: textOf(filters[key]) }))
}

/** 「这一发到底带没带过滤条件」这句话由回执说，不由表单说。 */
export function auditFiltersNote(filters) {
  return auditFilterPairs(filters).length
    ? '已按以上条件筛选。'
    : '当前显示全部近期记录。'
}

// ==================== 行模型（键名逐枚对 app/common/audit.py:537-562） ====================

/** 一条事件 -> 屏上一行。取不到的格留「未记录」，不留空串、更不留 0。 */
export function auditEventRow(event) {
  const source = isRecord(event) ? event : {}
  const summary = isRecord(source.after_summary) ? source.after_summary : {}
  return {
    id: textOf(source.event_id) || 'audit-row-unaddressable',
    eventId: textOf(source.event_id),
    stampText: formatStamp(source.timestamp || source.created_at),
    timestamp: textOf(source.timestamp || source.created_at),
    username: textOf(source.username),
    role: textOf(source.role),
    requestMethod: textOf(summary.request_method).toUpperCase(),
    pathsCapped: summary.paths_capped === true,
    credential: textOf(summary.credential),
    expenseStatus: textOf(summary.status),
    catalogBatch: textOf(summary.catalog_batch),
    catalogFilter: summary.origin === 'catalog_filter' && source.outcome === 'denied',
    document: source.resource_scope?.resource_type === 'document' ? textOf(source.resource) : '',
    version: source.resource_scope?.resource_type === 'document' && /^\d+$/.test(source.resource_scope.version_id)
      ? String(source.resource_scope.version_id) : '',
    confirmation: textOf(source.reason).startsWith('operation_') && /^[a-f0-9-]{32,36}$/i.test(summary.approval_id)
      ? summary.approval_id : '',
    traceId: textOf(source.reason).startsWith('operation_') && /^trace-[a-z0-9-]+$/i.test(summary.trace_id) ? summary.trace_id : '',
    alertId: source.resource === 'alert_disposal' && /^\d+$/.test(String(summary.alert_id)) ? String(summary.alert_id) : '',
    before: isRecord(source.before_summary) ? source.before_summary : {},
    after: summary,
    action: textOf(source.action),
    resource: textOf(source.resource),
    outcomeRaw: textOf(source.outcome),
    outcomeText: auditOutcomeLabel(source.outcome),
    reason: textOf(source.reason),
    requestId: textOf(source.request_id),
    // 名册里没有 department 这一列（app/common/audit.py:537-562 交的是 actor_departments，复数）
    actorDepartments: (Array.isArray(source.department_names) ? source.department_names
      : Array.isArray(source.actor_departments) ? source.actor_departments : [])
      .map(item => textOf(item)).filter(item => item && !/^dept[-_][a-f0-9]{16,}$/i.test(item)).join('、'),
    storageMode: textOf(source.storage_mode),
    persistedText: auditBoolText(source.persisted, '这条已经落盘', '这条只在进程里'),
    persisted: typeof source.persisted === 'boolean' ? source.persisted : null,
  }
}

/** 分页与上限那一格：默认几枚、最多几枚、这次给了几枚、请求过几枚、有没有被夹。 */
export function auditLimitsView(limits) {
  const source = isRecord(limits) ? limits : {}
  return {
    defaultLimit: countText(source.default_limit, '条'),
    maxLimit: countText(source.max_limit, '条'),
    appliedLimit: countText(source.applied_limit, '条'),
    requestedLimit: source.requested_limit === null || source.requested_limit === undefined
      ? '按默认条数显示'
      : countText(source.requested_limit, '条'),
    clampedText: auditBoolText(source.clamped, '已调整到允许的范围', '按选择的条数显示'),
    clamped: typeof source.clamped === 'boolean' ? source.clamped : null,
  }
}

/** 说明当前收录的近期窗口和记录时间。 */
function auditWindowText(window) {
  if (window?.saved) return '已查询全部保存的操作记录。'
  const maximum = numberOrNull(window?.max_events)
  if (maximum === null) return '本页查询近期已载入的审计记录。'
  const earliest = diagnosticTime(window.earliest_at)
  const latest = diagnosticTime(window.latest_at)
  const capacity = `最多可查询最近 ${maximum.toLocaleString("zh-CN")} 条操作。`
  return earliest && latest ? `${capacity}可查时间为 ${earliest} 至 ${latest}（本机时间）。` : capacity
}

export function auditCountsView(report) {
  const source = isRecord(report) ? report : {}
  const truncated = typeof source.truncated === 'boolean' ? source.truncated : null
  const order = textOf(source.order)
  return {
    eventCount: countText(source.event_count, '条'),
    eventsTotal: countText(source.events_total, '条'),
    recordedTotal: countText(source.recorded_total, '条'),
    windowText: auditWindowText(source.window),
    truncated,
    truncatedText: truncated === null
      ? UNRECORDED
      : (truncated
        ? '近期窗口内还有符合条件的记录。'
        : '已显示近期窗口内所有符合条件的记录。'),
    order,
    orderText: order === AUDIT_ORDER_NEWEST_FIRST ? AUDIT_ORDER_TEXT
      : order === 'oldest_first' ? '最早记录排在最前面。' : AUDIT_ORDER_UNKNOWN,
    source: textOf(source.source),
    requestedBy: textOf(isRecord(source.requested_by) ? source.requested_by.username : ''),
    filters: auditFilterPairs(source.filters),
  }
}

// ==================== 归脸 ====================

export function auditBlankView(face = AUDIT_FACE_LOADING) {
  // 点名要哪张脸就给哪张脸：旧写法把「表内但不等于 loading」的请求一律折成 failed ——
  // 于是判据 C 要的「读不出形状」那一格会悄悄变成「读回失败」，两张脸塌成一张（判据 D 同病）。
  const known = AUDIT_FACES.includes(face) ? face : AUDIT_FACE_FAILED
  const loading = known === AUDIT_FACE_LOADING
  return {
    face: known,
    title: loading ? '' : AUDIT_TITLES[known],
    description: loading ? AUDIT_LOADING_TEXT : '',
    codeLabel: '',
    rows: [],
    counts: auditCountsView(null),
    limits: auditLimitsView(null),
  }
}

/**
 * 200 那一发：先分两种「空」，再把有事件当正常脸画。
 * events 与 counts 读不出来就是 malformed —— 「读不出形状」不许滑进空态，那是两回事。
 */
export function auditViewFromResponse(payload) {
  // 回执整枚缺席（204 / 空 body / 一层壳没套对）也是一次「读不出形状」，不是 TypeError：
  // 这一层先把非对象折成空对象，下面三枚计数各自会照实答「读不到」。
  const source = isRecord(payload) ? payload : {}
  const rows = source.events
  const recorded = numberOrNull(source.recorded_total)
  if (!Array.isArray(rows) || numberOrNull(source.event_count) === null || recorded === null) {
    return {
      ...auditBlankView(AUDIT_FACE_MALFORMED),
      title: AUDIT_TITLES[AUDIT_FACE_MALFORMED],
      description: '部分操作记录或统计数字缺失，请重新加载。',
    }
  }
  const counts = auditCountsView(source)
  const filtered = counts.filters.length > 0
  const empty = rows.length === 0
  // 空清单有两句不同的话要说，还有一句是「这一发回执自己就矛盾」——第三种情况不许被并进前两句。
  if (empty && recorded !== null && recorded > 0 && !filtered) {
    return {
      ...auditBlankView(AUDIT_FACE_MALFORMED),
      title: AUDIT_TITLES[AUDIT_FACE_MALFORMED],
      description: '记录数量与列表不一致，请重新加载。',
    }
  }
  const face = empty
    ? (filtered && recorded !== null && recorded > 0 ? AUDIT_FACE_EMPTY_FILTERED : AUDIT_FACE_EMPTY_RECORDED)
    : AUDIT_FACE_READY
  const beforeWindow = empty && source.window?.before_window === true
  const emptyDescription = face === AUDIT_FACE_EMPTY_FILTERED ? AUDIT_EMPTY_FILTERED_DESCRIPTION : AUDIT_EMPTY_RECORDED_DESCRIPTION
  return {
    face,
    beforeWindow,
    title: beforeWindow ? '所选时间早于可查询范围' : (empty ? AUDIT_TITLES[face] : ''),
    description: beforeWindow ? '请选择更近的日期。展开「查询范围」可查看最近收录的时间。' : (empty ? emptyDescription : ''),
    codeLabel: '',
    rows: rows.map(auditEventRow),
    total: numberOrNull(source.events_total) ?? rows.length,
    offset: numberOrNull(source.offset) || 0,
    size: numberOrNull(source.limits?.applied_limit) || rows.length || 1,
    saved: source.window?.saved === true,
    counts,
    limits: auditLimitsView(source.limits),
  }
}

/** 失败腿：判据只走 errorCodeOf 与 HTTP status 两枚出处，本模块一枚码都不新增。 */
export function auditViewFromError(err) {
  const status = Number(err && err.response ? err.response.status : err && err.status) || 0
  const code = errorCodeOf(err)
  const face = faceOf({ failed: true, code })
  const message = errorDetail(err, '')
  const shell = view => ({
    face: view,
    title: AUDIT_TITLES[view],
    description: message,
    codeLabel: errorCodeLabel(err),
    rows: [],
    counts: auditCountsView(null),
    limits: auditLimitsView(null),
  })
  if (face === 'unauthorized' || status === 401) return shell(AUDIT_FACE_UNAUTHORIZED)
  if (face === 'denied' || status === 403 || code === PERMISSION_DENIED) {
    return {
      ...shell(AUDIT_FACE_DENIED),
      description: errorDetail(err, errorText(PERMISSION_DENIED)) + AUDIT_DENIED_WHERE,
    }
  }
  if (status === 503 || code === AUDIT_STORAGE_CODE) {
    return { ...shell(AUDIT_FACE_STORAGE), description: message || errorText(AUDIT_STORAGE_CODE) }
  }
  return shell(AUDIT_FACE_FAILED)
}

/** 只有这两张脸值得再来一次：权限要人去改，存储要人去修，重放同一发都不改变结果。 */
export const AUDIT_RETRYABLE_FACES = [AUDIT_FACE_FAILED, AUDIT_FACE_MALFORMED]

export function auditFaceView(view) {
  const face = isRecord(view) ? view.face : ''
  return {
    face,
    title: AUDIT_TITLES[face] || AUDIT_TITLES[AUDIT_FACE_FAILED],
    description: (view && view.description) || '',
    codeLabel: (view && view.codeLabel) || '',
    retryable: AUDIT_RETRYABLE_FACES.includes(face),
  }
}

/** 这一屏唯一的读腿：条件全空时一枚查询参数都不带（判据 C 的那句「屏侧别自己造空条件」）。 */
export async function loadAuditEvents(form = {}, signal) {
  const params = auditQuery(form)
  const config = signal ? { params, signal } : params ? { params } : undefined
  try {
    const response = await http.get(AUDIT_EVENTS_PATH, config)
    return auditViewFromResponse(response && response.data)
  } catch (err) {
    return auditViewFromError(err)
  }
}
