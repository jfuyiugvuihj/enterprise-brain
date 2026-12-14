/** 已保存评测报告的读取与显示。站内答题由 EvaluationRuns 管理。 */
import { UNRECORDED, faceOf, formatStamp } from './alerts'
import { errorCodeOf, errorText } from './errcodes'
import { PERMISSION_DENIED, http } from './http'
import { countText } from './traces'

/** 这一屏唯一的一条读腿：app/api/v1/observability.py:1159 那条 GET。 */
export const EVALUATIONS_PATH = '/evaluations'

// ==================== 脸谱（判据 D：三张失败脸两两不等） ====================

export const EVAL_FACE_LOADING = 'loading'
export const EVAL_FACE_READY = 'ready'
export const EVAL_FACE_EMPTY = 'empty'
export const EVAL_FACE_UNAUTHORIZED = 'unauthorized'
export const EVAL_FACE_DENIED = 'denied'
export const EVAL_FACE_STORAGE = 'storage'
export const EVAL_FACE_MALFORMED = 'malformed'
export const EVAL_FACE_FAILED = 'failed'

export const EVAL_FACES = [
  EVAL_FACE_LOADING, EVAL_FACE_READY, EVAL_FACE_EMPTY, EVAL_FACE_UNAUTHORIZED,
  EVAL_FACE_DENIED, EVAL_FACE_STORAGE, EVAL_FACE_MALFORMED, EVAL_FACE_FAILED,
]

/** 后端 :1173 那一分档：没有报告不是错误，是它老实交代的状态。 */
export const EVAL_STATUS_NO_REPORTS = 'no_reports'
export const EVAL_STATUS_REPORTS = 'reports_available'

export const EVALUATIONS_STORAGE_CODE = 'storage_unavailable'

export const EVAL_LOADING_TEXT = '正在读取已保存的报告…'
export const EVAL_TITLES = {
  [EVAL_FACE_LOADING]: '正在读取报告',
  [EVAL_FACE_READY]: '',
  [EVAL_FACE_EMPTY]: '暂无已保存的报告',
  [EVAL_FACE_UNAUTHORIZED]: '请重新登录后查看',
  [EVAL_FACE_DENIED]: '当前账号无法查看报告',
  [EVAL_FACE_STORAGE]: '暂时无法读取已保存的报告',
  [EVAL_FACE_MALFORMED]: '报告列表暂时无法显示',
  [EVAL_FACE_FAILED]: '报告列表读取失败',
}
export const EVAL_EMPTY_DESCRIPTION =
  '你可以在上方开始测试，完成后直接在「历次结果」查看。'

/** 403 那句要说清是哪道闸：这一屏过的是管理员角色加评测读权，与审计那一项不是同一道。 */
export const EVAL_DENIED_WHERE =
  '请由企业管理员查看报告。'

// ==================== 执行那一格（判据 B 的主证） ====================

/** runs_on_request 是三档判定：false 是本单写死的屏上原话，true 是「后端改主意了」，null 是没答。 */
export const EVAL_RUNS_NO = '服务端不会为这一发请求跑评测'
export const EVAL_RUNS_YES = '服务端说这一发请求会直接跑评测：这一屏的只读前提已经不成立了'
export const EVAL_RUNS_UNKNOWN = '回执里没回答这一发会不会跑评测'

export function evaluationExecutionView(execution) {
  const source = isRecord(execution) ? execution : {}
  const runs = typeof source.runs_on_request === 'boolean' ? source.runs_on_request : null
  return {
    runs,
    runsText: runs === null ? EVAL_RUNS_UNKNOWN : (runs ? EVAL_RUNS_YES : EVAL_RUNS_NO),
    reason: textOf(source.reason),
    commandTemplate: textOf(source.command_template),
    reportModule: textOf(source.report_module),
  }
}

// ==================== 封闭词表 ====================

