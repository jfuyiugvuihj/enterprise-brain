<script setup>
import { useWorkspaceAccess } from '../composables/useWorkspaceAccess'
import DailyBrief from './DailyBrief.vue'
import WorkspaceGuide from './WorkspaceGuide.vue'
import { Calculator, TrendingUp, ChevronRight } from 'lucide-vue-next'
const access = useWorkspaceAccess()
function openShortcut(name) {
  if (name === 'expense-selfcheck') return router.push({ name })
  emit('goto', name)
}
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../lib/api'
import {
  canReadAlerts,
  documentsFailureView,
  loadDashboardSummary,
  loadDashboardTrend,
  SUMMARY_DENIED_TITLE,
  SUMMARY_FAILED_TITLE,
  summaryScopeNote,
  summaryTiles,
  TREND_BUCKET_OPTIONS,
  TREND_DEFAULT_BUCKETS,
  TREND_DEFAULT_PERIOD,
  TREND_FACE_LOADING,
  trendBlankView,
  trendFailureFace,
  trendHasNumbers,
} from '../lib/dashboard'
import { errorDetail, isPermissionDenied } from '../lib/http'
import { alertsNotOpenView, ALERTS_EMPTY_DESCRIPTION, fetchAlerts, mapAlertRow, readFailureView, shapeFailureView } from '../lib/alerts'
import { readBackendSessionList, SESSION_READ } from '../lib/sessions'
import UiSearchSuggestions from './ui/UiSearchSuggestions.vue'
import { expensePeriod, policyFiles, resolveMetric, selectPolicy, suggestionsFor } from '../lib/dashboard-policy'
import { UiButton, UiDialog, UiEmptyState, UiErrorState, UiLoadingState, UiSelect } from './ui'

// R267：这一屏的输入全部来自服务端。
//   一、不再向 /dashboard 自备 rows：那条算法端点算的是客户端送上来的数，自造的 rows 送进去
//       只会把假话换成「服务端算出来的假话」。四个数字只读服务端那条总览聚合回执。
//   二、「数据趋势」读服务端 R332 那条按期间汇总的序列：取到就摆数字，取不到就说取不到，
//       那几期真的零新增就摆一串服务端说出来的 0 —— 三张脸谁也不许顶替谁，也不画假线。
//   三、「异常与风险」读服务端告警账本，行本身不做二次加工，也不按等级自己造优先级。
const emit = defineEmits(['goto', 'ask'])
const router = useRouter()
const resuming = ref(false)
const resumeMessage = ref('')

async function resumeLatestSession() {
  if (resuming.value) return
  resuming.value = true
  resumeMessage.value = ''
  try {
    const { outcome, rows } = await readBackendSessionList()
    if (outcome !== SESSION_READ.found) {
      resumeMessage.value = '没能读取历史对话，请重试。'
      return
    }
    const latest = rows[0]
    if (!latest) {
      resumeMessage.value = '还没有可继续的对话'
      return
    }
    await router.push({ name: 'chat', query: { session: latest.id } })
  } finally {
    resuming.value = false
  }
}

const myAlerts = computed(() => {
  const assignee = summary.value?.generatedFor?.trim()
  return access.value.canManageAlerts && assignee && canReadAlerts(summary.value)
    ? { name: 'insights', query: { assignee, unresolved: 'true' } }
    : null
})

function openRecentAlert(alert) {
  if (!alert.addressable) return emit('goto', 'insights')
  return router.push({ name: 'insights', query: { alert: alert.id } })
}
const loading = ref(true)
const error = ref('')
const errorTitle = ref('')
// 驾驶舱整体取不到 vs 取到了但没权限，是两件事；证据卡自己也可能单独失败（R1c）。
const denied = ref(false)
const evidenceError = ref('')
const evidenceDenied = ref(false)
// 异常卡失败脸与空态脸各自独立：没权限、结构坏了、真没有记录，是三句话，
// 谁也不许顶替谁，更不许因为这一格读不到就把整屏拖进错误态。
const alertRows = ref([])
const alertFailure = ref(null)
// R14-A1：总览四个数字的唯一来源。null 是「还没拿到」，拿到之后也不会再退回去数列表的行。
const summary = ref(null)
const metricQuery = ref('')
const lookingUp = ref(false)
const metricContext = ref(null)
// 口径的出处与核对状态读服务端回执顶层那两个字段（G02）：
// 「每一篇都解析完了」「这条口径永远可信」这类写死的字串一律不许再出现在这一屏。
const metricEvidence = ref(null)
const metricQueried = ref(false)
const documents = ref([])
const documentsLoading = ref(false)
// R274（X-6）：文档目录那一发只归这一格的脸。它和整屏的 error 是两个变量——
// 改前它冒到 loadDashboard 的 catch，于是「最新文档没读到」会把四个数字和异常卡一起拖走。
const documentsFailure = ref(null)
// R341：「数据趋势」这一格的取数与脸全部自持。它不并进 loadDashboard 那三条 GET ——
// 那一腿的计数钉的是「四个数字只从聚合来、告警那一发只在有权限时发」，与这一格无关；
// 这一格失败也只换这一格的脸（R274 · X-6 同一条规矩），不把整屏拖进错误态。
const trendPeriod = ref(TREND_DEFAULT_PERIOD)
const trendBuckets = ref(TREND_DEFAULT_BUCKETS)
const periodOptions = computed(() => TREND_BUCKET_OPTIONS.map(({ value }) => ({
  value,
  label: `近 ${value} ${trendPeriod.value === 'week' ? '周' : '个月'}`,
})))
const trendView = ref(trendBlankView())
// token 闸门（沿用 R314 的手法）：切窗口、重新加载时迟到的回包一律丢掉，
// 上一份 series 不许挂在屏上冒充这一份的结果。
let trendToken = 0

// 总览只摆最近几行；完整列表与处置在各自的屏里。
const RISK_ROW_LIMIT = 4
const RISK_DENIED_TITLE = '你没有查看异常提醒的权限'
const RISK_FAILED_TITLE = '异常与风险没加载出来'
const EVIDENCE_HINT_IDLE = '输入费用或指标名称，查找计算方法和对应的制度。'
const EVIDENCE_HINT_NO_MATCH = '没找到对应的计算规则，请换个名称。'

const scopeNote = computed(() => summaryScopeNote(summary.value?.generatedFor) + ' 文档总量包含可检索的表格，数据表按可分析范围另计，两项请勿相加。')
// 这一格有没有服务端回传的数字，决定上面那块诚实牌挂不挂；判据在 lib，面板不长第二处。
const trendReal = computed(() => trendHasNumbers(trendView.value))
const trendFailure = computed(() => trendFailureFace(trendView.value))
const trendLoading = computed(() => trendView.value.face === TREND_FACE_LOADING)
// 卡头那一句跟着真实状态走：取到了就说服务端回的那几期，没取到就只说这一格要什么数，
// 不替服务端预支一个窗口长度。
const trendHeadNote = computed(() => (trendReal.value
  ? `查看${trendView.value.windowLabel}新增的资料数量`
  : '按月或按周查看新增资料数量'))