/** 报告那一条自己能不能读出指标：三档都来自 observability.py 里写出的字面量。 */
export const EVAL_REPORT_STATUS_LABELS = {
  ok: '可以查看',
  unreadable: '报告内容无法读取',
  too_large: '报告过大，无法在这里查看',
}
export const EVAL_REPORT_STATUS_UNKNOWN = '未登记的报告状态'

/** 这份报告是操作员要的还是镜像自带的（:395 那枚 _report_provenance 交的就是这件事）。 */
export const EVAL_REPORT_SOURCE_LABELS = {
  configured: '操作员配置的目录',
  shipped_default: '镜像自带的那一份',
}
export const EVAL_REPORT_SOURCE_UNKNOWN = '未登记的来源'

export function evalReportStatusLabel(status) {
  const key = textOf(status)
  return EVAL_REPORT_STATUS_LABELS[key] || EVAL_REPORT_STATUS_UNKNOWN
}

export function evalReportSourceLabel(source) {
  const key = textOf(source)
  return EVAL_REPORT_SOURCE_LABELS[key] || EVAL_REPORT_SOURCE_UNKNOWN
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

/** 布尔三档：是 / 否 / 回执没答。第三档存在的全部意义就是「不许替它答」。 */
export function evalBoolText(value, yes, no) {
  if (typeof value === 'boolean') return value ? yes : no
  return UNRECORDED
}

// ==================== 行模型 ====================

const metricLabels = {
  total: ['总题数', '题'],
  answer_correctness: ['答对的比例', '%'],
  evidence_coverage: ['能找到依据的比例', '%'],
  unsupported_claim_rate: ['无证据支持的回答占比', '%'],
  latency_count: ['耗时测量样本数', '次'],
  latency_average: ['平均耗时', '毫秒'],
  latency_p95: ['第 95 百分位耗时', '毫秒'],
  answer_correctness_scorable_subset: ['可判分题正确率', '%'],
  scorable_subset_total_rows: ['可判分统计总题数', '题'],
  scorable_subset_deducted_n: ['排除题数', '题'],
  scorable_subset_denominator_rows: ['参与判分题数', '题'],
  scorable_subset_correct_n: ['答对题数', '题'],
  scorable_subset_deducted_ids: ['排除的题号'],
  overall_pass_rate: ['总体通过率', '%'],
  failed_case_ids: ['未通过的题号'],
}
const percent = new Intl.NumberFormat('zh-CN', { style: 'percent', maximumFractionDigits: 2 })
const milliseconds = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 2, useGrouping: false })

export function evalMetricPairs(metrics) {
  if (!isRecord(metrics)) return []
  return Object.keys(metrics).filter(key => Object.hasOwn(metricLabels, key)).map(key => {
    const raw = metrics[key]
    const [label, unit] = metricLabels[key]
    const num = typeof raw === 'number' || typeof raw === 'string' ? numberOrNull(raw) : null
    let valueText = UNRECORDED
    if (unit === '%' && num !== null && num >= 0 && num <= 1) valueText = percent.format(num)
    if (unit && unit !== '%' && num !== null) {
      valueText = countText(unit === '毫秒' ? milliseconds.format(num) : num, unit)
    }
    if (!unit && Array.isArray(raw)) valueText = raw.map(textOf).filter(Boolean).join('、') || UNRECORDED
    return {
      key,
      label,
      valueText,
    }
  })
}

/** 一份报告 -> 屏上一行。size_bytes / modified_at / category_count 都是后端条件性交的格。 */
export function evalReportRow(row) {
  const source = isRecord(row) ? row : {}
  const metrics = evalMetricPairs(source.metrics)
  return {
    id: textOf(source.id) || UNRECORDED,
    versionText: textOf(source.report_version) || textOf(source.version) || UNRECORDED,
    sourceRaw: textOf(source.source),
    sourceText: evalReportSourceLabel(source.source),
    statusRaw: textOf(source.status),
    statusText: evalReportStatusLabel(source.status),
    sizeText: countText(source.size_bytes, '字节'),
    modifiedText: formatStamp(source.modified_at),
    categoryText: countText(source.category_count, '类'),
    /** metrics 是空对象：这一格要说「这份文件没交出指标」，不能说「指标都是零」。 */
    hasMetrics: metrics.length > 0,
    metrics,
  }
}

/** 一套评测集 -> 屏上一行。exists=false 时 case_count 是零但那一零不等于「跑过且全错」。 */
export function evalSuiteRow(row) {
  const source = isRecord(row) ? row : {}
  return {
    id: textOf(source.id) || UNRECORDED,
    exists: typeof source.exists === 'boolean' ? source.exists : null,
    existsText: evalBoolText(source.exists, '可用', '暂不可用'),
    caseCountText: countText(source.case_count, '题'),
    categories: Array.isArray(source.categories) ? source.categories.map(item => textOf(item)) : [],
    truncatedText: evalBoolText(source.truncated, '题号清单在这一发里被截过', '没截'),
    truncated: typeof source.truncated === 'boolean' ? source.truncated : null,
  }
}

/** 分页那一格：请求过几枚、实际给几枚、有没有被夹住、总数几枚 —— 四格分开说。 */
export function evalLimitsView(limits) {
  const source = isRecord(limits) ? limits : {}
  return {
    maxReports: countText(source.max_reports, '份'),
    appliedLimit: countText(source.applied_limit, '份'),
    requestedLimit: source.requested_limit === null || source.requested_limit === undefined
      ? '使用默认显示数量'
      : countText(source.requested_limit, '份'),
    clampedText: evalBoolText(source.clamped, '已调整为允许的上限', '未达到上限'),
    clamped: typeof source.clamped === 'boolean' ? source.clamped : null,
  }
}

/** 顶栏那一行：状态、时间、总数与是否截断，全部原样转达。 */
export function evalHeadView(report) {
  const source = isRecord(report) ? report : {}
  const status = textOf(source.status)
  return {
    status,
    statusText: status === EVAL_STATUS_REPORTS ? '有可查看的报告'
      : status === EVAL_STATUS_NO_REPORTS ? '暂无报告' : UNRECORDED,
    generatedText: formatStamp(source.generated_at),
    reportsTotal: countText(source.reports_total, '份'),
    truncated: typeof source.truncated === 'boolean' ? source.truncated : null,
    truncatedText: evalBoolText(source.truncated,
      '当前仅显示部分报告，可调整显示数量查看',
      '已显示本次查询的全部报告'),
    requestedBy: textOf(isRecord(source.requested_by) ? source.requested_by.username : ''),
  }
}

/** 截断那句人话：这一屏不许把「没列全」藏成「就这些」。 */
export function evalTruncationNote(view) {
  const report = isRecord(view) ? view.report : null
  if (!isRecord(report)) return ''
  return view.head.truncatedText
}

// ==================== 归脸 ====================

export function evaluationsBlankView(face = EVAL_FACE_LOADING) {
  const loading = face === EVAL_FACE_LOADING
  return {
    face: loading ? EVAL_FACE_LOADING : EVAL_FACE_FAILED,
    title: loading ? '' : EVAL_TITLES[EVAL_FACE_FAILED],
    description: loading ? EVAL_LOADING_TEXT : '',
    codeLabel: '',
    report: null,
    rows: [],
    suites: [],
    execution: evaluationExecutionView(null),
    limits: evalLimitsView(null),
    head: evalHeadView(null),
  }
}