// R14-A1：标签、数值、副文案与口径提示全部来自聚合响应，这里只补图标、配色与点击落点。
// 原先每张卡还自带一条画死的迷你折线与柱状装饰：那不是数据，是假的趋势暗示，一并删掉。
const tileLooks = {
  documents: { icon: 'M6 3h8l4 4v14H6zM14 3v5h5M9 13h6M9 17h6', tone: 'blue', target: 'docs' },
  datasets: { icon: 'M5 5h14v14H5zM8 16V9M12 16V7M16 16v-4', tone: 'cyan', target: 'data' },
  pendingApprovals: { icon: 'M12 3 19 7v6c0 4-3 6.5-7 8-4-1.5-7-4-7-8V7zM9 12l2 2 4-4', tone: 'green', target: 'approval' },
  alerts: { icon: 'M12 3a4 4 0 0 0-2 7.46V13H8v2h2v2h4v-2h2v-2h-2v-2.54A4 4 0 0 0 12 3Z', tone: 'violet', target: 'insights' },
}
const kpis = computed(() => summaryTiles(summary.value)
  .sort((a, b) => Number(b.id === 'pendingApprovals') - Number(a.id === 'pendingApprovals'))
  .filter(tile => tile.id !== 'alerts' || access.value.canManageAlerts)
  .map(tile => ({ ...tileLooks[tile.id], ...tile })))

/** 后端状态键归一：只认那几个取值，认不下一律走「未知」那张脸，不替后端编一个取值。 */
function keyOf(value) {
  return typeof value === 'string' ? value.trim().toLowerCase() : ''
}

function textOf(value) {
  return typeof value === 'string' ? value.trim() : ''
}

// parse_status 的四档取值出自后端文档目录的 PARSE_STATUSES：pending / parsing / ready / failed。
// 一行都没解析成功就写着「内容已读取」，是这一屏原先第二严重的假话（G02）。
const PARSE_STATUS_TEXT = {
  pending: '等待读取',
  parsing: '正在读取',
  ready: '内容已读取',
  failed: '读取失败',
}
const PARSE_STATUS_UNKNOWN_TEXT = '读取状态未记录'

function parseStatusText(row) {
  return PARSE_STATUS_TEXT[keyOf(row?.parse_status)] || PARSE_STATUS_UNKNOWN_TEXT
}

// index_status 是另一件事，而且契约允许整个键缺席（索引状态这一列落地之前入库的行根本没判过）。
// 缺席只能读成「没记录过」：画成「未索引」就是替后端做了一个它没做过的决定。
const INDEX_STATUS_TEXT = {
  indexed: '可在问答中查到', // 说的是这一篇能不能被检索到；屏上没有一格叫「知识库」（R423）
  excluded: '暂不能用于问答',
  unknown: '尚未确认能否用于问答',
}
const INDEX_STATUS_UNRECORDED_TEXT = '尚未记录能否用于问答'

function indexStatusText(row) {
  return INDEX_STATUS_TEXT[keyOf(row?.index_status)] || INDEX_STATUS_UNRECORDED_TEXT
}

// 口径出处的两种取值：指标定义表的行、代码注册表的行。除此之外只说「未知」。
const DEFINITION_SOURCE_TEXT = {
  metric_definitions: '已登记的计算规则',
  code_registry: '系统内置规则',
}
const DEFINITION_SOURCE_UNKNOWN_TEXT = '出处未知'
const DEFINITION_UNKNOWN_VERDICT = '出处与核对状态未知'

const evidenceWarnings = computed(() => {
  const warnings = metricContext.value?.warnings
  return Array.isArray(warnings) ? warnings.filter(item => textOf(item)) : []
})
// 「已核对」要同时满足两件事：服务端说这条定义与制度文件核对过，且没有留下任何警告。
// 缺一就不给那颗绿标——绿在这里是「可以放心」的意思，不能白给。
const evidenceVerified = computed(() => metricEvidence.value?.provenance?.verified_against_documents === true
  && evidenceWarnings.value.length === 0)
const evidenceVerdictText = computed(() => {
  const evidence = metricEvidence.value
  // 出处和核对状态两样都没回：这既是「不知道」，也不许读成「没警告就是可信」。
  if (!evidence || (!evidence.definitionSource && !evidence.provenance)) return DEFINITION_UNKNOWN_VERDICT
  return evidenceWarnings.value.length ? '未与制度文件核对' : '核对状态未知'
})
const evidenceSourceText = computed(() => {
  const provenance = metricEvidence.value?.provenance
  const verifiedDocument = textOf(provenance?.verified_document)
  if (evidenceVerified.value && verifiedDocument) return `依据：${verifiedDocument}`
  const source = DEFINITION_SOURCE_TEXT[keyOf(metricEvidence.value?.definitionSource)]
  const file = textOf(metricContext.value?.source_file)
  if (!source) return file ? `${DEFINITION_SOURCE_UNKNOWN_TEXT} · ${file}` : DEFINITION_SOURCE_UNKNOWN_TEXT
  return file ? `出处：${source} · ${file}` : `出处：${source}`
})
const evidenceHintText = computed(() => (metricQueried.value ? EVIDENCE_HINT_NO_MATCH : EVIDENCE_HINT_IDLE))

function documentName(item) {
  return typeof item === 'string' ? item : item?.filename
}

const recentDocuments = ref(null)
function openRecentDocument(item) {
  const query = { document: documentName(item), via: 'overview' }
  if (item.version) query.version = String(item.version)
  router.push({ name: 'docs', query })
}

async function restoreDocumentFocus() {
  // Vue Router keeps the entry we just left in forward, also on browser Back.
  const forward = router.options?.history?.state?.forward
  if (!forward) return
  const { name, query } = router.resolve(forward)
  if (name !== 'feed' || query.via !== 'overview' || !query.document) return
  await nextTick()
  const card = recentDocuments.value
  if (!card || (document.activeElement !== document.body && !document.activeElement?.matches('.workspace'))) return
  const index = documents.value.slice(0, 3).findIndex(item => documentName(item) === query.document)
  const target = card.querySelectorAll('.reference-list-row')[index] || card.querySelector('header button')
  target?.focus({ preventScroll: true })
  target?.scrollIntoView({ block: 'center' })
}

const pageLifetime = new AbortController()
async function loadDashboard() {
  loading.value = true
  error.value = ''
  errorTitle.value = ''
  denied.value = false
  try {
    // 四个数字先落地：聚合取不到就整块报错，不拿列表长度补一个「看起来对」的数（R14）。
    const result = await loadDashboardSummary()
    if (pageLifetime.signal.aborted) return
    if (!result.ok) {
      summary.value = null
      denied.value = result.denied
      errorTitle.value = result.title
      error.value = result.description
      return
    }
    summary.value = result.metrics
    await loadOverviewCards()
  } catch (err) {
    denied.value = isPermissionDenied(err)
    errorTitle.value = denied.value ? SUMMARY_DENIED_TITLE : SUMMARY_FAILED_TITLE
    error.value = errorDetail(err, '暂时无法读取工作概况，请重新加载。')
  } finally {
    loading.value = false
  }
}

// 列表回来什么就摆什么：行本身只用于展示，不参与任何数字——页长一截断就静默变小的那种数是错的。
async function loadOverviewCards() {
  await Promise.all([loadDocumentRows(), access.value.canManageAlerts && loadRiskRows()])
}

/**
 * 「最新文档」的取数：失败就地换脸，不冒泡（R274 · X-6）。
 *
 * 改前这一发 500 会把整屏拖进错误态，而且因为异常卡在它后面，连告警账本都不再发请求；
 * 现在四个数字、异常卡、口径卡各自照旧，只有这一格说「没加载出来」。
 * 🚫 这一格不许因为「反正列表空着也是空着」回落成空态：读不到与没有是两句话。
 */
async function loadDocumentRows() {
  documentsLoading.value = true
  documentsFailure.value = null
  try {
    const docsResponse = await api.get('/documents/catalog', { signal: pageLifetime.signal })
    const rows = docsResponse?.data?.documents
    const readable = Array.isArray(rows) ? rows.filter(item => textOf(documentName(item))) : []
    documents.value = readable
    if (!Array.isArray(rows) || readable.length !== rows.length) {
      const failure = documentsFailureView()
      documentsFailure.value = {
        ...failure,
        title: readable.length ? '部分最近文档未能显示' : failure.title,
        description: readable.length ? '部分记录缺少文件名。请重新加载。' : '文档目录数据不完整，请重新加载。',
      }
    }
  } catch (err) {
    documents.value = []
    documentsFailure.value = documentsFailureView(err)
  } finally {
    documentsLoading.value = false
  }
}

/**
 * 告警账本按登录者可见范围回传，且已按 id 倒序（最新在前）：这里只截前四行，不重排。
 *
 * R285（X-2）：这一发只在「这个账号确实读得到告警」时发。聚合回执把 alerts 键整个省掉就是
 * 没有告警读取权（判据在 lib/dashboard.js 的 canReadAlerts，与告警数字位同一枚），而
 * GET /alerts 过同一条权限门，于是那一发每次必 403 —— 白打。不发的那一格照旧说话：
 * 🚫 不许让它掉回下面的空态，「这一屏不给这个账号看」与「当前没有异常线索」是两句话。
 */
async function loadRiskRows() {
  alertFailure.value = null
  if (!canReadAlerts(summary.value)) {
    alertRows.value = []
    alertFailure.value = alertsNotOpenView({ deniedTitle: RISK_DENIED_TITLE })
    return
  }
  try {
    const rows = await fetchAlerts()
    if (!rows) {
      alertRows.value = []
      alertFailure.value = shapeFailureView(RISK_FAILED_TITLE)
      return
    }
    alertRows.value = rows.slice(0, RISK_ROW_LIMIT).map(mapAlertRow)
  } catch (err) {
    alertRows.value = []
    alertFailure.value = readFailureView(err, { deniedTitle: RISK_DENIED_TITLE, failedTitle: RISK_FAILED_TITLE })
  }
}

/**
 * 期间序列的取数：参数原样交给服务端，窗口长度不由前端截断；每一发都先把屏清成 loading，
 * 于是「正在取下一份」与「上一份的结果」不可能同时在屏上。
 */
async function loadTrend() {
  if (pageLifetime.signal.aborted) return
  const mine = ++trendToken
  trendView.value = trendBlankView(TREND_FACE_LOADING)
  const next = await loadDashboardTrend({ period: trendPeriod.value, buckets: trendBuckets.value })
  if (mine !== trendToken) return
  trendView.value = next
}

function setTrendPeriod(period) {
  if (period === trendPeriod.value) return
  trendPeriod.value = period
  loadTrend()
}

function setTrendBuckets(value) {
  const count = Number(value)
  if (count === trendBuckets.value) return
  // 越界的档位不夹、不猜：交给 lib 那一层的参数守门，它会给「参数没有被接受」那张脸。
  trendBuckets.value = Number.isNaN(count) ? value : count
  loadTrend()
}

const ruleCard = ref(null)
const catalog = ref({ metrics: [], documents: [] })
const choices = computed(() => suggestionsFor(metricQuery.value, catalog.value.metrics, catalog.value.documents))
const tableNames = ref([])
const policyMatch = ref(null)
const policyNotice = ref('')
const alternatives = ref([])
const originalOpen = ref(false)
const original = ref(null)
const originalError = ref('')
const policyPeriod = ref(null)
let request, menuRequest, previewRequest

function resetLookup() {
  request?.abort()
  lookingUp.value = false
  metricQueried.value = false
  metricContext.value = metricEvidence.value = policyMatch.value = null
  tableNames.value = alternatives.value = []
  evidenceError.value = policyNotice.value = ''
  evidenceDenied.value = false
}

onBeforeUnmount(() => {
  pageLifetime.abort()
  request?.abort()
  previewRequest?.abort()
  menuRequest?.abort()
})

function revealCard() {
  const card = ruleCard.value
  if (card?.open) card.scrollIntoView({ block: 'start' })
}

const menuStatus = ref('')

async function catalogRows(path, field, signal) {
  try {
    const { data } = await api.get(path, { signal })
    return Array.isArray(data[field]) ? data[field].filter(row => row?.filename || row?.metric_name) : null
  } catch {
    return null
  }
}

async function loadSuggestions() {
  menuRequest?.abort()
  const { signal } = menuRequest = new AbortController()
  catalog.value = { metrics: [], documents: [] }
  const pending = new Set(['规则', '制度'])
  const failed = []
  menuStatus.value = '正在查找相关规则和制度…'
  async function load(path, field, name) {
    const rows = await catalogRows(path, field, signal)
    if (signal.aborted) return
    pending.delete(name)
    if (rows) catalog.value[field] = rows
    else failed.push(name)
    menuStatus.value = pending.size ? '正在查找' + [...pending].join('和') + '…'
      : failed.length ? failed.join('和') + '建议暂时不可用，可以直接输入查询。' : ''
  }
  await Promise.all([load('/semantics/metrics', 'metrics', '规则'), load('/documents/catalog', 'documents', '制度')])
}