/** 200 那一发：reports 为空走空态脸（判据 B 的②），读不出 reports 数组才是 malformed。 */
export function evaluationsViewFromResponse(payload) {
  const rows = isRecord(payload) ? payload.reports : undefined
  const suites = isRecord(payload) ? payload.evaluation_sets : undefined
  if (!Array.isArray(rows) || !Array.isArray(suites)) {
    return {
      face: EVAL_FACE_MALFORMED,
      title: EVAL_TITLES[EVAL_FACE_MALFORMED],
      description: '请重新读取报告列表。',
      codeLabel: '',
      report: null,
      rows: [],
      suites: [],
      execution: evaluationExecutionView(null),
      limits: evalLimitsView(null),
      head: evalHeadView(null),
    }
  }
  const head = evalHeadView(payload)
  const empty = rows.length === 0 || head.status === EVAL_STATUS_NO_REPORTS
  return {
    face: empty ? EVAL_FACE_EMPTY : EVAL_FACE_READY,
    title: empty ? EVAL_TITLES[EVAL_FACE_EMPTY] : '',
    description: empty ? EVAL_EMPTY_DESCRIPTION : '',
    codeLabel: '',
    report: payload,
    rows: rows.map(evalReportRow),
    suites: suites.map(evalSuiteRow),
    execution: evaluationExecutionView(payload.execution),
    limits: evalLimitsView(payload.limits),
    head,
  }
}

/**
 * 失败腿：判据只走 errorCodeOf 与 HTTP status 两枚出处（与 lib/profile.js 同一手法），
 * 本模块一枚码都不新增，句子仍归 lib/errcodes.js 那本字典。
 */
export function evaluationsViewFromError(err) {
  const status = Number(err && err.response ? err.response.status : err && err.status) || 0
  const code = errorCodeOf(err)
  const face = faceOf({ failed: true, code })
  const shell = (view, description) => ({
    face: view,
    title: EVAL_TITLES[view],
    description,
    codeLabel: '',
    report: null,
    rows: [],
    suites: [],
    execution: evaluationExecutionView(null),
    limits: evalLimitsView(null),
    head: evalHeadView(null),
  })
  if (face === 'unauthorized' || status === 401) {
    return shell(EVAL_FACE_UNAUTHORIZED, errorText('authentication_required'))
  }
  if (face === 'denied' || status === 403 || code === PERMISSION_DENIED) {
    return shell(EVAL_FACE_DENIED, errorText(PERMISSION_DENIED) + EVAL_DENIED_WHERE)
  }
  if (status === 503 || code === EVALUATIONS_STORAGE_CODE) {
    return shell(EVAL_FACE_STORAGE, '请稍后再查看，或请管理员检查。')
  }
  return shell(EVAL_FACE_FAILED, '请重新读取报告列表。')
}

/** 只有这两张脸值得再来一次：权限、角色、存储都得有人先动手，重放同一发不改变结果。 */
export const EVAL_RETRYABLE_FACES = [EVAL_FACE_FAILED, EVAL_FACE_MALFORMED]

export function evaluationsFaceView(view) {
  const face = isRecord(view) ? view.face : ''
  return {
    face,
    title: EVAL_TITLES[face] || EVAL_TITLES[EVAL_FACE_FAILED],
    description: (view && view.description) || '',
    codeLabel: (view && view.codeLabel) || '',
    retryable: EVAL_RETRYABLE_FACES.includes(face),
  }
}

/**
 * 查询参数：只把「真的写了的那一格」发出去。
 * 🔴 空串与 NaN 一律不发 —— 后端 _clamped（observability.py:190）会把非法值折回默认，
 * 但界面上自己造一枚空参数等于替操作员宣称「我要的是默认那一档」。
 */
export function evaluationsParams(limit) {
  const num = numberOrNull(limit)
  if (num === null) return undefined
  return { limit: Math.trunc(num) }
}

/** 这一屏唯一的读腿。limit 不传就是没带这一格。 */
export async function loadEvaluations(limit) {
  const params = evaluationsParams(limit)
  const config = params ? { params } : undefined
  try {
    const response = await http.get(EVALUATIONS_PATH, config)
    return evaluationsViewFromResponse(response && response.data)
  } catch (err) {
    return evaluationsViewFromError(err)
  }
}