function selectSuggestion(item) {
  if (item.kind === 'ask') return prepareQuestion(item.label)
  if (item.kind === 'document') return openOriginal(item.file)
  metricQuery.value = item.label
  lookupMetric(item.id)
}

function prepareQuestion(query) {
  if (!query) return emit('goto', 'chat')
  const doc = policyMatch.value
  const documentFilenames = []
  if (doc) {
    const date = policyPeriod.value.label
    query += '（按' + date + '，请核对第 ' + doc.version + ' 版的适用范围和原文。）'
    if (doc.indexed) documentFilenames.push(doc.filename)
    else query += '\n参考《' + doc.filename + '》' + doc.clause.date + '\n' + doc.clause.excerpt
  }
  emit('ask', { query, documentFilenames, prepare: true, newTask: true })
}

async function preview(item, signal) {
  const { data } = await api.get('/documents/' + encodeURIComponent(item.filename) + '/preview', {
    params: { expected_version: item.current || item.version, version_number: item.version }, signal,
  })
  return { ...item, text: data.text, truncated: data.truncated, kind: data.kind }
}

async function openOriginal(item) {
  previewRequest?.abort()
  const { signal } = previewRequest = new AbortController()
  original.value = null
  originalError.value = ''
  originalOpen.value = true
  try {
    const result = await preview(item, signal)
    if (!signal.aborted) original.value = result
  } catch {
    if (signal.aborted) return
    resetLookup()
    catalog.value = { metrics: [], documents: [] }
    originalError.value = '暂时无法打开，文件或你的查看权限可能已改变。请返回重新查询。'
  }
}

async function readPolicy(query, fresh, signal) {
  const files = policyFiles(fresh.documents)
  const period = expensePeriod(query)
  policyPeriod.value = period
  if (fresh.documentsFailed) return { notice: '暂时无法读取制度目录，请稍后重新查询。' }
  if (!files.length) return { notice: '没有找到可查看的住宿制度，请确认是否已上传或共享。' }
  if (!period) return { notice: '请补充一个明确的费用发生日期，例如某年某月某日。' }
  if (files.length > 6) return { notice: '相关制度较多，请先选择一份原文核对。', files }
  try {
    const versions = (await Promise.all(files.map(async file => {
      const { data } = await api.get('/documents/' + encodeURIComponent(file.filename) + '/versions', { signal })
      if (!data.versions?.some(item => item.version === file.version)) throw Error('changed')
      return data.versions.map(item => ({
        filename: file.filename, version: item.version, current: file.version,
        indexed: item.version === file.version && file.index_status === 'indexed',
      }))
    }))).flat()
    if (versions.length > 12) return { notice: '相关版本较多，请先打开原文核对。', files }
    const previews = await Promise.all(versions.map(item => preview(item, signal)))
    const selection = selectPolicy(period, previews)
    return { ...selection, files: versions.filter(item => item.filename !== selection.match?.filename) }
  } catch {
    return { notice: '暂时无法核对制度版本或原文。请稍后重新查询。' }
  }
}

async function lookupMetric(selectedId) {
  const query = metricQuery.value.trim()
  if (lookingUp.value || !query) return
  resetLookup()
  menuRequest?.abort()
  menuStatus.value = ''
  const { signal } = request = new AbortController()
  lookingUp.value = true
  metricQueried.value = true
  try {
    const [response, metrics] = await Promise.all([
      api.post('/semantics/match', { question: query }, { signal }),
      catalogRows('/semantics/metrics', 'metrics', signal),
    ])
    if (signal.aborted) return
    catalog.value.metrics = metrics || []
    const payload = resolveMetric(query, metrics || [], response.data || {}, selectedId)
    const context = payload.context
    if (context?.metric_id === 'expense.accommodation.standard') {
      const docs = await catalogRows('/documents/catalog', 'documents', signal)
      if (signal.aborted) return
      catalog.value.documents = docs || []
      const result = await readPolicy(query, { documents: docs || [], documentsFailed: !docs }, signal)
      if (signal.aborted) return
      policyMatch.value = result.match
      policyNotice.value = result.notice
      alternatives.value = result.files || []
    }
    if (context?.source_scope?.length) {
      const tables = await api.get('/data-files', { signal }).catch(() => null)
      if (signal.aborted) return
      tableNames.value = (tables?.data?.files || []).filter(file => context.source_scope.includes(file.filename)
        || context.source_scope.includes(file.dataset_id)).map(file => file.filename)
    }
    metricContext.value = context || null
    metricEvidence.value = { definitionSource: payload.definition_source, provenance: payload.provenance }
  } catch (err) {
    if (signal.aborted) return
    evidenceDenied.value = isPermissionDenied(err)
    evidenceError.value = evidenceDenied.value
      ? '当前账号没有查看计算规则的权限。'
      : '暂时无法查询计算规则，请稍后重试。'
  } finally {
    if (!signal.aborted) {
      lookingUp.value = false
      await nextTick()
      if (!signal.aborted) revealCard()
    }
  }
}

// 整屏重取：四个数字那一腿与这一格各自取各自的数，趋势这一发排在聚合成功之后 ——
// 聚合都读不到时整屏是错误脸，那一格本来也不在屏上。
async function reloadScreen() {
  await loadDashboard()
  if (!error.value) await loadTrend()
}

onMounted(async () => {
  if (!access.value.canAnalyze) {
    loading.value = false
    await loadDocumentRows()
  } else {
    await loadDashboard()
  }
  if (pageLifetime.signal.aborted) return
  await restoreDocumentFocus()
  if (access.value.canAnalyze && !error.value) await loadTrend()
})
</script>

<template>
  <div class="dashboard-panel reference-dashboard" data-testid="dashboard-panel">
    <DailyBrief />
    <WorkspaceGuide :resuming="resuming" :resume-message="resumeMessage" @goto="openShortcut" @resume="resumeLatestSession" />
    <UiLoadingState v-if="loading" label="正在加载工作概况" />
    <UiErrorState
      v-else-if="error"
      :title="errorTitle"
      :description="error"
      :retryable="!denied"
      retry-text="重新加载"
      :busy="loading"
      @retry="reloadScreen"
    />

    <template v-else>
      <template v-if="access.canAnalyze">
      <section class="activity-block">
      <div class="activity-header">
        <h2>工作概况</h2>
        <UiButton v-if="myAlerts" size="sm" variant="ghost" label="分配给我的异常" data-testid="dashboard-my-alerts" @click="router.push(myAlerts)" />
      </div>
      <section class="kpi-grid" data-testid="dashboard-kpis" aria-describedby="dashboard-scope-note">
        <UiButton
          v-for="item in kpis"
          :key="item.id"
          type="button"
          variant="secondary"
          :class="['reference-kpi', `tone-${item.tone}`]"
          :data-testid="`dashboard-kpi-${item.id}`"
          :data-alert-state="item.state"
          :data-target="item.target"
          :title="item.hint"
          @click="emit('goto', item.target)"
        >
          <span class="kpi-icon">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="item.icon" /></svg>
          </span>
          <span class="kpi-copy">
            <small>{{ item.label }}</small>
            <strong>{{ item.value }}</strong>
            <em>{{ item.delta }}</em>
          </span>
        </UiButton>
      </section>
      <p id="dashboard-scope-note" class="demo-note kpi-scope" data-testid="dashboard-scope-note">{{ scopeNote }}</p>
      </section>

      </template>
      <section class="dashboard-bottom-grid">
        <article ref="recentDocuments" class="reference-card list-card">
          <header class="reference-card-head">
            <h2>最新文档</h2>
            <UiButton
              type="button"
              size="sm"
              variant="ghost"
              label="查看全部 ›"
              data-testid="dashboard-goto-docs"
              @click="emit('goto', 'docs')"
            />
          </header>
          <UiLoadingState v-if="documentsLoading" label="正在加载最近文档…" size="sm" dense />
          <UiErrorState
            v-else-if="documentsFailure"
            :title="documentsFailure.title"
            :description="documentsFailure.description"
            :retryable="!documentsFailure.denied"
            retry-text="重新加载"
            dense
            @retry="loadDocumentRows"
          />
          <div v-if="documents.length" class="reference-list">
            <UiButton
              v-for="item in documents.slice(0, 3)"
              :key="documentName(item)"
              type="button"
              variant="secondary"
              class="reference-list-row"
              data-testid="dashboard-doc-row"
              @click="openRecentDocument(item)"
            >
              <span class="row-icon">
                <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 3h8l4 4v14H6zM14 3v5h5M9 13h6M9 17h6" /></svg>
              </span>
              <span>
                <strong>{{ documentName(item) }}</strong>
                <small data-testid="dashboard-doc-index">{{ indexStatusText(item) }}</small>
              </span>
              <span class="chip" data-testid="dashboard-doc-parse">{{ parseStatusText(item) }}</span>
            </UiButton>
          </div>
          <UiEmptyState v-else-if="!documentsFailure && !documentsLoading" :title="access.canUpload ? '上传制度或业务文档后显示在这里' : '暂无可查看的文档'" dense />
        </article>

        <article v-if="access.canManageAlerts" class="reference-card risk-card" data-testid="dashboard-risk-card">
          <header class="reference-card-head">
            <div><h2>最近告警</h2></div>
            <UiButton
              type="button"
              size="sm"
              variant="ghost"
              label="查看全部 ›"
              data-testid="dashboard-goto-insights"
              @click="emit('goto', 'insights')"
            />
          </header>
          <UiErrorState
            v-if="alertFailure"
            :title="alertFailure.title"
            :description="alertFailure.description"
            :code-label="alertFailure.codeLabel"
            :retryable="alertFailure.retryable"
            retry-text="重新加载"
            dense
            @retry="loadRiskRows"
          />
          <div v-else-if="alertRows.length" class="risk-list">
            <UiButton
              v-for="(item, index) in alertRows"
              :key="item.id || `row-${index}`"
              type="button"
              variant="secondary"
              class="risk-item"
              data-testid="dashboard-risk-row"
              @click="openRecentAlert(item)"
            >
              <span class="risk-icon">
                <svg viewBox="0 0 24 24" aria-hidden="true">
                  <path d="m12 4 8 4v5c0 3.8-2.6 6.4-8 8-5.4-1.6-8-4.2-8-8V8zM12 9v4M12 16v.01" />
                </svg>
              </span>
              <span class="risk-copy"><strong>{{ item.followup ? item.message.split(' · ')[0] + ' · ' + item.statusLabel : item.message }}</strong></span>
              <span class="risk-time">{{ item.createdAt }}</span>
            </UiButton>
            <p class="demo-note">显示最近 {{ alertRows.length }} 条。更多记录见「异常提醒」。</p>
          </div>
          <UiEmptyState v-else title="当前没有异常线索" :description="ALERTS_EMPTY_DESCRIPTION" dense />
        </article>
      </section>
      <section class="dashboard-tools">
        <details ref="ruleCard" class="reference-card list-card evidence-card" @toggle="revealCard">
          <summary><Calculator :size="20" aria-hidden="true" />查计算规则<ChevronRight :size="18" aria-hidden="true" /></summary>
          <header class="reference-card-head">
            <p class="demo-note">{{ policyMatch?.indexed ? '可以带上这份制度继续问' : '可带着问题去问答里编辑' }}</p>
            <UiButton type="button" size="sm" variant="ghost" label="去提问 ›" data-testid="dashboard-goto-chat"
              :disabled="lookingUp" @click="prepareQuestion(metricQuery.trim())" />
          </header>
          <UiSearchSuggestions
            v-model="metricQuery" label="计算规则名称" placeholder="例如：住宿费标准"
            class="evidence-query" :items="choices" :status="menuStatus" @open="loadSuggestions" @update:model-value="resetLookup"
            @select="selectSuggestion" @submit="lookupMetric()"
          >
            <UiButton type="button" size="sm" variant="primary" label="查询"
              data-testid="dashboard-metric-lookup" :disabled="!metricQuery.trim()" :loading="lookingUp"
              @click="lookupMetric()" />
          </UiSearchSuggestions>
          <UiErrorState
            v-if="evidenceError"
            :title="evidenceDenied ? '当前账号不能查询计算规则' : '暂时无法查询计算规则'"
            :description="evidenceError" :retryable="!evidenceDenied" retry-text="重新查询" dense
            @retry="lookupMetric()"
          />
          <div v-else-if="metricContext" class="rule-result" data-testid="dashboard-evidence" aria-live="polite">
            <section v-if="policyMatch" class="rule-policy">
              <div class="policy-head">
                <strong>住宿费标准 <small>{{ policyPeriod.label }}</small></strong>
                <UiButton variant="secondary" size="sm" data-testid="dashboard-policy-open" label="查看原文"
                  @click="openOriginal(policyMatch)" />
              </div>
              <p class="policy-excerpt" data-testid="dashboard-policy-excerpt">{{ policyMatch.clause.excerpt }}</p>
              <p>{{ policyMatch.filename }} · 第 {{ policyMatch.version }} 版</p>
              <p>{{ policyMatch.clause.date }} 原文摘录，请核对适用条件。</p>
              <p v-if="!policyMatch.indexed">去提问时只带入这段原文，不会选择同名的最新版。</p>
            </section>
            <p v-if="policyNotice">{{ policyNotice }}</p>
            <div v-if="alternatives.length" class="policy-links">
              <UiButton v-for="file in alternatives" :key="file.filename + file.version"
                variant="ghost" size="sm" :label="file.filename + ' · 第 ' + file.version + ' 版'"
                @click="openOriginal(file)" />
            </div>
            <component :is="policyMatch ? 'details' : 'div'" class="rule-details">
              <summary v-if="policyMatch">系统如何计算</summary>
              <strong v-else>{{ metricContext.metric_name }}</strong>
              <p v-if="metricContext.definition">{{ metricContext.definition }}</p>
              <p v-if="metricContext.formula">计算方法　{{ metricContext.formula }}</p>
              <p v-if="metricContext.unit">单位　{{ metricContext.unit }}</p>
              <p v-if="metricContext.source_scope?.length">适用表　{{ tableNames.join('、') || '暂时无法确认可用的数据表' }}</p>
              <div class="rule-source">
                <span data-testid="dashboard-evidence-source">{{ evidenceSourceText }}</span>
                <b v-if="evidenceVerified" data-testid="dashboard-evidence-verified">已按制度核对</b>
                <span v-else data-testid="dashboard-evidence-unverified">{{ evidenceVerdictText }}</span>
              </div>
            </component>
          </div>
          <p v-else class="demo-note" role="status">{{ lookingUp ? '正在查找规则和相关制度…' : evidenceHintText }}</p>
          <UiDialog v-model="originalOpen" title="制度原文" size="lg" @close="previewRequest?.abort()"
            :description="original ? original.filename + ' · 第 ' + original.version + ' 版' : ''">
            <p v-if="originalError" role="alert">{{ originalError }}</p>
            <UiLoadingState v-else-if="!original" label="正在打开原文…" dense />
            <template v-else>
              <p v-if="original.text" class="policy-original">{{ original.text }}</p>
              <p v-if="!original.text || original.truncated">这里无法展示全文，请到文档页查看。</p>
              <UiButton v-if="!original.text || original.truncated" label="前往文档页"
                @click="router.push({ name: 'docs', query: { document: original.filename, version: String(original.version) } })" />
            </template>
            <template #footer="{ close }">
              <UiButton label="返回查询" data-testid="dashboard-policy-close" @click="close" />
            </template>
          </UiDialog>
        </details>
        <details v-if="access.canAnalyze" class="reference-card trend-card" data-testid="dashboard-trend-card">
          <summary id="dashboard-trend-title"><TrendingUp :size="20" aria-hidden="true" />{{ access.canManageAlerts ? '资料与告警趋势' : '资料变化趋势' }}<ChevronRight :size="18" aria-hidden="true" /></summary>
          <header class="reference-card-head">
            <div>
              <p>{{ trendHeadNote }}</p>
            </div>
            <UiButton size="sm" variant="ghost" label="去上传数据 ›" @click="emit('goto', 'data')" />
          </header>
          <div class="trend-window-tools" data-testid="dashboard-trend-tools">
            <UiButton
              size="sm"
              variant="ghost"
              label="按月"
              :aria-pressed="trendPeriod === 'month' ? 'true' : 'false'"
              @click="setTrendPeriod('month')"
            />
            <UiButton
              size="sm"
              variant="ghost"
              label="按周"
              :aria-pressed="trendPeriod === 'week' ? 'true' : 'false'"
              @click="setTrendPeriod('week')"
            />
            <UiSelect
              size="sm"
              :block="false"
              label="统计范围"
              :model-value="trendBuckets"
              :options="periodOptions"
              @change="setTrendBuckets"
            />
          </div>
          <UiLoadingState v-if="trendLoading" :label="trendView.text" size="sm" :rows="2" dense />
          <div v-else-if="trendFailure" class="trend-failure" data-testid="dashboard-trend-failed">
            <UiErrorState
              :title="trendView.title"
              :description="trendView.description"
              :retryable="trendView.retryable"
              retry-text="重新加载"
              dense
              @retry="loadTrend"
            />
          </div>
          <p v-else-if="!trendReal" class="demo-note" data-testid="dashboard-trend-empty">{{ trendView.text }}</p>
          <div v-else class="trend-body" data-testid="dashboard-trend-ready">
            <div class="trend-scroll" role="region" aria-labelledby="dashboard-trend-title" tabindex="0">
              <table class="trend-table" data-testid="dashboard-trend-table">
                <caption class="trend-caption">
                  新增数量 · {{ trendView.windowLabel }} · {{ trendView.timeZone === 'Asia/Shanghai' ? '北京时间' : trendView.timeZone }}
                  <span class="trend-swipe">左右滑动查看其他列</span>
                </caption>
                <thead>
                  <tr>
                    <th scope="col">期间</th>
                    <th scope="col">新增文档<span>（篇）</span></th>
                    <th scope="col">已读取内容<span>（篇）</span></th>
                    <th scope="col">新增数据表<span>（个）</span></th>
                    <th v-if="trendView.alertsColumn" scope="col">新增告警<span>（条）</span></th>
                    <th v-if="trendView.alertsColumn" scope="col">当时待确认<span>（条）</span></th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="row in trendView.rows" :key="row.bucket" data-testid="dashboard-trend-row">
                    <th scope="row">{{ row.label }}</th>
                    <td class="trend-cell-count">
                      <span class="trend-bar" aria-hidden="true"><i :style="{ width: row.documentsWidth }"></i></span>
                      <b data-testid="dashboard-trend-documents">{{ row.documents }}</b>
                    </td>
                    <td class="trend-cell-count" data-testid="dashboard-trend-ready-count">{{ row.documentsReady }}</td>
                    <td class="trend-cell-count" data-testid="dashboard-trend-datasets">{{ row.datasets }}</td>
                    <td v-if="trendView.alertsColumn" class="trend-cell-count" data-testid="dashboard-trend-alerts">{{ row.alerts }}</td>
                    <td v-if="trendView.alertsColumn" class="trend-cell-count" data-testid="dashboard-trend-alerts-open">{{ row.alertsOpen }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <details class="trend-statistics">
              <summary>统计说明</summary>
            <p class="demo-note trend-alerts-note" data-testid="dashboard-trend-alerts-note">{{ trendView.alertsNote }}</p>
            <p class="demo-note trend-undated-note" data-testid="dashboard-trend-undated-note">{{ trendView.undatedNote }}</p>
            <ul class="trend-notes" data-testid="dashboard-trend-notes">
              <li v-for="(note, index) in trendView.notes" :key="index">{{ note }}</li>
            </ul>
            </details>
          </div>
        </details>
      </section>
    </template>
  </div>
</template>

<style scoped>
.activity-block { background: var(--surface-1); border: 1px solid var(--border-1); border-radius: 12px; padding: 12px 20px; }
.reference-dashboard .activity-header { margin-top: 0; padding-bottom: 10px; border-bottom: 1px solid var(--border-1); }
.reference-dashboard .activity-block .kpi-grid { border: 0; padding: 10px 0; }
.reference-dashboard .activity-block .kpi-copy strong { color: var(--text-1); font-size: 27px; font-variant-numeric: tabular-nums; }
.reference-dashboard .activity-block .kpi-copy em { color: var(--text-2); }
.reference-dashboard .activity-block .kpi-scope { margin: 0; color: var(--text-2); font-size: 12px; }
.dashboard-tools { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); align-items: start; gap: 14px; }
.dashboard-tools > .reference-card { display: block; }
.dashboard-tools > details[open], .dashboard-tools > details:only-child { grid-column: 1 / -1; }
.dashboard-tools > details > summary { list-style: none; display: flex; align-items: center; gap: 10px; font-size: 16px; font-weight: 650; color: var(--text-1); cursor: pointer; line-height: 1.8; }
.dashboard-tools > details > summary svg { color: var(--accent); }
.dashboard-tools > details > summary svg:last-child { margin-left: auto; }
.dashboard-tools > details[open] > summary svg:last-child { transform: rotate(90deg); }
@media (max-width: 760px) {
  .activity-block { padding: 12px; }
  .dashboard-tools { grid-template-columns: minmax(0,1fr); }
}

.reference-dashboard .evidence-card { min-width: 0; scroll-margin: 88px 0 120px; }
.reference-dashboard .evidence-card[open] { padding-bottom: 20px; }
.reference-dashboard .evidence-card .reference-card-head { gap: 8px; margin-top: 12px; }
.reference-dashboard .evidence-card .reference-card-head .ui-button { flex: none; font-size: 14px; }
.reference-dashboard .evidence-card .evidence-query { display: block; margin: 4px 0 12px; }
.reference-dashboard .evidence-card .evidence-query :deep(input) { min-height: 44px; font-size: 16px; border-radius: 10px; }
.reference-dashboard .evidence-card .evidence-query .ui-button { white-space: nowrap; min-width: 72px; min-height: 44px; font-size: 14px; border-radius: 10px; }
.reference-dashboard .evidence-card .demo-note { margin: 0; line-height: 1.6; font-size: 14px; }
.rule-result { display: grid; gap: 10px; color: var(--ink-soft); font-size: 14px; line-height: 1.65; overflow-wrap: anywhere; }
.rule-result p { margin: 0; }
.rule-result strong { font-size: 16px; color: var(--ink); }
.rule-policy { background: var(--surface-3); border-radius: 12px; padding: 14px 16px; }
.rule-policy p.policy-excerpt { font-size: 17px; margin: 8px 0; font-weight: 600; color: var(--ink); white-space: pre-line; }
.policy-head, .policy-links, .rule-source { display: flex; align-items: center; gap: 4px 12px; flex-wrap: wrap; }
.policy-head { justify-content: space-between; }
.policy-head small { font-weight: 500; color: var(--ink-soft); }
.policy-links .ui-button { white-space: normal; text-align: left; height: auto; min-height: 38px; padding: 4px; }
.rule-details { padding-top: 10px; border-top: 1px solid var(--line); }
.rule-details summary { cursor: pointer; font-weight: 600; padding: 6px 0; color: var(--ink); }
.rule-source { margin-top: 4px; font-size: 13px; }
.rule-source b { color: var(--green); }
.policy-original { white-space: pre-wrap; overflow-wrap: anywhere; font-size: 16px; line-height: 1.8; color: var(--ink); }
@media (max-width: 760px) {
  .dashboard-tools { padding-bottom: calc(90px + env(safe-area-inset-bottom)); }
  .policy-head small { display: block; }
  .rule-policy { padding: 12px; }
}
.reference-dashboard details.trend-card { display: block; min-height: 0; }
.reference-dashboard .trend-card > summary { font-size: 16px; font-weight: 650; color: var(--text-1); cursor: pointer; line-height: 1.8; }
.reference-dashboard .trend-card[open] > summary { margin-bottom: 10px; }
.reference-dashboard .trend-card .trend-window-tools { align-items: flex-end; }
.reference-dashboard .trend-scroll { isolation: isolate; }
.reference-dashboard .evidence-card .reference-card-head, .reference-dashboard .list-card .reference-card-head { margin-bottom: 8px; }

.activity-header { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-top: 8px; }
.activity-header h2 { margin: 0; font-size: 17px; }
.reference-dashboard .kpi-grid { grid-template-columns: repeat(auto-fit, minmax(148px, 1fr)); gap: 0; background: var(--surface-1); padding: 8px; border: 1px solid var(--border-1); border-radius: 12px; }
.reference-dashboard .kpi-grid .reference-kpi { border: none; box-shadow: none; background: transparent; white-space: normal; }
.reference-dashboard .kpi-grid .reference-kpi:hover { background: var(--surface-3); }
.reference-dashboard .kpi-grid .reference-kpi::after { content: none; }
.reference-dashboard .kpi-copy small { font-size: 14px; }
.reference-dashboard .kpi-copy em { font-size: 12px; }
.reference-dashboard .dashboard-bottom-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.reference-dashboard .dashboard-main-grid:has(> :only-child), .reference-dashboard .dashboard-bottom-grid:has(> :only-child) { grid-template-columns: minmax(0, 1fr); }
.reference-dashboard .reference-card { border-radius: 12px; box-shadow: none; min-width: 0; }
.reference-dashboard .reference-card-head h2 { font-size: 16px; }
.reference-dashboard .reference-card-head p, .reference-dashboard .reference-card-head button,
.reference-dashboard .trend-table, .reference-dashboard .demo-note { font-size: 13px; }
.reference-dashboard .reference-list-row strong, .reference-dashboard .risk-copy strong { font-size: 14px; }
@media (max-width: 1020px) {
  .reference-dashboard .dashboard-main-grid, .reference-dashboard .dashboard-bottom-grid { grid-template-columns: minmax(0, 1fr); }
}
@media (max-width: 760px) {
  .reference-dashboard .kpi-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .reference-dashboard .kpi-grid .reference-kpi { padding: 10px; min-width: 0; gap: 8px; }
  .reference-dashboard .kpi-grid .kpi-icon { display: none; }
  .reference-dashboard .kpi-grid:has(> :nth-child(3):last-child) { grid-template-columns: repeat(3, minmax(0, 1fr)); }
}

/* 口径提示贴在数字下面：只看数字的人也要看得见它是按谁的范围算出来的。 */
.kpi-scope {
  margin-top: -8px;
}

/* 告警位没有数字（没权限 / 读不出来）时，副文案不许借用「一切正常」的那盏绿灯。 */
.reference-kpi[data-alert-state='denied'] .kpi-copy em,
.reference-kpi[data-alert-state='unreadable'] .kpi-copy em {
  color: var(--ink-soft);
}

/* ==========================================================================
 * R410 · 上面这八枚裸 <button> 接进 ./ui 的 UiButton 之后的基线复位
 *
 * 原语给每一档都配了盒子（flex 居中、控件高、字族字重行高、1px 边框、焦点环），
 * 而这一屏这八枚在 theme.css 里各有自己那一格脸（.reference-kpi / .risk-item /
 * .reference-list-row / .quick-grid button / .reference-card-head button /
 * .evidence-query button）。这里只补【原语会改、而 theme.css 对这同一个元素一个字
 * 都没写】的那几格，一条裸色值都不添：唯一的色名是 var(--cyan)，全站那一句焦点环。
 *
 * 权重一律停在「一枚类名 + scoped 属性」＝(0,2,0)，或再带一档 (0,3,0)/(0,4,0)：
 * 刚好赢过原语的 .ui-button (0,1,0) 与 .ui-button--*:hover:not(:disabled) (0,3,0)，
 * 而 theme.css 打在后面的那些规则（.reference-workbench .reference-kpi 与窄屏那几条
 * 响应式）同权重而它在后，仍然压得住本块 —— 复位不许把点亮态与窄屏版式顶掉。
 *
 * 卡头那三枚「查看全部 ›」与「查询」刻意【不】写复位：theme.css 的
 * .reference-card-head button (0,1,1) / .evidence-query button (0,1,1) 已经把
 * padding / color / background / font-size / font-weight 五格自己声明过了，重复一遍
 * 就是拿 (0,2,0) 去顶 theme.css；档位照 R341 落在同一屏里已经上屏的那三枚原语
 * （卡头「去上传数据 ›」与「按月 / 按周」）同一档，四枚卡头按钮从此长得一样。
 * ==========================================================================*/

/* 一、原语把默认插槽包进一层 .ui-button__label。这一层要从布局里撤掉，图标、正文、
   状态格才回到按钮自己那根 flex / grid 轴上，与接原语前同一排布。子组件内部的节点拿不到
   scoped 属性，走仓里既有的 :deep() 写法（App.vue 与 DataPanel.vue 同一条手法）。 */
.reference-kpi :deep(.ui-button__label),
.risk-item :deep(.ui-button__label),
.reference-list-row :deep(.ui-button__label),
.quick-grid :deep(.ui-button__label) {
  display: contents;
}

/* 二、撤掉那一层之后，「这一行的第二格是纵向堆叠」那条 theme.css 规则
   （.reference-list-row > span:nth-child(2)）落在 wrapper 上、第二格反而没人管了：
   nth-child 认的是 DOM 树不是布局树，display: contents 撤不掉它。原样接回第二格。 */
.reference-list-row :deep(.ui-button__label > span:nth-child(2)) {
  display: grid;
  gap: 3px;
  min-width: 0;
}

/* 三、theme.css 的 .quick-grid button span 管的是那一格图标（18px 与图标色）。插槽
   那一层现在也是 button 的后代 span，会把这两值吃进去再往下传给文字。撤掉的只是布局盒，
   继承链得接回按钮：文字仍是按钮那一档 10px 与那一层正文色，图标那一格不受影响。 */
.quick-grid :deep(.ui-button__label) {
  color: inherit;
  font-size: inherit;
}

/* 四、原语会改、theme.css 对这四处一个字都没写的四格：主轴排布、字族、字重、行高。
   这一屏的按钮原本全走 theme.css 那句 button { font: inherit }，这里逐条接回 inherit；
   justify-content 接回 normal（flex 那一枚等于 flex-start，grid 那三枚等于 stretch 轴起点）。 */
.reference-kpi,
.risk-item,
.reference-list-row,
.quick-grid .ui-button {
  justify-content: normal;
  font-family: inherit;
  font-weight: inherit;
  line-height: inherit;
}

/* 五、两枚行控件：theme.css 没给它们写 min-height，原语那一档 40px 会把行顶高两像素；
   快速操作那一枚是 grid，原语的 align-items: center 会把两行摆进拉伸过的行轨里。 */
.risk-item,
.reference-list-row {
  min-height: auto;
}

.quick-grid .ui-button {
  align-items: stretch;
}

/* 六、焦点环仍指全站那一句（theme.css 的 button:focus-visible：--cyan / 3px）：原语给的
   --accent + 2px 会把这一屏的键盘焦点换成另一种颜色与另一种偏移。卡头那三枚按
   data-testid 前缀点名，不连 R341 那一枚一起改脸。 */
.reference-kpi:focus-visible,
.risk-item:focus-visible,
.reference-list-row:focus-visible,
.quick-grid .ui-button:focus-visible,
.evidence-query .ui-button:focus-visible,
.reference-card-head .ui-button[data-testid^="dashboard-goto"]:focus-visible {
  outline: 2px solid var(--cyan);
  outline-offset: 3px;
}
.trend-body { container-type: inline-size; }
.trend-swipe { display: none; }
@container (max-width: 420px) {
  .trend-swipe { display: block; color: var(--accent); margin-top: 4px; }
  .trend-table :is(th, td) {
    box-sizing: border-box;
    min-width: 31cqi;
    width: 31cqi;
    padding-inline: 4px;
    white-space: normal;
    vertical-align: middle;
  }
  .trend-table th:first-child { min-width: 38cqi; width: 38cqi; text-align: left; }
  .trend-table thead th { font-size: 12px; white-space: nowrap; }
  .trend-table thead th span { display: block; font-weight: 400; }
  .trend-table th[scope=row] { font-family: inherit; }
  .trend-table .trend-bar { width: 28px; }
}
.trend-statistics { margin-top: 10px; }
.trend-statistics summary { cursor: pointer; padding-block: 10px; }
@media (max-width: 760px) {
  .trend-caption { position: sticky; left: 0; width: fit-content; }
  .trend-scroll {
    overflow: auto;
  }

  .trend-table thead th:first-child { z-index: calc(var(--z-dropdown) + 1); }
  .trend-table tbody th:first-child { z-index: 1; }
  .trend-table th:first-child {
    position: sticky;
    left: 0;
    background: var(--surface-1);
  }

  .risk-item {
    grid-template-columns: 24px minmax(0, 1fr);
  }

  .risk-time {
    grid-column: 2;
  }

  .risk-copy strong,
  .reference-list-row strong {
    white-space: normal;
    overflow-wrap: anywhere;
  }
}
</style>
