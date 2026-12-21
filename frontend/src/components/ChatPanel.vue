<script>
/**
 * R174 · 冷启动深链：`/chat?session=<会话号>&request=<轮号>` 要落到那一轮
 *
 * 一句话：同事把链接发过来，打开的人看到的就该是那一轮，而不是登录页、也不是最新一轮。
 * 这件事今天做不到 —— 本面板原先只读 `?lane=` 那一枚参数（R141 的落点），session / request
 * 两枚写进地址就没人读（R168 的 chatAnchor 一直在往地址上挂它们，落点却是空的）。
 *
 * 为什么这一段纯逻辑住在普通 <script> 块里（与 hitl/HitlPendingRow.vue 同一写法）：
 * 深链的四种落不到只有交给真函数跑得一遍才算验过 —— 放在 <script setup> 里，node +
 * @vue/server-renderer 既拿不到 ref 也等不到 promise，测试就只能去扫源码，那是自欺。
 * 状态机本身不碰网络也不碰 DOM：读正文、切会话、交回 store 三件事一律由调用方递进来，
 * 所以用例调的就是面板自己调的那一枚函数，不是它的副本。
 */
import { documentTextLocation } from '../lib/documentLocation'
import {
  adoptBackendSession,
  DEEP_LINK_ID_RE,
  localMessagesOf,
  hasCachedDocumentEvidence,
  readBackendSession,
  SESSION_READ,
} from '../lib/sessions'

/**
 * 深链那两枚参数的形状就是 lib/sessions.js 的 DEEP_LINK_ID_RE 那一枚：地址里的写法与后端认的
 * 写法必须只有一本账，所以这里是 import 而不是再抄一遍正则（普通 <script> 块与 <script setup>
 * 同属一个模块作用域，HitlPendingPanel.vue 同此写法）。后端两枚 id 都在十六进制族里：
 * uuid hex / req-<hex> / 本地 genId 的 base36。
 */
export const DEEP_ID_SHAPE = DEEP_LINK_ID_RE

/**
 * 每一张脸：blocking = 这一屏下面什么都不该画（连别人正在看的那条会话也不该顶上来）；
 * retry = 只给「再问一次后端有可能换个结果」的那一张，无权与「没有」都不给重试（判据④）。
 *
 * 九句两两不同（判据①第 4 件要分的四类，加上今天真的分得出来的另几类）：
 *   四类里「后端读不到」= unreachable 那一句，「不是你的」= not_yours，
 *   「这一轮不存在」= turnMissing，「参数缺失或格式不对」= bad-session / bad-request 两句。
 *   noTurnIds 那一句是 R174 实取后端之后多出来的一格：它既不是「没有这一轮」也不是「读不到」，
 *   而是「后端把正文给了、但正文里没有轮号可对」，所以它单独占一张脸，不与任何一张并格。
 */
export const DEEP_LINK_FACES = {
  'bad-session': {
    blocking: true, tone: 'warn', retry: false,
    text: '对话链接不完整，请重新复制链接。',
  },
  'bad-request': {
    blocking: false, tone: 'warn', retry: false,
    text: '已打开对话，链接中的问题编号无效。',
  },
  [SESSION_READ.notFound]: {
    blocking: true, tone: 'error', retry: false,
    text: '无法打开原分析：记录不存在，或当前账号没有访问权限。你仍可返回成果中心查看和下载文件。',
  },
  [SESSION_READ.notYours]: {
    blocking: true, tone: 'error', retry: false,
    text: '当前账号无权查看这段对话。请切换账号或联系管理员。',
  },
  [SESSION_READ.unreachable]: {
    blocking: true, tone: 'error', retry: true,
    text: '暂时无法读取对话，请稍后重试。',
  },
  [SESSION_READ.badBody]: {
    blocking: true, tone: 'error', retry: false,
    text: '收到的对话内容不完整，暂时无法显示。请联系管理员。',
  },
  noTurnIds: {
    blocking: false, tone: 'warn', retry: false,
    text: '这段对话缺少问题编号，请在下方查找原问题。',
  },
  turnMissing: {
    blocking: false, tone: 'error', retry: false,
    text: '未找到链接中的问题，已打开整段对话。',
  },
  answerPending: {
    blocking: false, tone: 'info', retry: true,
    text: '还没有可显示的回答。检查原结果不会重新提问。',
  },
  sessionOnly: {
    blocking: false, tone: 'info', retry: false,
    text: '链接指向整段对话，已为你打开。',
  },
}

const deepIdOf = value => (
  typeof value === 'string' && DEEP_ID_SHAPE.test(value.trim()) ? value.trim() : ''
)

/** 地址里那两枚参数 → 一次落点请求。没写这两枚就不是深链（返回 null，正常进这一屏）。 */
export function deepLinkFromQuery(query) {
  const bag = query && typeof query === 'object' ? query : {}
  if (bag.session === undefined && bag.request === undefined) return null
  const session = deepIdOf(bag.session)
  if (!session) return { session: '', request: '', bad: 'bad-session' }
  if (bag.request === undefined) return { session, request: '', bad: '' }
  const request = deepIdOf(bag.request)
  // 轮号写坏了但会话号是好的：不整条链接一起作废，会话照开，只多说一句轮号不认。
  if (!request) return { session, request: '', bad: 'bad-request' }
  return { session, request, bad: '' }
}

const turnIdOf = row => {
  if (!row || typeof row !== 'object') return ''
  const value = row.requestId === undefined || row.requestId === null || row.requestId === ''
    ? row.request_id
    : row.requestId
  return typeof value === 'string' ? value.trim() : ''
}

/**
 * 在一份消息里找那一轮。只按字面比轮号，一次模糊匹配都不做（位次、时间、内容长度全都不算证据）。
 * hasIds 单独报出来：整份都没轮号时，「找不到」这句话就不许说成「这一轮不存在」。
 */
export function locateDeepTurn(list, requestId) {
  const rows = Array.isArray(list) ? list : []
  const wanted = typeof requestId === 'string' ? requestId.trim() : ''
  const ids = rows.map(turnIdOf).filter(Boolean)
  return {
    hasIds: ids.length > 0,
    found: Boolean(wanted) && ids.indexOf(wanted) >= 0,
    index: wanted ? rows.findIndex(row => turnIdOf(row) === wanted) : -1,
  }
}

/** 一次「后端有没有这一条」的读数 → 该说哪一句。认得的四种各一张脸，认不出的不许并成「没有」。 */
export function deepLinkFaceOfRead(read) {
  const outcome = read && typeof read === 'object' ? String(read.outcome || '') : ''
  // 正文到手不是一张脸：它是「接着往下走」的那一态，所以 found 要在这里就被摘出去。
  if (outcome === SESSION_READ.found) return ''
  return Object.prototype.hasOwnProperty.call(DEEP_LINK_FACES, outcome) ? outcome : SESSION_READ.badBody
}

/**
 * 「这一轮到底在哪」的结论只算一次：本机那条路与后端那条路都汇到这里，两腿不各写一套判定
 * （判据①第 2 件的原话是两条路落到同一份 store，这里落到的是同一份结论）。
 */
export function concludeDeepTurn(link, list, from) {
  const base = { face: '', session: link.session, request: link.request, turn: -1, from }
  if (from === 'backend' && (!link.request || turnIdOf(list.at(-1)) === link.request) && awaitsAnswer(list)) {
    return { ...base, state: 'session', face: 'answerPending' }
  }
  if (!link.request) {
    // 轮号写坏了与会话号没问题：都不该假装定位到了某一轮，各说一句各的事。
    return { ...base, state: 'session', face: link.bad === 'bad-request' ? 'bad-request' : 'sessionOnly' }
  }
  const at = locateDeepTurn(list, link.request)
  if (!at.hasIds) return { ...base, state: 'session', face: 'noTurnIds' }
  if (!at.found) return { ...base, state: 'session', face: 'turnMissing' }
  return { ...base, state: 'turn', turn: at.index }
}

/**
 * 本地那一腿：判据①第 1 件要的是「本机有这一条就直接定位」，一次请求都不该发，
 * 所以它必须是同步的 —— 冷启动的第一帧就能画出结论，而不是先闪一下别人的最新一条。
 * 返回 null = 本机没有这一条，得交给后端那一腿。
 *
 * deps 三件都是面板递进来的真通道，本文件不自己碰网络也不自己碰 DOM：
 *   localMessages(id) 本机 store 里这一条的正文（lib/sessions.js::localMessagesOf）
 *   readSession(id)   本机没有时向后端取正文（lib/sessions.js::readBackendSession）
 *   adopt(id, list)   取到的正文交回【同一份】store（lib/sessions.js::adoptBackendSession）
 *   switchTo(id)      站内点击与冷启动共用的那一次切换（lib/sessions.js::switchSession）
 */
export function resolveLocalDeepLink(deps = {}) {
  const link = deepLinkFromQuery(deps.query)
  if (!link) return { state: 'none', face: '', session: '', request: '', turn: -1, from: '' }
  if (link.bad === 'bad-session') {
    return { state: 'face', face: 'bad-session', session: '', request: '', turn: -1, from: '' }
  }
  const list = typeof deps.localMessages === 'function' ? deps.localMessages(link.session) : null
  if (!Array.isArray(list)) return null
  if (typeof deps.switchTo === 'function') deps.switchTo(link.session)
  return concludeDeepTurn(link, list, 'local')
}

/** 后端那一腿：本机没有这一条时，先向后端问「这一条你那儿有正文吗」，再走同一枚结论。 */
export async function resolveDeepLinkWith(deps = {}) {
  const local = resolveLocalDeepLink(deps)
  if (local && local.state !== 'none') return local
  const link = deepLinkFromQuery(deps.query)
  if (!link || link.bad === 'bad-session') return local
  const read = typeof deps.readSession === 'function' ? await deps.readSession(link.session) : null
  if (deps.isCurrent && !deps.isCurrent()) return null
  const face = deepLinkFaceOfRead(read)
  if (face) return { state: 'face', face, session: link.session, request: link.request, turn: -1, from: 'backend' }
  if (!Array.isArray(read.messages)) {
    return { state: 'face', face: SESSION_READ.badBody, session: link.session, request: link.request, turn: -1, from: 'backend' }
  }
  // 交回同一份 store 之后再定位：站内点击与冷启动看的、滚的、标的都是 store 里这一份。
  if (typeof deps.adopt === 'function') deps.adopt(link.session, read.messages)
  // 两条路共用同一次切换落在同一份 store 上（后端那一腿 adopt 已经把它设成当前这条，
  // 这里再走一次是同一枚 switchSession，不是第二条落点通道）。
  if (typeof deps.switchTo === 'function') deps.switchTo(link.session)
  return concludeDeepTurn(link, read.messages, 'backend')
}

/** 那一轮在屏上的锚点：每一行都带位次，被点中的那一行另外带一枚 target 标记。 */
export function deepTurnSelector(index) {
  return `[data-turn="${Number(index)}"]`
}

/**
 * 滚动这一件事拆成可单测的纯函数：传进来的是一个「有 querySelector 的容器」，
 * node 里给它一枚假容器就能真验「找的是哪一行、滚没滚」，不必等 jsdom。
 * 找不到那一行时返回 found:false —— 面板不猜位置，也不静默滚到最新一条。
 */
export function revealDeepTurnIn(container, index) {
  const selector = deepTurnSelector(index)
  if (!container || typeof container.querySelector !== 'function') {
    return { found: false, scrolled: false, selector }
  }
  const target = container.querySelector(selector)
  if (!target) return { found: false, scrolled: false, selector }
  const top = Math.max(0, (Number(target.offsetTop) || 0) - 12)
  if (typeof container.scrollTo === 'function') container.scrollTo({ top, behavior: 'smooth' })
  else container.scrollTop = top
  return { found: true, scrolled: true, selector, top }
}

/**
 * 面板用到的那张接线表（本地正文 / 向后端取正文 / 交回 store / 切会话）。
 * 它单独成为一枚函数只为了一件事：用例吃的必须就是面板自己用的这一份，而不是照着抄的副本 ——
 * 否则「把向后端取正文那一腿摘掉」只会红在源码钉上，红不到跨机器回看那条行为。
 * 面板这一侧只是换个人来填同一张表，落点路径一字未改。
 */
function awaitsAnswer(list) {
  const last = list?.at(-1)
  return last?.role === 'user' || (last?.role === 'assistant' && !last.terminalState && !last.queue
    && (last.waitingForAnswer || !last.content))
}

export function buildDeepDeps(query) {
  return {
    query,
    localMessages: id => {
      const rows = localMessagesOf(id)
      return hasCachedDocumentEvidence(id) || awaitsAnswer(rows) ? null : rows
    },
    readSession: readBackendSession,
    adopt: adoptBackendSession,
    switchTo: switchSession,
  }
}
// R458 · 判据①：这一枚必须住在模块顶层的 <script> 里，而不是 <script setup> —— 后者每挂一枚面板
// 实例就重开一份私货。它记的是「全站这一发还在路上」，与是哪一枚面板在问无关（lib/health.js 那份
// 60 秒缓存同样是模块级单例，同一个道理）。
let panelRuntimeRead = null

</script>

<script setup>
import AssistantActions from './AssistantActions.vue'
import { inject } from 'vue'
import ProjectProgress from './ProjectProgress.vue'
import WorkspaceSearch from './WorkspaceSearch.vue'
import UiSearchSuggestions from './ui/UiSearchSuggestions.vue'
import { projectIn, readCatalog } from '../lib/workspaceSearch'
import { usePageReturn } from '../composables/usePageReturn'
import { announceApprovalUpdate, useApprovalUpdates } from '../composables/useApprovalUpdates'
import { useVisibleAccessReview } from '../composables/useVisibleAccessReview'
import { metricWording } from '../lib/metricWording'
import BrandMark from './BrandMark.vue'
import AnalysisSourcePicker from './AnalysisSourcePicker.vue'
import NumberSource from './NumberSource.vue'
import { vNumberLinks } from '../lib/number-sources'
import { CircleCheck, CircleX, Download, MessageSquareMore, Search, Sparkle, UserRound, ArrowLeft, ChevronRight, FileSpreadsheet, Info, Paperclip, RefreshCw, Send, X, ArrowUp, ChartNoAxesColumnIncreasing, Coins, FileText, History, Layers, Plus, ShieldAlert, SlidersHorizontal, Table2, TrendingUp, Users } from 'lucide-vue-next'
import { useWorkspaceAccess } from '../composables/useWorkspaceAccess'
const access = useWorkspaceAccess()
const settingsOpen = ref(false)
const templateIcons = {
  report: FileText, overview: ChartNoAxesColumnIncreasing, breakdown: Users, trend: TrendingUp,
  budget: Coins, anomaly: ShieldAlert, quality: Layers,
}
import AnalysisContext from './AnalysisContext.vue'
import { computed, nextTick, onActivated, onDeactivated, onMounted, onUnmounted, reactive, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useChatArtifactDownload } from '../composables/useChatArtifactDownload'
import { useCalculationContext } from '../composables/useCalculationContext'
import { analysisReuseDraft, datasetVersionLabel, isWeeklyPresentationEdit, nextWeekPeriod, questionWeekRange, weeklyQuestion } from '../lib/analysis-reuse'
import { reportDownloadIds } from '../lib/artifacts'
import { beginReportApproval, dismissReportActivity, reportActivity, reportApprovalInProgress } from '../lib/reportActivity'
import AnswerHeadlineCard from './AnswerHeadlineCard.vue'
import CacheFace from './CacheFace.vue'
import ChartViewer from './ChartViewer.vue'
import DocumentPreviewModal from './DocumentPreviewModal.vue'
import QueueFace from './QueueFace.vue'
import ReportPreviewDialog from './ReportPreviewDialog.vue'
import ReportTemplates from './ReportTemplates.vue'
import SourceCard from './SourceCard.vue'
import AnswerFeedback from './AnswerFeedback.vue'
import { feedbackTurnKey } from '../lib/feedback.js'
import { fetchRuntimeHealth, healthForRole, modelState, modelStatusText, runtimeFaces } from '../lib/health.js'
// R268 · G15：删会话那一步不再问浏览器。状态机不新建第三套 —— 取的是产物列表里那份既有实现
// （advanceDelete：第一次点击只把按钮改成确认文案，同一目标第二次点击才真的 execute），
// 与告警规则删除同一条行为口径：一次错位的点击删不掉没点过的那一行。
import ModelPicker from './ModelPicker.vue'
import { advanceDelete, deleteButtonLabel, isPendingDelete } from './ArtifactList.vue'
import {
  abortStream,
  modelChoice,
  activeDataFilename,
  referenceDocuments,
  activeId,
  beginStream,
  consumeSseStream,
  endStream,
  getStreamSignal,
  ensureSession,
  flush,
  friendlyErrorText,
  genId,
  hitl,
  loadSessions,
  loading,
  messages,
  newSession,
  persist,
  rememberSessionDraft,
  rememberScroll,
  mergeServerSessions,
  pullBackendMessages,
  readBackendSessionList,
  reconcileAuthoritativeBody,
  isLocalDraft,
  removeSession,
  restoreActive,
  sessionBodyMissing,
  scrollOffset,
  scrollTo,
  stepOutcomeFace,
  settleReportStepFromContent,
  sessions,
  switchSession,
  syncActive,
} from '../lib/sessions'
import { authedFetch, errorDetail, http } from '../lib/http'
import { ERROR_CODES, errorCodeLabel, errorCodeOf, normalizeError } from '../lib/errcodes'
import {
  cacheFace,
  queueFace,
  queuePollFailedFace,
  queueRejectedFace,
  queueStatsFace,
  revisionsAfter,
  sourcesFace,
} from '../lib/provenance'
// R268 · G20：这一屏的按钮一律接自研原语，不再手写裸 button（原语早就在树里，缺的是接线）。
import { UiButton, UiEmptyState, UiErrorState, UiSelect } from './ui'
import { LANE_CHOICES, LANE_UNDECLARED, laneFromQuery, queryWithLane } from '../router/lane-choice.js'
import { ANALYSIS_TEMPLATES } from '../lib/analysis-templates'
import { documentNamesFromQuestion, documentQuestion, normalizeDocumentNames } from '../lib/document-selection'

const input = ref('')
const reportPreviewId = shallowRef('')
const approvalCard = shallowRef(null)
onDeactivated(() => {
  reportPreviewId.value = ''
  sessionNavigation += 1
  openingSession.value = ''
})
const analysisDraftOpen = ref(false)
const analysisTemplateHeading = ref(null)
const templatePickerOpen = ref(false)
const analysisTemplate = shallowRef(null)
const sourcePicker = ref('')
onDeactivated(() => { sourcePicker.value = '' })
function setTemplateDocuments(names) {
  referenceDocuments.value = normalizeDocumentNames(names)
  syncActive()
}
const templateDrafts = new Map()
const questionDrafts = reactive(new Map())
const preparedReturn = shallowRef(null)
const openingSession = shallowRef('')
let sessionNavigation = 0
let openingHistoryId = ''
let questionBeforeTemplate = null
const showTemplateWelcome = computed(() => !messages.value.length && !analysisTemplate.value && !activeWeeklyDraft.value)
import { fromCalculation } from '../lib/inspectionDraft'
const inspectionDraft = inject('inspectionDraft', null)
const assistantExpense = inject('assistantExpense', null)
const assistantActions = ref(null)
function beginReport() {
  prepareAnalysisTemplate({ id: 'report', label: '生成报告', description: '选好要分析的数据，核对要求后发送。导出前需要你确认。',
    query: '请汇总关键数据，说明变化和需要进一步核对的地方，并导出 PDF 报告。' })
}
const { busy: reportDownloading, error: reportDownloadError, onClick: downloadReport } = useChatArtifactDownload()
const chatEl = ref(null)
const numberSource = shallowRef(null)
const numberSpecs = shallowRef(new Map())
const numbersActive = ref(true)
let numberTrigger
function openNumber(target, trigger) {
  numberTrigger = trigger
  numberSource.value = { ...target, session: activeId.value }
}
function closeNumber() {
  const trigger = numberTrigger
  numberSource.value = null
  numberTrigger = null
  nextTick(() => trigger?.isConnected && trigger.focus({ preventScroll: true }))
}
function numberLinks(message) {
  return { spec: !message.answer_withheld && numberSpecs.value.get(turnIdOf(message)), open: openNumber }
}
onDeactivated(() => { numbersActive.value = false })
onActivated(() => { numbersActive.value = true })
const numberedTurns = computed(() => {
  if (!numbersActive.value || !access.value.canAnalyze || !activeId.value) return ''
  return messages.value.filter((m, i) => m.role === 'assistant' && !m.answer_withheld
    && !(loading.value && i === messages.value.length - 1) && turnIdOf(m)
    && /来源：.+；工作表：.+；第 \d+ 版。/.test(m.content)
    && /当前授权范围内纳入|，币种：/.test(m.content)).map(turnIdOf).join('\n')
})
watch([activeId, numberedTurns], async ([session, ids], [previous], cleanup) => {
  if (session !== previous || !ids || (numberSource.value && !ids.split('\n').includes(numberSource.value.turn))) {
    numberSource.value = null
    numberTrigger = null
    numberSpecs.value = new Map()
  }
  if (!ids) return
  const controller = new AbortController()
  cleanup(() => controller.abort())
  const turns = ids.split('\n').reverse()
  const available = new Map()
  for (let i = 0; i < turns.length; i += 50) {
    const params = new URLSearchParams({ session })
    turns.slice(i, i + 50).forEach(id => params.append('turns', id))
    try {
      const { data } = await http.get('/calculations/numbers/available', { params, signal: controller.signal })
      if (controller.signal.aborted) return
      for (const item of data.items) available.set(item.request, item)
    } catch {
      if (controller.signal.aborted) return
    }
    numberSpecs.value = new Map(available)
  }
}, { immediate: true })
const desktopChat = globalThis.window?.matchMedia?.('(min-width: 1060px)')
const sidebarOpen = ref(Boolean(desktopChat?.matches))
const evidenceOpen = ref(false)
const historyQuery = ref('')
const historySuggesting = ref(false)
function historyDate(session) {
  const date = new Date(session.updatedAt)
  if (Number.isNaN(date.getTime())) return ''
  return date.toLocaleDateString('sv-SE')
}
function historyDraft(row) {
  const value = row.id === activeId.value
    ? (analysisTemplate.value ? questionBeforeTemplate?.input : input.value)
    : questionDrafts.get(row.id)?.input
  return value?.trim()
}
const visibleSessions = computed(() => sessions.value.filter(row => !isLocalDraft(row) || historyDraft(row)))
function historyTitle(row) {
  if (row.title) return row.title
  if (!isLocalDraft(row)) return '新对话'
  const text = historyDraft(row)
  return text ? '草稿 · ' + text.slice(0, 40) : '新对话'
}
function historyStamp(row) {
  const day = historyDate(row)
  if (!day) return ''
  const time = new Date(row.updatedAt).toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
  return day + ' ' + time
}
const historyChoices = computed(() => historyRows.value.flatMap(([group, rows]) =>
  rows.map(row => ({ id: row.id, label: historyTitle(row), detail: group + ' · ' + historyStamp(row) }))))
const repeatedTitles = computed(() => {
  const seen = new Set(), repeated = new Set()
  for (const row of visibleSessions.value) {
    const title = historyTitle(row)
    if (seen.has(title)) repeated.add(title)
    seen.add(title)
  }
  return repeated
})
const toolsOpen = ref(false)
const historyRows = computed(() => {
  const needle = historyQuery.value.trim().toLowerCase()
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  const monday = new Date(today)
  monday.setDate(today.getDate() - (today.getDay() + 6) % 7)
  const groups = new Map()
  for (const session of visibleSessions.value) {
    const date = new Date(session.updatedAt)
    const group = date >= today ? '今天' : date >= monday ? '本周' : '更早'
    if (needle) {
      const title = historyTitle(session).toLowerCase()
      const terms = needle.split(/\s+/)
      const stamp = historyStamp(session)
      if (!terms.every(term => title.includes(term) || group.includes(term) || stamp.includes(term))) continue
    }
    if (!groups.has(group)) groups.set(group, [])
    groups.get(group).push(session)
  }
  return [...groups.entries()]
})
function updateChatWidth(event) {
  sidebarOpen.value = event.matches
  toolsOpen.value = false
}
onMounted(() => desktopChat?.addEventListener?.('change', updateChatWidth))
onUnmounted(() => desktopChat?.removeEventListener?.('change', updateChatWidth))
function closeChatTools() {
  toolsOpen.value = false
  evidenceOpen.value = false
  if (!desktopChat?.matches) sidebarOpen.value = false
}
function turnTime(msg) {
  const time = new Date(msg.sentAt || msg.created_at)
  return Number.isNaN(time.getTime()) ? '' : time.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
}
function exportReceipt(msg) {
  if (msg.role !== 'assistant' || msg.answer_withheld || msg.terminalState === 'failed') return null
  const ids = reportDownloadIds(msg.content)
  if (ids.length === 1) return { id: ids[0], title: '导出完成' }
  if (!ids.length && msg.steps?.some(step => ['export', 'export_report'].includes(step.tool)
    && ['rejected', 'refused'].includes(step.status))) return { title: '已拒绝，本次未导出' }
  return null
}
function receiptSource(msg, index) {
  const selected = msg.taskSelection?.dataFilename || msg.dataFilename
  const actual = contextTurn.value?.index === index ? contextUsedData.value : ''
  const file = msg.serverDataFilename || selected || actual
  const version = file && file === selected && datasetVersionLabel(msg.taskSelection?.dataVersionId || msg.dataVersionId)
  return version ? file + ' · ' + version : file
}
function reportCard(msg, index) {
  if (msg.role !== 'assistant') return false
  if (hitl.value && index === messages.value.length - 1) return reportConfirmation(hitl.value)
  return Boolean(exportReceipt(msg))
}
const activeReportCard = computed(() => {
  const index = messages.value.length - 1
  return index >= 0 && reportCard(messages.value[index], index)
})
watch(activeDataFilename, value => {
  if (!analysisTemplate.value) settingsOpen.value = Boolean(value) && !messages.value.length
}, { immediate: true, flush: 'sync' })
const taskOrigin = ref(null)
const effectiveOrigin = computed(() => taskOrigin.value
  || messages.value.findLast(message => message.taskSelection?.origin)?.taskSelection.origin
  || messages.value.findLast(message => message.taskOrigin)?.taskOrigin || null)
const metricBinding = shallowRef(null)
const metricConflict = shallowRef(null)
const choicePanel = ref(null)
const finder = ref(null)
const progressCode = ref('')
onDeactivated(() => { progressCode.value = '' })
watch(activeId, () => { progressCode.value = '' })
function askAboutProject() {
  const code = progressCode.value
  progressCode.value = ''
  nextTick(() => {
    const field = document.querySelector('[data-testid="chat-input"]')
    field?.focus()
    const start = input.value.toUpperCase().indexOf(code) + code.length
    field?.setSelectionRange(start, input.value.length)
  })
}
const projectCode = computed(() => input.value.match(/《([^》]+\.(?:csv|xlsx?))》/i)?.[1] || projectIn(input.value))
const searchSelection = shallowRef(null)
const pickedDocs = new Map()
let checkSelected
const checkingSelection = ref(false)
function cancelSelectionCheck() {
  checkSelected?.abort()
  checkingSelection.value = false
}
onDeactivated(cancelSelectionCheck)
onUnmounted(cancelSelectionCheck)
watch(activeId, () => {
  cancelSelectionCheck()
  pickedDocs.clear()
})
watch(referenceDocuments, names => {
  for (const name of pickedDocs.keys()) if (!names.includes(name)) pickedDocs.delete(name)
}, { flush: 'sync' })
async function reconcilePicks() {
  const citations = visibleCitations.value
  const opened = preview.open ? preview.filename : ''
  const request = sourcePreviewRequest
  if (!searchSelection.value && !pickedDocs.size && !citations.length && !opened) return
  cancelSelectionCheck()
  checkSelected = new AbortController()
  const { signal } = checkSelected
  const current = searchSelection.value
  const docs = Array.from(pickedDocs)
  checkingSelection.value = true
  try {
    const [files, documents] = await Promise.all([
      current ? readCatalog('数据表', signal) : null,
      (docs.length || citations.length || opened) ? readCatalog('文档', signal) : null,
    ])
    if (signal.aborted) return
    const allowed = new Set(documents?.rows.map(r => r.filename))
    if (opened && request === sourcePreviewRequest && !allowed.has(opened)) {
      revokeSourcePreview()
      note('这份资料已无法查看，请核对当前权限。', 'warn')
    }
    if (!loading.value && citations.some(name => !allowed.has(name))) {
      await reconcileAuthoritativeBody()
      if (signal.aborted) return
    }
    let changed = false
    if (current && searchSelection.value === current) {
      dataFiles.value = files.rows
      if (!files.rows.some(r => r.filename === current.title && r.version_id === current.version)) {
        chooseDataTable('')
        changed = true
      }
    }
    for (const [name, version] of docs) {
      if (pickedDocs.get(name) === version && !documents.rows.some(r => r.filename === name && r.version === version && r.index_status === 'indexed')) {
        removeReferenceDocument(name)
        changed = true
      }
    }
    if (changed) note('部分资料已更新或不再可见，已取消选用。请核对后再发送。', 'warn')
  } catch {
    if (signal.aborted) return
    if (opened && request === sourcePreviewRequest) revokeSourcePreview()
    if (!current && !docs.length) return
    if (current && searchSelection.value === current) {
      dataFiles.value = []
      dataFilesState.value = 'idle'
      chooseDataTable('')
    }
    for (const [name] of docs) if (pickedDocs.has(name)) removeReferenceDocument(name)
    note('暂时无法核对所选资料，已保留问题。请重新选择资料。', 'warn')
  } finally {
    if (!signal.aborted) checkingSelection.value = false
  }
}
usePageReturn(reconcilePicks)
useVisibleAccessReview(() => !checkingSelection.value && !loading.value && (searchSelection.value || pickedDocs.size || preview.open || visibleCitations.value.length), reconcilePicks)
onActivated(reconcilePicks)
watch(activeId, () => { searchSelection.value = null })
function clearSourceNotice() {
  if (/^(?:部分资料已更新或不再可见|暂时无法核对所选资料|还没有选定原表|已带入原表、版本|已选用这次分析的表|问题里有新的范围|这次分析的筛选范围)/.test(streamNote.value)) note('')
}
function removePriorScope() {
  searchSelection.value = { ...searchSelection.value, scope: '' }
  clearSourceNotice()
}
function useSearchItem(row) {
  if (loading.value || hitl.value || activeWeeklyDraft.value) return
  if (row.kind === '数据表') {
    if (!access.value.canAnalyze) return
    chooseDataTable(row.title)
    loadDataFiles({ force: true })
    settingsOpen.value = false
    searchSelection.value = row
  } else {
    setTemplateDocuments([...referenceDocuments.value, row.title])
    pickedDocs.set(row.title, row.version)
  }
  clearSourceNotice()
  nextTick(() => document.getElementById('analysis-input')?.focus())
}
watch(activeDataFilename, () => { searchSelection.value = null }, { flush: 'sync' })
watch(metricConflict, value => {
  if (value) nextTick(() => choicePanel.value?.scrollIntoView({ block: 'center' }))
})
watch([activeId, activeDataFilename, input], () => { metricConflict.value = null }, { flush: 'sync' })
function chooseCalculationRule(row) {
  const conflict = metricConflict.value
  if (!conflict || conflict.session !== activeId.value || conflict.filename !== activeDataFilename.value) return
  metricBinding.value = {
    definition_id: row.definition_id, expected_sha256: row.digest, version_id: conflict.version,
    label: row.metric_name + ' · ' + row.definition_version + ' · ' + metricWording(row.formula),
    explicit: true, fromChoice: true, session_id: conflict.session, filename: conflict.filename,
  }
  metricConflict.value = null
  settingsOpen.value = true
}
watch(activeId, () => {
  note('')
  if (analysisTemplate.value) input.value = ''
  clearTemplateSelection()
  templateDrafts.clear()
  reportPreviewId.value = ''
  taskOrigin.value = null
  metricBinding.value = null
  analysisDraftOpen.value = false
}, { flush: 'sync' })
watch([activeId, () => messages.value.findLast(message => message.taskSelection)?.taskSelection],
  ([sessionId, selection]) => {
    if (!selection || metricBinding.value?.explicit
        || !Object.prototype.hasOwnProperty.call(selection, 'metricBinding')) return
    const binding = selection.metricBinding
    metricBinding.value = binding ? {
      session_id: sessionId, filename: selection.dataFilename || '', version_id: selection.dataVersionId || '',
      definition_id: binding.definition_id,
      label: `${binding.metric_name} · ${binding.formula} · 版本 ${binding.definition_version}`,
      explicit: false, cancelled: false,
    } : null
  }, { immediate: true, flush: 'post' })
const cancelPhase = ref('idle')
watch(loading, active => { if (!active) cancelPhase.value = 'idle' }, { flush: 'sync' })
const deciding = ref(false)
const streamNote = ref('')
const noteTone = ref('info')

// ==================== R141 · 档位选择器（选了必须真的改行为） ====================
//
// 这枚控件今天才准上屏：R32 那次拒交的原话是「要让标签真改变行为须动 nodes.py 与
// orchestrator.py，两者皆在写域外」。R141 把那一格补齐了（天花板/地板/读数三件事都在
// tests/test_r141_lane_behavior.py 里成了行为用例），所以下面这根控件有权存在。
//
// 三件事缺一条就是假控件：① 发出去真的带这一格（send 的 body）；② 选中项写进地址，
// 刷新与转发都留得住；③ 每一轮画回**生效读数**——读不到就不画，绝不用选择框代替证据。
//
// 值那张表在 ../router/lane-choice.js（含「为什么不发明第四种拼写」的理由），本面板不抄第二份；
// 空串＝不声明，服务端按 R42 判别器以题面自选，那一格在读数里叫「系统判的」。
// 响应头是这一腿唯一的读数来源：SSE 帧的解析住在 lib/sessions.js（本单写域之外），
// 而 request.started 的 data 今天到不了这里。头名逐字对齐 app/api/v1/chat.py 的三枚常量。
const LANE_HEADER_EFFECTIVE = 'x-effective-lane'
const LANE_HEADER_SOURCE = 'x-lane-source'
const LANE_HEADER_DECLARED = 'x-declared-lane'
const LANE_NAMES = { qa: '知识问答', analysis: '数据分析', report: '生成报告' }
// 档位在界面上的承诺，与 nodes.LANE_WORKERS 那张表同一方向（只写人话，不写腿名清单）：
// 读的是「选了会怎样」，不替后端宣布它跑了哪条腿，也不拿屏上不存在的「知识库」当对象名（R423）。
const LANE_PROMISES = {
  '': '按问题内容选择合适的处理方式',
  qa: '根据资料回答，不生成图表或报告',
  analysis: '可分析数据、生成图表，不导出报告',
  report: '生成报告，导出前需要你确认',
}

// 路由在这里是**可选**的：组件被单测裸渲染（renderToString，无 router 上下文）时
// useRoute()/useRouter() 返回 undefined，全部访问点都走可选链，读不到就当地址没写。
const route = useRoute()
const router = useRouter()

const laneFromAddress = () => access.value.canAnalyze ? laneFromQuery(route?.query) : 'qa'
const selectedLane = ref(laneFromAddress())
function asksForPdf(question) {
  const text = String(question || '').replace(/\s+/g, '')
  if (/(?:不用|不必|不要|无需|不需要|不想|暂不|不|别)(?:再|直接|帮我)?(?:生成|制作|导出|提供|转成|输出|下载)?(?:一份)?PDF/i.test(text)) return false
  return /(?:导出|生成|制作|转成|输出|另存为|保存为|给我)[^，。！？；]{0,20}PDF(?!文件中|中|里面|里的)|PDF(?:格式)?(?:报告|报表)?(?:导出|输出)/i.test(text)
    && !/(?:怎么|如何|是否|能否|能不能|为什么|支持).{0,12}(?:导出|生成|制作|输出)/.test(text)
}
const pdfLaneMismatch = computed(() => access.value.canAnalyze && !loading.value && !hitl.value
  && ['qa', 'analysis'].includes(selectedLane.value) && asksForPdf(input.value))
function selectReportLane() {
  chooseLane('report')
  nextTick(focusQuestion)
}
// 地址是真相：从别的屏带 ?lane= 跳进来、或后退回这一屏时，选择框跟着地址走。
watch(() => route?.query?.lane, () => {
  if (route?.name === 'chat') selectedLane.value = laneFromAddress()
})

function chooseLane(value) {
  selectedLane.value = queryWithLane({}, value).lane ?? LANE_UNDECLARED
  router?.replace({ query: queryWithLane(route?.query, selectedLane.value) })
}

/**
 * 本轮档位读数（响应头那三枚）。没有读数就整条不画——留白不等于「系统判断」，
 * 更不等于后端没实现：它可能只是被网关吃掉了头，那种情况下界面不许编一句。
 *
 * 与出处/缓存/排队那三张脸同一形状：bag 里那份管重渲染，消息对象上那份管随会话
 * 落盘与刷新复原（档位住在地址里，读数住在这一轮的答案上，两件事各自留痕）。
 */
const laneReads = ref({})

function readLaneHeaders(turn, msg, response) {
  const header = (name) => (
    typeof response?.headers?.get === 'function' ? response.headers.get(name) || '' : ''
  )
  const read = {
    lane: header(LANE_HEADER_EFFECTIVE),
    source: header(LANE_HEADER_SOURCE),
    declared: header(LANE_HEADER_DECLARED),
    observed: true,
  }
  laneReads.value = storeBag(laneReads, turn, read)
  if (msg) msg.lane = read
  return read
}

// 会话与消息存在模块级 store 里：面板卸载或切走再回来都不会丢，生成中的流也不会断。
const sessionId = activeId

// ==================== R174 · 冷启动深链落到那一轮 ====================
//
const deepDeps = {
  ...buildDeepDeps(route?.query),
  switchTo: id => changeQuestionSession(id),
  adopt: (id, list) => changeQuestionSession(id, () => adoptBackendSession(id, list)),
}

/** 落点结论到手之后才谈得上滚动：nextTick 等 DOM 就位，交完活把结果原样带回去。 */
async function revealDeepTurn(result) {
  if (!result || result.state !== 'turn') return result
  await nextTick()
  revealDeepTurnIn(chatEl.value, result.turn)
  return result
}

/**
 * 不用发一个请求就能定下来的那部分，全部在这里算完（判据①第 1 件）：
 * 本机有这一条 → 直接给出结论（命中那一轮 / 这一轮不存在 / 这一份没轮号可对）；
 * 本机没有 → 只给 'reading' 那一态。'reading' 不许省：向后端问话的这段时间里，
 * 屏上既不许是空白，也不许把别人上次看的那一条当成链接的落点画出来。
 * loadSessions() 读的是盘上那份，不发请求，所以它有权在这里跑一次。
 */
function deepOpening() {
  const query = route?.query
  deepDeps.query = query
  const link = deepLinkFromQuery(query)
  if (!link) return null
  if (!sessions.value.length) loadSessions()
  const local = resolveLocalDeepLink(deepDeps)
  if (local) return local.state === 'none' ? null : local
  return { state: 'reading', face: '', session: link.session, request: link.request, turn: -1, from: 'backend' }
}

/** setup 期就把这一格算完：SSR 与客户端同一条路，冷启动第一帧就有结论。 */
const deepLink = ref(deepOpening())

/** 本地定不下来时才发那一枪；结论回来后换掉 'reading'，再滚到点中的那一行。 */
async function applyDeepLink() {
  if (route?.name && route.name !== 'chat') return
  if (openingHistoryId && route?.query?.session === openingHistoryId && !route?.query?.request
    && activeId.value === openingHistoryId) {
    deepLink.value = null
    openingHistoryId = ''
    return
  }
  const navigation = ++sessionNavigation
  openingSession.value = ''
  const isCurrent = () => navigation === sessionNavigation
  deepLink.value = deepOpening()
  const opening = deepLink.value
  const result = opening?.state === 'reading' ? await resolveDeepLinkWith({ ...deepDeps, isCurrent }) : opening
  if (!isCurrent()) return
  deepLink.value = result
  if ((result?.state === 'session' || result?.state === 'turn')
    && result.session === activeId.value && result.session === deepLinkFromQuery(route?.query)?.session) {
    restoreQueuedTurns({ refresh: true })
  }
  return revealDeepTurn(result)
}

const deepFace = computed(() => {
  const state = deepLink.value
  if (state?.face === 'sessionOnly') return null
  return state && state.face ? DEEP_LINK_FACES[state.face] || null : null
})
// 这一屏下面还画不画会话：链接还没落到可看的东西之前一律先盖住 —— 拿另一条会话补位
// 就是判据①明令不许的「静默落到最新一轮」，一片空白也不许。
const deepBlocked = computed(() => {
  const state = deepLink.value
  if (!state) return false
  if (state.state === 'reading') return true
  return state.state === 'face' && Boolean(deepFace.value && deepFace.value.blocking)
})
const deepTurn = computed(() => (deepLink.value && deepLink.value.state === 'turn' ? deepLink.value.turn : -1))
const deepBadge = computed(() => {
  const state = deepLink.value
  if (!state || state.state !== 'turn') return ''
  return state.from === 'backend'
    ? '已找到原来的问题'
    : '原问题 · 来自分享链接'
})

// 地址里那两枚参数变了就重新落一次点：站内点待办的「回到这一轮」、回退、转发都走这条路。
// 盯的是这两枚拼出来的一枚串而不是数组：换档位（?lane=）也会换掉 query 对象，
// 拿数组比就每次都判成「变了」，把同一枪对着后端重复发。
watch(() => `${route?.query?.session ?? ''}|${route?.query?.request ?? ''}`, () => { applyDeepLink() })


function note(text, tone = 'info') {
  streamNote.value = text
  noteTone.value = tone
}

// ==================== 会话管理 ====================


// ==================== R268 · G15：删会话是两步，不再问浏览器 ====================
//
// 改前这一格用浏览器原生 confirm（全站只剩两枚之一），与仓里既有的两步确认并存两套：
// 原生那一套弹在系统层、样式与语言都不受产品管，而且「点了删除→系统弹一层→点确定」读起来
// 并不比应用内那两步更重。现在走的是产物列表同一枚纯函数（advanceDelete）：
// 第一次点击只把【这一行】的按钮改成确认文案（arm），同一行第二次点击才 execute；
// 换一行点只会把待确认挪过去，一次错位的点击删不掉没点过的会话。

const pendingSessionDelete = ref('')
const deletingSessionId = ref('')
const historyNotice = ref(null)
const decisionStage = ref('')
const checkingDecision = ref(false)
// Restoring the question alone never authorizes a decision. Check the exact
// session and checkpoint before attaching controls to the last visible answer.
const restoredDecisionNotice = ref('')
const restoredApproval = computed(() => {
  const last = messages.value.at(-1)
  const question = messages.value.at(-2)
  if (last?.role !== 'assistant' || last.answer_withheld || question?.role !== 'user' || question.answer_withheld) return ''
  return question.pendingApprovalId || ''
})
watch([activeId, restoredApproval], async ([session, approval], _, onCleanup) => {
  restoredDecisionNotice.value = ''
  if (hitl.value?.restored && (hitl.value.session !== session || hitl.value.approvalId !== approval)) hitl.value = null
  if (!session || !approval || hitl.value || loading.value) return
  restoredDecisionNotice.value = '正在核对这次操作…'
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  try {
    const { data } = await http.get('/hitl/pending', {
      params: { session_id: session, approval_id: approval, limit: 1 }, signal: controller.signal,
    })
    if (controller.signal.aborted || activeId.value !== session || restoredApproval.value !== approval || hitl.value || loading.value) return
    const row = data.items?.find(r => r.session_id === session && r.approval_id === approval)
    restoredDecisionNotice.value = ''
    if (row?.status !== 'awaiting' || !row.parked_steps?.length) {
      if (row && ['refused', 'failed', 'resumed', 'abandoned'].includes(row.status)) {
        await reconcileAuthoritativeBody()
      } else if (row?.status === 'expired' || row?.status === 'stale') {
        restoredDecisionNotice.value = '这次确认已失效。如仍需要，请重新发起。'
      } else if (row?.status === 'processing') {
        restoredDecisionNotice.value = '这次操作正在处理，请稍后查看结果。'
      } else {
        restoredDecisionNotice.value = '暂时无法核对这次操作，请到待办事项查看最新状态。'
      }
      return
    }
    hitl.value = { session, restored: true, approvalId: approval, pending: row.parked_steps, labels: row.labels || [] }
    await nextTick()
    if (hitl.value?.approvalId === approval) approvalCard.value?.scrollIntoView({ block: 'center' })
  } catch {
    if (!controller.signal.aborted) restoredDecisionNotice.value = '暂时无法核对这次操作，请到待办事项查看最新状态。'
  }
}, { immediate: true })
const sessionLocked = computed(() => loading.value || deciding.value || Boolean(hitl.value && !hitl.value.restored))

function rememberPendingAction(session, answer, pending, labels, approvalId) {
  if (activeId.value !== session || messages.value.at(-1) !== answer) return
  const question = messages.value.at(-2)
  if (question?.role === 'user' && approvalId) question.pendingApprovalId = approvalId
  hitl.value = { session, pending, labels, approvalId, interrupted: false }
  syncActive()
}
let syncingDecision = false
async function syncRemoteDecision(silent = true) {
  if (syncingDecision || (silent && hitl.value?.decisionUnknown)) return
  if (route?.name !== 'chat' || !hitl.value?.approvalId || deciding.value || checkingDecision.value) return
  syncingDecision = true
  if (!silent) checkingDecision.value = true
  try {
    await refreshPendingDecision({ recoverReport: true, fromOtherTab: true, silent })
  } finally {
    syncingDecision = false
    if (!silent) checkingDecision.value = false
  }
}
useApprovalUpdates(() => syncRemoteDecision(false))
usePageReturn(syncRemoteDecision)
useVisibleAccessReview(() => Boolean(hitl.value?.approvalId), syncRemoteDecision)
async function checkDecision() {
  if (checkingDecision.value || deciding.value || !hitl.value?.decisionUnknown) return
  checkingDecision.value = true
  try {
    await refreshPendingDecision({ recoverReport: true })
  } finally {
    checkingDecision.value = false
  }
}
const decisionTitle = computed(() => {
  const card = hitl.value
  if (!card) return ''
  if (!card.approvalId) return '确认已失效'
  if (decisionStage.value) return decisionStage.value
  if (checkingDecision.value) return '正在核对操作结果'
  if (card.decisionUnknown) return card.checkStatus === 'processing' ? '正在处理' : '需要核对操作结果'
  if (reportApprovalInProgress(activeId.value)) return '正在导出报告'
  if (card.interrupted) return '已中断，仍待操作确认'
  return reportConfirmation(card) ? '确认导出报告' : chartOnlyNotice.value ? '确认生成图表' : '请确认操作'
})
const approvalSource = computed(() => {
  const msg = messages.value.at(-1)
  return msg?.dataFilename || msg?.taskSelection?.dataFilename || ''
})
const submittedScope = ref(null)
const approvalScope = computed(() => {
  const snapshot = submittedScope.value
  if (snapshot && snapshot.session === activeId.value && snapshot.id === hitl.value?.approvalId) return snapshot.scope
  const rows = contextCalculations.value
  if (!rows.length || rows.some(row => row.status !== 'completed'
    || row.parameters?.filename !== approvalSource.value
    || row.request_id !== turnIdOf(contextAnalysisTurn.value?.msg))) return null
  const version = rows[0].dataset_version_id
  if (!version || rows.some(row => row.dataset_version_id !== version)) return null
  const sentVersion = messages.value.at(-1)?.dataVersionId
  if (sentVersion && version !== sentVersion) return null
  const period = rows[0].result?.analysis_scope?.period
  const samePeriod = period && rows.every(row => row.result?.analysis_scope?.period === period)
  return { version, period: samePeriod ? period : '' }
})
const approvalVersion = computed(() => {
  const message = messages.value.at(-1)
  return datasetVersionLabel(approvalScope.value?.version || message?.dataVersionId || message?.taskSelection?.dataVersionId)
})
const approvalQuestion = computed(() => {
  const question = messages.value.findLast(row => row.role === 'user')?.content || ''
  if (!question.startsWith('请将以下已完成的分析原文排版导出')) return question
  return question.match(/\n分析问题：([\s\S]*?)\n\n(?:实际使用的数据文件|数据文件)：/)?.[1] || '导出上一轮分析'
})
const chartOnlyNotice = computed(() => {
  const steps = hitl.value?.pending
  const chart = Array.isArray(steps) ? steps.includes('chart') : steps?.action === 'generate_chart'
  return chart && !reportConfirmation(hitl.value) && asksForPdf(approvalQuestion.value)
})
const approvalBusy = computed(() => deciding.value || reportApprovalInProgress(activeId.value))
const parkedText = /^本轮在「.+」前等待你确认，确认后才会执行，目前尚未产出回答内容。$/
function approvalBody(msg, index) {
  if ((hitl.value || restoredDecisionNotice.value) && index === messages.value.length - 1 && parkedText.test(msg.content)) return ''
  return msg.content
}
function cancelSessionDelete() {
  pendingSessionDelete.value = ''
}
watch([sidebarOpen, activeId, historyQuery], cancelSessionDelete, { flush: 'sync' })
onDeactivated(cancelSessionDelete)
let historyRead = 0
onUnmounted(() => { historyRead += 1 })

async function deleteSession(id) {
  const target = String(id ?? '')
  const entry = sessions.value.find(s => s.id === target)
  const current = target === activeId.value
  if (!entry || deletingSessionId.value || (current && (loading.value || hitl.value))) return
  historyNotice.value = null
  const step = advanceDelete(pendingSessionDelete.value, target)
  if (step !== 'execute') {
    pendingSessionDelete.value = target
    return
  }
  pendingSessionDelete.value = ''
  deletingSessionId.value = target
  const title = historyTitle(entry)
  const draftOnly = isLocalDraft(entry)
  historyRead += 1
  serverPull.value = { phase: 'idle' }
  if (sessionBodyFault.value?.id === target) sessionBodyFault.value = null
  if (current || openingSession.value === target) {
    sessionNavigation += 1
    openingSession.value = ''
  }
  questionDrafts.delete(target)
  if (preparedReturn.value?.sessionId === target) preparedReturn.value = null
  try {
    const deletion = removeSession(target)
    if (current) {
      input.value = ''
      preparedReturn.value = null
      reuseDraft.value = null
      reuseStatus.value = ''
      settingsOpen.value = false
      searchSelection.value = null
      showEarlierTurns.value = false
      deepLink.value = null
      selectedLane.value = LANE_UNDECLARED
      router?.replace({ name: 'chat', query: {} })
    }
    await deletion
    historyNotice.value = draftOnly ? { title: '', text: '草稿已清空。' } : { title, text: '已删除。' }
  } catch (err) {
    const status = err.response?.status ?? err.status
    historyNotice.value = {
      title, error: status !== 404,
      text: status === 404 ? '找不到这条对话，已从本机列表移除。'
        : '已从本机移除，暂时无法确认是否已彻底删除。' + normalizeError(err).message,
    }
  } finally {
    deletingSessionId.value = ''
  }
}

/** 这一行删除按钮此刻的三个名字：常态（一个叉）/ 待确认（问一句）/ 正在删。取自既有那枚函数。 */
function sessionDeleteLabel(id) {
  return deleteButtonLabel({
    // 🔴 这里传的是【值】不是 ref：ArtifactList 那一处在模板里调，模板代理会把 ref 自动解包，
    //    而本函数住在 script 里，不解包就会永远比不中（第一次点击后按钮不改口 = 假的两步确认）。
    pending: isPendingDelete(pendingSessionDelete.value, String(id ?? '')),
    busy: deletingSessionId.value === String(id ?? '') && deletingSessionId.value !== '',
    label: '✕',
  })
}

// ==================== R268 · G04：会话名单从服务器取回来 ====================
//
// 后端 GET /sessions 早就把 title / updated_at / msg_count 吐全了，前端一行都不读那份名单，
// 于是换一台浏览器或被登出一次，问过的话就「不见了」。这里补的是读取方：并集合并（本机有
// 正文的那条永远保留本机那份），而且挂载期一枚请求都不发（r260 己1 钉着），只在员工伸手
// 那一刻发一次。「名单读到了但是空的」与「这一次没读到」是两句话，各自一张脸。

const serverPull = ref({ phase: 'idle', outcome: '', summary: null, error: null })
const sessionBodyFault = ref(null)

/**
 * 向服务端要一份东西没要到时的那几张脸：名单与正文共用同一份分类
 * （lib/sessions.js 的 SESSION_READ 那几格，判定只在那一处），换的只是主语。
 * 🔴 落不到分四格各说一句，一格都不许并：unreachable 说的是「界面不知道」，
 * notFound / notYours 说的是后端给了确定回答，badBody 说的是接口换了形状。
 * 归属那一句走 normalizeError 那一份字典，面板不另立第二套话。
 */
function outcomeFace(subject, outcome) {
  const reason = {
    [SESSION_READ.notYours]: '当前账号没有查看权限，请切换账号或联系管理员。',
    [SESSION_READ.notFound]: '未找到这条记录，请核对后再试。',
    [SESSION_READ.unreachable]: '暂时无法连接，请稍后重试。',
    [SESSION_READ.badBody]: '收到的内容不完整，请联系管理员。',
  }[outcome] || '暂时无法读取，请稍后重试。'
  const title = subject === '历史对话列表' ? '没能找回对话。' : subject + '加载失败。'
  return { tone: 'warn', text: title + reason }
}

function serverPullFace(state) {
  if (!state || state.phase === 'idle') return null
  if (state.phase === 'sending') return { tone: 'info', text: '正在查找以前的对话…' }
  if (state.phase === 'failed') return outcomeFace('历史对话列表', state.outcome)
  const summary = state.summary || { serverRows: 0, added: 0, total: 0 }
  if (!summary.serverRows) {
    return { tone: 'info', text: '这个账号还没有保存过对话。' }
  }
  return {
    tone: 'info',
    text: summary.added
      ? `找回了 ${summary.added} 条对话。` + (historyQuery.value.trim() ? '清空搜索可以查看全部。' : '点击标题就能查看。')
      : historyQuery.value.trim() ? '没有更多对话了。清空搜索可以查看全部。' : '所有对话都在列表里了。',
  }
}

async function pullServerSessions() {
  if (deletingSessionId.value || serverPull.value.phase === 'sending') return
  const readId = ++historyRead
  historyNotice.value = null
  cancelSessionDelete()
  serverPull.value = { phase: 'sending', outcome: '', summary: null, error: null }
  const read = await readBackendSessionList()
  if (readId !== historyRead) return
  if (read.outcome !== SESSION_READ.found) {
    serverPull.value = { phase: 'failed', outcome: read.outcome, summary: null, error: read.error || null }
    return
  }
  const summary = mergeServerSessions(read.rows)
  sessionBodyFault.value = null
  serverPull.value = { phase: 'done', outcome: SESSION_READ.found, summary, error: null }
}

/**
 * 点开左侧某一条：本机有正文就直接切；那一条是刚从名单并进来的（正文还欠着），先替它把正文
 * 取回来再切。取不到就【不切】——切过去是一条空会话，那等于界面自己宣布「这条没内容」，
 * 而后端明明有。落哪一格就说哪一格的话（与上面那份分类同一出口）。
 */
async function openSession(id) {
  cancelSessionDelete()
  const navigation = ++sessionNavigation
  const isCurrent = () => navigation === sessionNavigation
  sessionBodyFault.value = null
  openingSession.value = ''
  if (sessionLocked.value && id !== activeId.value) {
    historyNotice.value = { title: '当前对话', text: hitl.value
      ? '还有待确认的操作，请先处理。' : '正在生成回答，结束后可以切换。' }
    return
  }
  if (sessionBodyMissing(id) || hasCachedDocumentEvidence(id) || awaitsAnswer(localMessagesOf(id))) {
    openingSession.value = String(id)
    const read = await pullBackendMessages(id, isCurrent)
    if (!isCurrent()) return
    openingSession.value = ''
    if (sessionLocked.value && id !== activeId.value) return
    if (read.outcome !== SESSION_READ.found) {
      sessionBodyFault.value = { id: String(id ?? ''), ...outcomeFace('这条会话的正文', read.outcome, read.error) }
      return
    }
    sessionBodyFault.value = null
  }
  openingSession.value = ''
  closeChatTools()
  changeQuestionSession(id)
  deepLink.value = null
  const entry = sessions.value.find(row => row.id === id)
  // 本页草稿在服务器上没有地址。刷新时不要对一个未发送过的编号请求正文。
  const next = entry && isLocalDraft(entry) ? {} : { session: id }
  if (selectedLane.value) next.lane = selectedLane.value
  if (route?.query?.session !== next.session || route?.query?.request || route?.query?.lane !== next.lane) {
    openingHistoryId = id
    try {
      await router?.push({ name: 'chat', query: next })
      await nextTick()
    } finally {
      if (openingHistoryId === id) openingHistoryId = ''
    }
  }
  if (activeId.value === id) {
    restoreQueuedTurns({ refresh: true })
    await restoreScroll()
  }
}

// ==================== R268 · G03：这一轮用的哪张表，看得见也能就地改 ====================
//
// 改前的样子：这一屏只有 activeDataFilename 那枚 store 值在动（别的屏派发过来的问题时顺手改它），
// 模板里一个字都不显示 —— 员工看到的数与页面上选的表对不上时无从纠正。现在这一格有三件事：
// ① 选择框上屏，看得见「下一轮将把哪张表发出去」；② 就地可改，改的就是下一轮真正发出去的那一份
// （send 的默认参数读的就是它）；③ 每一轮回答下面画回【那一轮发出去时带的表】。
// 🔴 措辞的边界（R415 改口）：这一屏现在有两句，各说各的事，一句都不替另一句背书。
// 「本轮发问带的表」＝界面发出去的那一份（发依据）；「这一轮算数用的表」＝服务端在【终态帧】里
// 报回来的那一份（读数，三态见下面 serverDataOf）。两件事在调用方没点名、或一轮算了多张时不同。
// 🔴 服务端那一半的出处是 app/api/v1/chat.py::terminal_data_filename（R414 已并树；三态语义：
// 正好一枚交文件名，零枚与多枚都交空串）。线上到屏上那一截由 R424 接上，R512（并树 `131df9b`）之后解码处两枚：
// `lib/sessions.js` 里 createStreamReducer——canonical＝`request.completed` 分支（:481）、legacy＝`done` 分支（:575，非空才抄、先到者胜）。前者除 awaiting_hitl／
// awaiting_steps 之外把 data_filename 抄成 state.terminalDataFilename，且只在【亲眼读到字符串】
// 时才写这一枚键（读不到就整格缺席，与下面 serverDataOf 的「不画」同一态）；面板再走
// adoptServerDataRead 抄进这一轮；排队那一轮另有一条腿（R519 的 adoptQueueDataRead 读 /queue/status 的终态读数，同一格、同一落点）。三态与「不许拿发依据填」的钉：r415 与 r424 两件用例，队列道那一支在 r519。
// 清单是 lazy 读的：挂载期一枚请求都不发（r260 己1 钉着），伸手才读。

const dataFiles = ref([])
const dataFilesState = ref('idle')  // idle 还没读 / loading 在读 / ready 读到 / failed 没读到
const dataFilesError = ref(null)

/** 选择框里的候选：清单里那些 + 当前选中的那一枚（清单没读回来时也不许把已选的说成不存在）。 */
function dataTableChoices(includeCurrent = true) {
  const names = dataFiles.value
    .map((row) => (typeof row?.filename === 'string' ? row.filename.trim() : ''))
    .filter(Boolean)
  const chosen = String(activeDataFilename.value || '')
  if (includeCurrent && chosen && !names.includes(chosen)) names.unshift(chosen)
  return names
}

/** 只在员工伸手那一刻读清单；读到过就不再打一枪（要新的按「重读」那枚按钮）。 */
async function loadDataFiles({ force = false } = {}) {
  if (dataFilesState.value === 'loading') return
  if (dataFilesState.value === 'ready' && !force) return
  dataFilesState.value = 'loading'
  try {
    const res = await http.get('/data-files', { params: { _ts: Date.now() } })
    dataFiles.value = Array.isArray(res?.data?.files) ? res.data.files : []
    dataFilesError.value = null
    dataFilesState.value = 'ready'
  } catch (err) {
    dataFilesError.value = err
    dataFilesState.value = 'failed'
  }
}

/** 就地改表：改的就是下一轮 send() 默认要发出去的那一枚，并随会话落盘（切回来还是这一张）。 */
function changeTableInSettings(value) {
  chooseDataTable(value)
  settingsOpen.value = true
  loadDataFiles()
}

function chooseDataTable(value) {
  clearSourceNotice()
  const nextFilename = typeof value === 'string' ? value : ''
  if (metricBinding.value && metricBinding.value.filename !== nextFilename) metricBinding.value = null
  activeDataFilename.value = nextFilename
  // Selecting a table after opening a document question makes this a joint
  // calculation task. QA mode excludes the data worker on the server.
  if (activeDataFilename.value && selectedLane.value === 'qa') chooseLane('analysis')
  syncActive()
}

function removeReferenceDocument(filename) {
  referenceDocuments.value = referenceDocuments.value.filter(name => name !== filename)
  if (!analysisTemplate.value) input.value = documentQuestion(input.value, referenceDocuments.value)
  syncActive()
}
function clearReferenceDocuments() {
  referenceDocuments.value = []
  if (!analysisTemplate.value) input.value = documentQuestion(input.value, [])
  syncActive()
}

/** 选择框下面那一行说的三件事：这一轮将发哪张表 / 清单读到哪一步了 / 用不用得上由谁判。 */
function dataTableFaceText() {
  const chosen = String(activeDataFilename.value || '')
  const picked = chosen
    ? `本次选择的文件：${chosen}`
    : '未选择数据文件'
  const tail = '分析某份表格时请选择该文件；查询制度可以不选。'
  if (dataFilesState.value === 'loading') return `${picked}｜正在加载文件列表……`
  if (dataFilesState.value === 'failed') {
    return `${picked}｜文件列表加载失败：${normalizeError(dataFilesError.value).message}请点击「刷新文件列表」重试。`
  }
  if (dataFilesState.value === 'ready') {
    return `${picked}｜共有 ${dataFiles.value.length} 份可选文件。${tail}`
  }
  return `${picked}｜点击选择框可查看可用文件。${tail}`
}

/**
 * 这一轮回答下面那一句：说的是【发出去时带的表】，不是「后端选了哪张表」。
 * 老会话里没有这一格（改前发出去就没记），那就一句都不画 —— 拿「不指定」冒充历史是假话。
 */
function dataTableOf(msg) {
  if (!msg || msg.role !== 'assistant') return ''
  if (typeof msg.dataFilename !== 'string') return ''
  return msg.dataFilename ? `已选择数据表：${msg.dataFilename}` : '本轮未指定数据表'
}

/**
 * R415 · 服务端那一份读数上屏：三态各有名字，一句都不替另一句背书。
 *
 *   报名字  终态帧交来一枚非空字符串 ⇒ 这一轮正好用了一份，报那一份的文件名；
 *   说不准  交来的是空串 ⇒ 后端明说「这一格说不清」。R414 的口径里零枚（这轮没跑数据）与
 *           多枚（调用方没点名，于是可见数据集全算了）在线上就是同一枚空串，所以界面也只说
 *           「说不准」，不替它挑一种 —— 挑了就是猜。
 *   不画    终态帧没这一格（旧后端、比树落后的镜像，以及 R414 并树之前的今天）⇒ 整句不出现。
 *
 * 🔴 为什么「不画」而不是回落到上面那句发依据：msg.dataFilename 说的是界面刚才点的那一张，
 * 拿它填这一格就是把发依据冒充成用表读数 —— 本单存在的理由，不做。为什么不写「服务端未告知」：
 * 那句话说的是【这一版构建】没有这一格，不是【这一轮】的读数，而今天真机每一轮都撞上它；把一枚
 * 部署事实挂成每轮的结论，与同屏 lane-readout 的既定口径（后端没发读数就整条不画）也是拧着的。
 * 空串与缺席必须分得开：前者有一句、后者一句都没有，所以这里只在【亲眼读到字符串】时才有话。
 */
function serverDataOf(msg, index) {
  if (!msg || msg.role !== 'assistant') return ''
  const live = readTurn(serverDataReads, msg, index)
  const read = typeof live === 'string' ? live
    : (typeof msg.serverDataFilename === 'string' ? msg.serverDataFilename : null)
  if (read === null) return ''
  if (read === '') return '未能确认唯一的数据表，可能未使用表格或使用了多份。'
  return `本轮数据来源：${read}`
}

/**
 * 把终态帧那一格抄进这一轮：表里那份管当场重渲染，消息对象那份管随会话落盘与刷新复原。
 * 🔴 只在读到字符串时才写：undefined／null／非字符串一律不写，也就是留在「不画」那一态 ——
 * 把缺席写成空串会说成「说不准」（后端明明没说话），写成请求值就是说假话。
 */
function adoptServerDataRead(turn, msg, result) {
  const read = result?.state?.terminalDataFilename
  if (typeof read !== 'string') return
  serverDataReads.value = storeBag(serverDataReads, turn, read)
  if (msg) msg.serverDataFilename = read
}

/**
 * R510 · 终态帧其余四枚键的屏侧脸：与上面 adoptServerDataRead 同一手法，一枚键一张脸。
 *
 * 后端今天在两枚出口都交出这四枚（/ask 与 /approve 各自的 request.completed，现读
 * app/api/v1/chat.py 那两处 data 字面），lib 侧自 R501 起也整份交回了
 * （result.state.terminalRead.data），唯独屏上一行都没读 —— 本单补的就是这一格。
 *
 * 🔴 三形各一张脸，两两不许并：
 *   给了   后端交了这一格 ⇒ 报那一枚值。0 也是值（这一轮真的一枚工因都没起），照实说，
 *          不许把 0 当成「没读到」；
 *   空值   后端交了这一格，但交回来的是空串／null ⇒ 明说「它开了口，没给内容」；
 *   缺席   这一格压根没来 ⇒ 整句不出现。今天真有三个这种场合：缓存命中那一腿压根不发
 *          request.completed（app/api/v1/chat.py 的 cached_response() 只发 status/text/
 *          sources/done），队列终态载荷不带这几枚键，比树落后的镜像同理。
 * 空值与缺席必须分开：前者有一句、后者一句都没有 —— 与 r415 为 data_filename 钉的三态同口径。
 * 🔴 缺席也不许回落到本地现成的数：会话号界面自己就有（activeId），答案长度本地也数得出
 * （msg.content.length），耗时界面自己也能掐表。拿它们填这一格就是把「我发出去的／我算的」
 * 冒充成「后端报回来的」。四枚各一句，不许揉成一句「本轮读数」：揉在一起就没法说清
 * 哪一枚缺席、哪一枚给了空值。
 */
const TERMINAL_READ_SHAPES = {
  session_id: { label: '会话编号', unit: '' },
  worker_count: { label: '处理步骤', unit: ' 项' },
  elapsed: { label: '本次用时', unit: ' 秒' },
  answer_length: { label: '回答字数', unit: ' 个字符' },
}
const TERMINAL_READ_KEYS = Object.keys(TERMINAL_READ_SHAPES)

/** 一枚键的一张脸：给了报值／给了空值明说空值／整格缺席返回空串（模板那条 v-if 就不画）。 */
function terminalReadFace(msg, index, key) {
  if (!msg || msg.role !== 'assistant') return ''
  const live = readTurn(terminalReads, msg, index)
  const bag = live || (msg.terminalReadData && typeof msg.terminalReadData === 'object' ? msg.terminalReadData : null)
  if (!bag || !Object.prototype.hasOwnProperty.call(bag, key)) return ''
  const shape = TERMINAL_READ_SHAPES[key]
  const value = bag[key]
  if (value === '' || value === null) return shape.label + '：暂无记录'
  return shape.label + '：' + value + shape.unit
}

function terminalSessionFace(msg, index) { return terminalReadFace(msg, index, 'session_id') }
function terminalWorkerFace(msg, index) { return terminalReadFace(msg, index, 'worker_count') }
function terminalElapsedFace(msg, index) { return terminalReadFace(msg, index, 'elapsed') }
function terminalAnswerFace(msg, index) { return terminalReadFace(msg, index, 'answer_length') }

/**
 * 把终态帧那四枚键抄进这一轮：袋里那份管当场重渲染，消息对象那份管随会话落盘与刷新复原。
 * 🔴 只抄【亲眼在场】的键：data 里没有这一枚就不写进袋子，让它留在「缺席」那一态 ——
 * 把缺席写成空串或 null 会说成「后端交了空值」（后端明明没说话），写成请求值就是说假话。
 * undefined 也不写：那是键在而值没构造出来，与后端真交了空值不是同一件事，屏上无话可说。
 */
function adoptTerminalReads(turn, msg, result) {
  const data = result?.state?.terminalRead?.data
  if (!data || typeof data !== 'object') return
  const kept = {}
  for (const key of TERMINAL_READ_KEYS) {
    if (!Object.prototype.hasOwnProperty.call(data, key)) continue
    if (data[key] === undefined) continue
    kept[key] = data[key]
  }
  if (!Object.keys(kept).length) return
  terminalReads.value = storeBag(terminalReads, turn, kept)
  if (msg) msg.terminalReadData = { ...kept }
}

// ==================== 图表解析 ====================

// 图表以 ![标题](/api/v1/artifacts/<id>/content) 的形式出现在回答里，该地址需要携带 Bearer
// 头才能取回，所以匹配范围必须覆盖 artifact 相对地址；/static/ 保留给历史会话。
const CHART_IMAGE_PATTERN = /!\[([^\]]*)\]\(((?:\/(?:static|api\/v1)\/|v1\/artifacts\/|artifacts\/)[^)]+)\)/g

function parseCharts(content) {
  const charts = []
  if (!content) return charts
  const re = new RegExp(CHART_IMAGE_PATTERN.source, 'g')
  let m
  while ((m = re.exec(content)) !== null) {
    charts.push({ caption: m[1], src: m[2] })
  }
  return charts
}

import { weeklyScope, conflictsWithScope } from '../lib/weekly-scope'

function weeklyBreakdown(content) {
  if (!content?.includes('纳入计算的明细：')) return null
  const weekly = content.includes('| 周起始日（周一） |')
  if (!weekly && !content.includes('暂不比较各周变化')) return null
  const split = content.indexOf('\n\n期间：')
  if (split < 0 || content.lastIndexOf('\n\n期间：') !== split) return null
  const [basis, rows] = content.slice(split).split('\n\n纳入计算的明细：\n\n')
  if (!rows) return null
  return {
    summary: stripChartMarkers(content.slice(0, split)).replace(/^图表已生成[：:]\s*$/gm, '').trim(),
    weekly, basis: basis.trim(), rows: rows.replace(/\n\n未生成趋势图[^。]*。$/, ''),
  }
}

function weeklyChartId(msg) {
  const charts = parseCharts(msg.content)
  return charts.length === 1 ? charts[0].src.match(/^\/api\/v1\/artifacts\/([\w-]+)\/content$/)?.[1] : ''
}

async function reuseWeeklySource(msg) {
  if (checkingSelection.value || loading.value || hitl.value) return
  const session = activeId.value
  let request = turnIdOf(msg)
  const prior = activeDataFilename.value
  const controller = new AbortController()
  checkSelected = controller
  checkingSelection.value = true
  try {
    if (!request) {
      // Older history rows may only retain the chart. Resolve its original request,
      // never infer a table from the wording or the most recent file list.
      const id = weeklyChartId(msg)
      if (!id) throw new Error('missing_chart')
      const response = await http.get('/artifacts', {
        params: { artifact_id: id, limit: 1 }, signal: controller.signal,
      })
      const chart = response.data.artifacts.find(item => item.artifact_id === id
        && String(item.session_id || '').split(':')[0] === session)
      request = chart?.request_id
      if (!request) throw new Error('missing_chart_request')
    }
    const { data } = await http.get('/calculations', {
      params: { request_id: request, limit: 100 }, signal: controller.signal,
    })
    if (controller.signal.aborted || activeId.value !== session || prior !== activeDataFilename.value) return
    const rows = data.items.filter(row => row.status === 'completed' && row.request_id === request
      && String(row.parameters?.session_id || '').split(':')[0] === session)
    const name = rows[0]?.parameters?.filename
    const version = rows[0]?.dataset_version_id
    if (!name || !version || rows.some(row => row.parameters?.filename !== name || row.dataset_version_id !== version)) {
      note('无法确定原表及版本，请点“选择数据”核对后再提问。', 'warn')
      return
    }
    const scope = weeklyScope(rows)
    if (scope === null || rows.length === 100) {
      note('这次分析的筛选范围无法完整还原。请重新选表并写明条件，原问题已保留。', 'warn')
      return
    }
    useSearchItem({ kind: '数据表', title: name, version, meta: datasetVersionLabel(version), scope })
    note(scope ? '已带入原表、版本和筛选条件。可取消原筛选再改问。' : '已选用这次分析的表和版本，原分析未限定范围。', 'info')
  } catch {
    if (!controller.signal.aborted) note('暂时无法核对原表，问题已保留。请稍后再试。', 'warn')
  } finally {
    if (!controller.signal.aborted) checkingSelection.value = false
  }
}

function stripChartMarkers(content) {
  if (!content) return content
  return content.replace(new RegExp(CHART_IMAGE_PATTERN.source, 'g'), '')
}

// ==================== 聊天 ====================

async function startNewTask() {
  if (sessionLocked.value) return
  closeChatTools()
  historyQuery.value = ''
  sessionNavigation += 1
  openingSession.value = ''
  rememberQuestion()
  preparedReturn.value = null
  newSession()
  input.value = ''
  reuseDraft.value = null
  metricBinding.value = null
  reuseStatus.value = ''
  showEarlierTurns.value = false
  await router?.replace({ name: 'chat', query: {} })
}

async function onChatAsk(e) {
  const detail = e.detail
  const query = typeof detail === 'string' ? detail : detail?.query
  if (!query) return
  if (loading.value || hitl.value) {
    note('请先完成当前回答或处理待确认操作，再调整资料。', 'warn')
    return
  }
  if (analysisTemplate.value) leaveAnalysisTemplate(false)
  const previous = detail?.prepare && (preparedReturn.value || {
    sessionId: activeId.value, location: { ...route?.query }, draft: captureQuestion(),
  })
  if (detail?.newTask) await startNewTask()
  if (previous) preparedReturn.value = previous
  templatePickerOpen.value = false
  taskOrigin.value = detail?.origin || null
  const previousFilename = activeDataFilename.value
  activeDataFilename.value = typeof detail === 'string' || detail?.documentFilenames?.length
    ? activeDataFilename.value
    : typeof detail?.filename === 'string' ? detail.filename : activeDataFilename.value
  const hasMetricContract = detail && typeof detail === 'object'
    && (Object.prototype.hasOwnProperty.call(detail, 'metricDefinitionId')
      || Object.prototype.hasOwnProperty.call(detail, 'expectedDataVersionId'))
  if (hasMetricContract) {
    metricBinding.value = {
      session_id: activeId.value,
      filename: String(detail.filename || ''),
      version_id: String(detail.expectedDataVersionId || ''),
      definition_id: String(detail.metricDefinitionId || ''),
      label: String(detail.metricLabel || ''),
      expected_sha256: String(detail.metricBindingSha256 || ''),
      cancelled: false,
      auto: !Object.prototype.hasOwnProperty.call(detail, 'metricDefinitionId'),
      explicit: true,
    }
  } else if (previousFilename !== activeDataFilename.value) {
    metricBinding.value = null
  }
  analysisDraftOpen.value = true
  input.value = query
  referenceDocuments.value = normalizeDocumentNames(detail?.documentFilenames || [detail?.documentFilename])
  syncActive()
  if (detail?.prepare) {
    chooseLane(activeDataFilename.value ? 'analysis' : referenceDocuments.value.length ? 'qa' : '')
    nextTick(() => {
      const field = document.querySelector('[data-testid="chat-input"]')
      field?.focus()
      if (field) field.scrollTop = 0
    })
    return
  }
  send(activeDataFilename.value)
}
function openAnalysisTemplates() {
  templatePickerOpen.value = true
  nextTick(() => analysisTemplateHeading.value?.focus())
}

function captureQuestion() {
  return {
    notice: streamNote.value,
    tone: noteTone.value,
    input: input.value,
    filename: activeDataFilename.value,
    documents: [...referenceDocuments.value],
    lane: selectedLane.value,
    metric: metricBinding.value,
    origin: taskOrigin.value,
    open: analysisDraftOpen.value,
    settings: settingsOpen.value,
  }
}

watch([input, activeDataFilename], () => {
  if (streamNote.value.startsWith('还没有选定原表')) note('')
}, { flush: 'sync' })

function restoreQuestion(question) {
  const selectionChanged = activeDataFilename.value !== question.filename
    || referenceDocuments.value.length !== question.documents.length
    || referenceDocuments.value.some((name, index) => name !== question.documents[index])
  input.value = question.input
  activeDataFilename.value = question.filename
  referenceDocuments.value = [...question.documents]
  metricBinding.value = question.metric
  taskOrigin.value = question.origin
  analysisDraftOpen.value = question.open
  settingsOpen.value = question.settings
  if (selectedLane.value !== question.lane) chooseLane(question.lane)
  note(question.notice || '', question.tone)
  if (selectionChanged) syncActive()
}

function rememberQuestion() {
  const id = activeId.value
  if (!id) return
  const original = preparedReturn.value?.sessionId === id ? preparedReturn.value.draft : null
  if (!original && analysisTemplate.value) leaveAnalysisTemplate(false)
  const draft = original || captureQuestion()
  rememberSessionDraft(Boolean(draft.input?.trim()))
  if (draft.input?.trim()) questionDrafts.set(id, draft)
  else questionDrafts.delete(id)
}

function changeQuestionSession(id, change = () => switchSession(id)) {
  if (id === activeId.value) {
    change()
    return
  }
  rememberQuestion()
  preparedReturn.value = null
  change()
  input.value = ''
  const draft = questionDrafts.get(id)
  if (draft && !messages.value.some(row => row.answer_withheld)) restoreQuestion(draft)
}

async function returnToOriginalQuestion() {
  const original = preparedReturn.value
  if (!original) return
  preparedReturn.value = null
  if (original.sessionId !== activeId.value) changeQuestionSession(original.sessionId)
  if (messages.value.some(row => row.answer_withheld)) {
    input.value = original.draft.input
    note('已恢复原问题。请重新选择当前可用的资料。', 'info')
  } else {
    restoreQuestion(original.draft)
  }
  await router?.replace({ name: 'chat', query: original.location })
  await restoreScroll()
  focusQuestion()
}

function clearTemplateSelection() {
  analysisTemplate.value = null
  sourcePicker.value = ''
  questionBeforeTemplate = null
  templatePickerOpen.value = false
}

function leaveAnalysisTemplate(restoreFocus = true) {
  const original = questionBeforeTemplate
  if (analysisTemplate.value) templateDrafts.set(analysisTemplate.value.id, captureQuestion())
  clearTemplateSelection()
  if (original) restoreQuestion(original)
  if (restoreFocus) nextTick(focusQuestion)
}

function prepareAnalysisTemplate(template) {
  if (loading.value || hitl.value) return
  const current = captureQuestion()
  if (analysisTemplate.value) templateDrafts.set(analysisTemplate.value.id, current)
  else questionBeforeTemplate = current
  analysisTemplate.value = template
  templatePickerOpen.value = false
  restoreQuestion(templateDrafts.get(template.id) || {
    ...current, notice: '', input: template.query, lane: template.id === 'report' ? 'report' : LANE_UNDECLARED, open: true, settings: false,
  })
  nextTick(() => {
    focusQuestion()
    const field = document.querySelector('[data-testid="chat-input"]')
    if (field) field.scrollTop = 0
  })
}

function cancelMetricBinding() {
  const current = metricBinding.value
  if (!current || !current.definition_id) return
  metricBinding.value = { ...current, definition_id: '', label: '', cancelled: true, explicit: true }
}

const reuseBusy = ref(false)
const reuseStatus = ref('')
const reuseDraft = ref(null)
const weeklyDraftCard = ref(null)
const activeWeeklyDraft = computed(() => reuseDraft.value?.session_id === activeId.value
  && reuseDraft.value.filename === activeDataFilename.value ? reuseDraft.value.week : null)
const weeklyReview = computed(() => {
  const week = activeWeeklyDraft.value
  const question = input.value.trim()
  if (!week || !question || isWeeklyPresentationEdit(week.question.trim(), question)) return ''
  const range = questionWeekRange(question)
  if (range?.start !== week.start || range.end !== week.end) return 'period'
  return question === week.reviewedQuestion ? '' : 'scope'
})

function chooseWeeklyDocuments(versions) {
  const week = activeWeeklyDraft.value
  if (!week) return
  reuseDraft.value = { ...reuseDraft.value, week: { ...week, documentVersions: versions } }
  referenceDocuments.value = Object.keys(versions)
  syncActive()
}

async function previewWeeklyDocument(document) {
  const sessionId = activeId.value
  const opened = { filename: document.filename, weeklySession: sessionId }
  await openSourcePreview(opened)
}

function useWeeklyPreview() {
  const week = activeWeeklyDraft.value
  if (!week || preview.weeklySession !== activeId.value || !preview.version || preview.loading || preview.error) return
  chooseWeeklyDocuments({ ...week.documentVersions, [preview.filename]: preview.version })
  closeSourcePreview()
  weeklyDraftCard.value?.focus({ preventScroll: true })
}

function selectReportWeek(event) {
  const week = activeWeeklyDraft.value
  if (!week) return
  const updated = weeklyQuestion(week.originalQuestion, week.period, event.target.value)
  if (!updated) {
    event.target.value = week.start
    return
  }
  const range = questionWeekRange(input.value)
  const edited = range && weeklyQuestion(input.value, range, updated.start)
  reuseDraft.value = { ...reuseDraft.value, week: { ...week, ...updated, reviewedQuestion: '' } }
  input.value = edited?.question ?? updated.question
}

function reviewWeeklyQuestion() {
  if (weeklyReview.value !== 'scope') return
  reuseDraft.value = { ...reuseDraft.value, week: { ...activeWeeklyDraft.value, reviewedQuestion: input.value.trim() } }
}

async function reuseAnalysis(record, weekly = false) {
  if (loading.value || hitl.value || reuseBusy.value || input.value.trim()) {
    reuseStatus.value = '请先处理待确认操作或当前输入，再准备另一份分析。'
    return
  }
  reuseBusy.value = true
  reuseStatus.value = '正在核对当前资料的权限、版本和字段……'
  const filename = activeDataFilename.value || record.parameters?.filename
  const originalSession = activeId.value
  try {
    const calculationRunId = record?.calculation_run_id
    if (!calculationRunId) throw new Error('原计算缺少编号，无法复用')
    const response = await http.get(`/calculations/${encodeURIComponent(calculationRunId)}/reuse`)
    const draft = analysisReuseDraft(record, response.data)
    if (weekly) {
      const period = nextWeekPeriod(record)
      if (!period) throw new Error('原任务未记录一段可复用的完整周。')
      const update = weeklyQuestion(draft.question, period, period.start)
      if (!update) throw new Error('无法准备下一周，请用普通复用核对期间。')
      const documentNames = normalizeDocumentNames([
        ...(contextAnalysisTurn.value?.msg.documentFilenames || []),
        ...referenceDocuments.value,
        ...contextSources.value.map(row => row.filename),
      ])
      const documents = await Promise.all(documentNames.map(async filename => {
        try {
          const history = await http.get(`/documents/${encodeURIComponent(filename)}/versions`)
          const newer = revisionsAfter(record.completed_at || record.created_at, history.data?.versions)
          return { filename, status: newer?.length ? '已有新版' : newer ? '可查阅' : '版本待核对' }
        } catch (error) {
          const status = error?.response?.status
          return { filename, status: status === 403 || status === 404 ? '当前不可查阅' : '版本暂时无法核对' }
        }
      }))
      draft.week = { ...update, period, originalQuestion: draft.question,
        oldVersion: record.dataset_version_id, documents, documentVersions: documents.length ? null : {} }
      draft.question = update.question
    }
    if (loading.value || hitl.value || input.value.trim() || activeId.value !== originalSession
        || (activeDataFilename.value && activeDataFilename.value !== filename)) {
      reuseStatus.value = '资料或输入已经变化，未覆盖当前内容，请重新选择。'
      return
    }
    await startNewTask()
    activeDataFilename.value = draft.filename
    input.value = draft.question
    reuseDraft.value = { ...draft, session_id: activeId.value }
    if (draft.week) settingsOpen.value = false
    metricBinding.value = {
      session_id: activeId.value,
      filename: draft.filename,
      version_id: draft.version_id,
      definition_id: draft.metric_binding?.definition_id || '',
      label: draft.metric_binding
        ? `${draft.metric_binding.metric_name} · ${draft.metric_binding.definition_version} · ${draft.metric_binding.formula}`
        : '',
      expected_sha256: draft.metric_binding_sha256 || '',
      cancelled: false,
      explicit: true,
    }
    taskOrigin.value = null
    referenceDocuments.value = []
    chooseLane(draft.week ? 'analysis' : '')
    const versionLabel = datasetVersionLabel(draft.version_id) || '版本号未标注'
    reuseStatus.value = draft.week ? '已准备周报草稿。核对期间和资料后发送，计算完成后可生成报告。' : draft.metric_binding
      ? `已准备新任务，当前资料 ${versionLabel}。沿用原计算规则：${metricBinding.value.label}。请核对原有期间和条件，重新选择文档依据后发送。`
      : `已按原条件准备新分析，当前资料 ${versionLabel}。请核对期间和筛选条件，重新选择文档依据后发送。`
    syncActive()
    await nextTick()
    if (draft.week) {
      weeklyDraftCard.value?.scrollIntoView({ block: 'nearest' })
      weeklyDraftCard.value?.focus({ preventScroll: true })
    } else {
      focusQuestion()
    }
  } catch (error) {
    reuseStatus.value = error?.response ? errorDetail(error, '当前资料无法核对，未准备新分析。') : error.message || '当前资料无法核对，未准备新分析。'
  } finally { reuseBusy.value = false }
}


// 面板被 v-show 常驻，切工作区不会触发卸载钩子，所以「切走时写回 scrollTop」这条路
// 以前是断的：整页刷新后位置就丢。改成滚动本身去抖写回，与切页时机解耦。
let scrollSaveTimer = null

function flushScroll() {
  if (scrollSaveTimer) {
    clearTimeout(scrollSaveTimer)
    scrollSaveTimer = null
  }
  rememberScroll()
}

function onScroll(e) {
  scrollOffset.value = e.target.scrollTop
  if (scrollSaveTimer) return // 一串滚动只在停手后落一次盘
  scrollSaveTimer = setTimeout(flushScroll, 400)
}

// 刷新或关掉页面前，浏览器会先给一次 hidden，用它把最后一次滚动落盘。
function onVisibilityChange() {
  if (document.visibilityState === 'hidden') flushScroll()
}

async function scrollBottom() {
  await scrollTo(chatEl.value)
}

async function restoreScroll() {
  await nextTick()
  if (!chatEl.value) return
  if (scrollOffset.value > 0) chatEl.value.scrollTop = scrollOffset.value
  else await scrollTo(chatEl.value, 'auto')
}

// 顶栏那个绿点以前是写死的：不管机器上有没有模型，它都显示「本地模型」。
// 现在改成读 /health/details 的 problems，读不到就显示「状态未知」——不确定不是坏消息，
// 把不确定画成健康才是。
const serviceHealth = ref(null)
const runtimeHealth = computed(() => healthForRole(serviceHealth.value, access.value.role))
const modelStateValue = computed(() => modelState(runtimeHealth.value))
const modelStateText = computed(() => modelStatusText(runtimeHealth.value))
// R268 · G07：那枚点只管「权重在不在、还有没有别格不对劲」；具体不对劲的是哪几格，由这一份
// 名单逐格说（lib/health.js 一族一句，六族六张脸）。这里只做挂载，本面板不当第二套判断。
const runtimeFaceList = computed(() => runtimeFaces(runtimeHealth.value))

// ==================== R458 · 判据①：面板不再是全站第二处「绕开缓存」的读取点 ====================
//
// 改前（本单基点 09c968f 的现读：本文件那三行 refreshRuntimeHealth 与挂载期那一句）：挂载
// 那一句写的是 force 那一档，穿掉的正是 lib/health.js 那 60 秒缓存 —— 于是壳层进工作台刚打完
// 一发（App.vue 的 readRuntimeHealth，R452 已收成「进工作台恰好一发」），面板一挂上又自己去
// 问第二遍：一个人站在柜台前问两遍同一件事。这一格改成【与全站同一份读数】：缓存里已经有一发
// 就直接用它，面板自己并发挂载（切屏来回、快进快出）也只留一发在路上；穿透缓存这一档今天只剩
// 一个入口，就是下面那枚「再看一次」，由员工伸手才按得动（判据②）。

/** 同一份读数的唯一入口：60 秒缓存热着就一枚请求都不发；冷着也只有一发在路上。 */
function sharedRuntimeHealth() {
  if (panelRuntimeRead) return panelRuntimeRead
  const own = fetchRuntimeHealth().then((read) => {
    if (panelRuntimeRead === own) panelRuntimeRead = null
    return read
  })
  panelRuntimeRead = own
  return own
}

async function refreshRuntimeHealth({ force = false } = {}) {
  const read = force ? await fetchRuntimeHealth({ force: true }) : await sharedRuntimeHealth()
  // 刷新失败时保留上一次的异常原因，但这次不能算刷新成功。
  if (force && !read) return null
  serviceHealth.value = read
  return runtimeHealth.value
}

// ==================== R458 · 判据②：「再看一次」这一格 ====================
//
// 纪律照本文件 session-pull 那一族（serverPull / pullServerSessions）：挂载期一枚请求都不发，
// 伸手才发；sending 期间按不动第二枚；落到哪一格就说哪一格的话。这行字不许长期赖在屏上冒充
// 「当前状态」，所以给它一枚会自己退场的 timer —— 卸载时清干净，切屏来回不留尾巴（判据②）。
// 判定不复算：借的还是 lib/health.js 那两把尺（modelState / runtimeFaces），面板不立第三套。

const RECHECK_FACE_HOLD_MS = 30_000
const runtimeRecheck = ref({ phase: 'idle', outcome: '' })
let recheckFaceTimer = null

function clearRecheckFaceTimer() {
  if (!recheckFaceTimer) return
  clearTimeout(recheckFaceTimer)
  recheckFaceTimer = null
}

/** 那句话过期就收回 idle：屏上留着的是「刚才那一刻」，不是「现在」。 */
function retireRecheckFace() {
  clearRecheckFaceTimer()
  if (runtimeRecheck.value.phase === 'sending') return
  runtimeRecheck.value = { phase: 'idle', outcome: '' }
}

/** 读数「长得一不一样」只由既有那两把尺算，面板不碰后端键名。 */
function healthSignature(read) {
  const faces = runtimeFaces(read).map(face => face.kind + (face.id || '')).join(',')
  return modelState(read) + '|' + faces
}

function runtimeRecheckFace(state) {
  if (!state || state.phase === 'idle') return null
  if (state.phase === 'sending') return { tone: 'info', text: '正在刷新服务状态…' }
  if (state.outcome === 'unreachable') {
    return {
      tone: 'warn',
      text: runtimeHealth.value ? '暂时无法刷新，仍显示上次的状态。请稍后再试。' : '暂时无法获取服务状态，请稍后再试。',
    }
  }
  const now = modelStatusText(runtimeHealth.value)
  if (state.outcome === 'same') return { tone: 'info', text: '已刷新，服务状态未变化。' }
  return { tone: 'info', text: `最新服务状态：${now}。` }
}

async function recheckRuntimeHealth() {
  if (runtimeRecheck.value.phase === 'sending') return
  clearRecheckFaceTimer()
  const before = healthSignature(runtimeHealth.value)
  runtimeRecheck.value = { phase: 'sending', outcome: '' }
  const read = await refreshRuntimeHealth({ force: true })
  const outcome = read === null ? 'unreachable' : (healthSignature(read) === before ? 'same' : 'changed')
  runtimeRecheck.value = { phase: 'done', outcome }
  recheckFaceTimer = setTimeout(retireRecheckFace, RECHECK_FACE_HOLD_MS)
}

// 回到「问一句」这一屏：屏上的正文以服务端落库那一份为准（批准可能是在另一屏点的）。
onActivated(async () => {
  if (messages.value.length || hitl.value) await reconcileAuthoritativeBody()
  if (hitl.value && !deciding.value) await refreshPendingDecision({ recoverReport: hitl.value.decisionUnknown })
  restoreQueuedTurns({ refresh: true })
})

onMounted(() => {
  refreshRuntimeHealth()
  restoreQueuedTurns()
  window.addEventListener('chat-ask', onChatAsk)
  window.addEventListener('resize', keepMobileInputVisible)
  window.visualViewport?.addEventListener('resize', keepMobileInputVisible)
  document.addEventListener('visibilitychange', onVisibilityChange)
  // 地址带着深链时，「恢复上次看的那一条」这条路要关掉：那正是判据①明令不许的静默落到最新一轮。
  // loadSessions() 照旧要跑 —— 本机有没有这一条会话，靠的就是它。
  const linked = Boolean(deepLinkFromQuery(route?.query))
  if (!sessions.value.length) {
    const storedActive = loadSessions()
    if (!activeId.value && storedActive && !linked) activeId.value = storedActive
  }
  if (!activeId.value) activeId.value = genId()
  // 只在 store 里还没有这份会话时回填，避免把正在写入的流替换掉。
  if (!messages.value.length && !linked) {
    if (hasCachedDocumentEvidence(activeId.value)) openSession(activeId.value)
    else restoreActive(activeId.value)
  }
  ensureSession()
  restoreScroll()
  // 浏览器里才补这一刀：本地那一腿 setup 期已经走完，这里只补「本机没有 → 问后端」那一枪，
  // 以及给已经落定的那一轮滚一次（setup 期 chatEl 还没挂上，滚不动）。
  if (linked) applyDeepLink()
})

onUnmounted(() => {
  sessionNavigation += 1
  stopQueueWatches()
  // R458 · 判据②：伸手那一格留下的 timer 必须跟着面板一起收掉，不许在卸载后自己醒过来。
  clearRecheckFaceTimer()
  window.removeEventListener('chat-ask', onChatAsk)
  window.removeEventListener('resize', keepMobileInputVisible)
  window.visualViewport?.removeEventListener('resize', keepMobileInputVisible)
  document.removeEventListener('visibilitychange', onVisibilityChange)
  flushScroll()
})

// B1 的根因（10-07 现读：问一句之后屏上 0 行，刷新才看见）：store 里的 messages 是一枚
// shallowRef，而这一屏从头到尾只往那枚数组里 push、往消息对象上塞 content —— 两种写法都
// 换不了引用，Vue 就不重渲染。流式帧到的时候字其实已经进了消息对象，屏上却一动不动。
// 这里补的就是那一格「换引用」：派生态的写法与上面注释里那几张脸表同一条（整表换新）。
function repaint() {
  messages.value = [...messages.value]
}

function streamTick() {
  flush()
  repaint()
}

async function send(dataFilename = activeDataFilename.value, refreshRecord = null, renderRequest = null, allowWithoutPdf = false) {
  if (!access.value.canAnalyze) {
    if (refreshRecord || renderRequest) return
    dataFilename = ''
    selectedLane.value = 'qa'
  }
  const draft = renderRequest?.message || refreshRecord?.parameters?.query || input.value.trim()
  if (!draft || loading.value) return
  if (!renderRequest && !refreshRecord && pdfLaneMismatch.value && !allowWithoutPdf) {
    globalThis.document?.querySelector('.pdf-lane-hint button')?.focus()
    return
  }
  if (!renderRequest && !refreshRecord && !analysisTemplate.value && !activeWeeklyDraft.value && !hitl.value
      && access.value.canAnalyze && !dataFilename && !referenceDocuments.value.length && projectIn(draft)
      && /未完成|没完成|项目进度|影响验收/.test(draft) && !/导出|报告|图表|对比|比较/.test(draft)
      && !projectIn(draft.replace(projectIn(draft), ''))) {
    progressCode.value = projectIn(draft).toUpperCase()
    return
  }
  if (!refreshRecord && !renderRequest && !hitl.value && !analysisTemplate.value && !messages.value.length
      && access.value.canUpload && assistantExpense?.value?.session === activeId.value
      && assistantExpense.value.request && /^(?:帮我|请|查一下|看看|查询|查看|查|这笔|我的|刚才的|刚才提交的)*(?:费用申请|报销申请|报销|申请)(?:的)?(?:进度|状态|到哪了|审批到哪了)[？?。]*$/.test(draft)) {
    if (!assistantActions.value) return
    await assistantActions.value.check()
    if (input.value.trim() === draft) input.value = ''
    return
  }
  if (analysisTemplate.value?.id === 'report' && !dataFilename) {
    sourcePicker.value = 'table'
    return
  }
  if (!dataFilename && !refreshRecord && access.value.canAnalyze
      && /(?:沿用|按|用|根据|基于)(?:刚才|上一轮|上次|之前|这|原来)(?:的|那张|张|份)?.{0,10}(?:表|台账|数据)/.test(draft)) {
    settingsOpen.value = true
    note('还没有选定原表。请在之前的回答里点“用这张表追问”，或从“选择数据”中选表。问题已保留。', 'warn')
    return
  }
  if (checkingSelection.value) {
    note('正在核对资料，请稍后再发送。', 'warn')
    return
  }
  if (weeklyReview.value) {
    weeklyDraftCard.value?.focus()
    return
  }
  if (activeWeeklyDraft.value?.documentVersions === null) {
    reuseStatus.value = '请先选用查阅过的制度，或选择本次只分析数据。'
    weeklyDraftCard.value?.focus()
    return
  }
  const sessionId = activeId.value
  const lane = renderRequest?.lane ?? (refreshRecord ? 'analysis' : selectedLane.value)
  let text = renderRequest ? draft : documentQuestion(draft, lane === 'report' || dataFilename ? [] : referenceDocuments.value)
  if (hitl.value) {
    note('请先处理待确认动作，再发起新一轮提问。', 'warn')
    return
  }
  if (dataFilename) activeDataFilename.value = dataFilename
  const reusePin = !renderRequest && !refreshRecord && reuseDraft.value?.filename === dataFilename && reuseDraft.value?.session_id === activeId.value
    ? reuseDraft.value : null
  const searchVersion = !renderRequest && !refreshRecord && searchSelection.value?.title === dataFilename
    ? searchSelection.value.version : null
  const priorScope = searchVersion && !reusePin && !analysisTemplate.value && searchSelection.value.scope
  if (priorScope) {
    if (conflictsWithScope(draft)) {
      note('问题里有新的范围。请先取消原筛选，或删掉问题里的新条件。', 'warn')
      return
    }
    text = priorScope + '。' + text
  }
  const choiceForSend = modelChoice.value
  const bindingForSend = metricBinding.value?.session_id === activeId.value
    && metricBinding.value?.filename === dataFilename
    ? metricBinding.value : null
  const reportVersion = (lane === 'report' || (lane === 'analysis' && asksForPdf(draft))) && dataFilename && !renderRequest && !refreshRecord
    && effectiveOrigin.value?.kind !== 'alert' && !draft.startsWith('请将以下已完成的分析原文排版导出')
    ? dataFiles.value.find(row => row.filename === dataFilename)?.version_id : ''
  const expectedVersion = reusePin?.version_id || searchVersion
    || (bindingForSend?.explicit && bindingForSend.version_id) || reportVersion
  const documentVersions = reusePin?.week?.documentVersions ?? reusePin?.documentVersions
  const selectedDocuments = renderRequest ? (renderRequest.documents || []) : refreshRecord ? []
    : documentVersions ? Object.keys(documentVersions) : [...referenceDocuments.value]
  const canReplay = !refreshRecord && dataFilename && !reusePin?.week && !bindingForSend?.definition_id && !selectedDocuments.length
    && effectiveOrigin.value?.kind !== 'alert' && !draft.startsWith('请将以下已完成的分析原文排版导出')
  const canRefreshPolicy = !refreshRecord && selectedDocuments.length === 1 && !reusePin?.week && !bindingForSend?.definition_id
    && effectiveOrigin.value?.kind !== 'alert' && !/PDF|生成|导出|绘制|画图/i.test(draft)
    && /费用发生后\s*(?:几|多少)\s*个?\s*(?:工作日|自然日|天)\s*(?:内|以内)\s*(?:提交|提供)原始凭证/.test(draft)
  const weeklyDataOnly = Boolean(documentVersions && !selectedDocuments.length)
  if (reusePin?.week && selectedDocuments.length) {
    text += '\n核对所选制度中适用于本期的条款与适用条件，引用原文。依据不足时请说明。'
  }
  reuseDraft.value = null
  if (priorScope) searchSelection.value = { ...searchSelection.value, scope: '' }

  closeChatTools()
  if (serverPull.value.phase === 'done') serverPull.value = { phase: 'idle' }
  settingsOpen.value = false
  messages.value.push({ role: 'user', sentAt: Date.now(), content: text, sources: null, taskOrigin: effectiveOrigin.value })
  if (analysisTemplate.value && !renderRequest && !refreshRecord) {
    templateDrafts.delete(analysisTemplate.value.id)
    settingsOpen.value = false
    clearTemplateSelection()
  }
  input.value = ''
  // mid 是这一轮的脸的钥匙：排队位次与缓存改版核对都是流结束之后才异步回来的，而 store 的
  // messages 是 shallowRef，往消息对象上塞属性触发不了重渲染。派生态住在组件的 ref 表里，
  // 消息对象上那一份（msg.sources / msg.cache / msg.queue）只负责随会话落盘与历史复原。
  // R268 · G03：把这一轮发出去的表一起记进这条回答 —— 落盘之后刷新与换屏都还说得出「那一次
  // 问的是哪张表」。这是界面的发依据，不是后端的用表读数（那枚字段今天线上没有）。
  messages.value.push({
    role: 'assistant', sentAt: Date.now(), content: '', steps: [], sources: null, mid: genId(), dataFilename: dataFilename || '',
    waitingForAnswer: true,
    ...(expectedVersion ? { dataVersionId: expectedVersion } : {}),
    documentFilenames: selectedDocuments,
    ...(renderRequest || canReplay || canRefreshPolicy ? { renderRequest: {
      message: text, data_filename: dataFilename, lane, documents: selectedDocuments,
    } } : {}),
    ...(reusePin?.week ? { weeklyReport: { start: reusePin.week.start, version_id: reusePin.version_id,
      metric: bindingForSend, documentVersions, edited: draft !== reusePin.week.question.trim() } } : {}),
  })
  repaint()
  const aiMsg = messages.value[messages.value.length - 1]
  const turn = turnKey(aiMsg, messages.value.length - 1)
  turnStatus.value = storeBag(turnStatus, turn, lane === 'report' ? '正在提交报表请求…' : '正在提交问题…')
  note('')
  cancelPhase.value = 'idle'
  syncActive()

  const signal = beginStream()
  await scrollBottom()

  let receivedResponse = false
  try {
    const response = await authedFetch('/ask', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      signal,
      body: JSON.stringify({
        message: text,
        session_id: activeId.value,
        ...(choiceForSend ? { model_choice: choiceForSend } : {}),
        idempotency_key: `${activeId.value}:${aiMsg.mid}`,
        ...(renderRequest?.documents?.length ? {
          refresh_scoped_answer: true, data_filename: dataFilename, document_filenames: selectedDocuments,
        } : renderRequest ? { regenerate_calculation_id: renderRequest.calculationId, document_filenames: [] }
          : refreshRecord ? { refresh_calculation_id: refreshRecord.calculation_run_id } : {
          data_filename: dataFilename,
          ...(expectedVersion ? { expected_data_version_id: expectedVersion } : {}),
          ...(bindingForSend?.explicit && !bindingForSend.auto ? { metric_definition_id: bindingForSend.definition_id || '' } : {}),
          ...(bindingForSend?.explicit && bindingForSend.definition_id && bindingForSend.expected_sha256
            ? { expected_metric_binding_sha256: bindingForSend.expected_sha256 } : {}),
          document_filenames: selectedDocuments,
          ...(documentVersions ? { expected_document_versions: documentVersions, weekly_data_only: weeklyDataOnly } : {}),
          ...(effectiveOrigin.value?.kind === 'alert' && effectiveOrigin.value.versionId ? {
            alert_id: Number(effectiveOrigin.value.id), alert_version_id: effectiveOrigin.value.versionId,
          } : {}),
        }),
        // R141：这一格就是「发出去真的带着档位」。空串是合法取值（不声明），
        // 与后端 AskRequest.lane 的默认值同一含义，不是漏传。
        lane,
      }),
    })
    receivedResponse = true
    if ([409, 503].includes(response.status)) {
      const detail = (await response.clone().json().catch(() => ({}))).detail
      if (detail?.code === 'model_unavailable') {
        aiMsg.content = detail.message
        aiMsg.terminalState = 'failed'
        if (sessionId === activeId.value && !input.value) input.value = draft || text
        repaint()
        syncActive()
        return
      }
    }
    const routedName = response.headers?.get?.('X-Chat-Model')
    if (routedName) aiMsg.modelRoute = decodeURIComponent(routedName)

    if (reusePin?.week && [403, 404, 409].includes(response.status)) {
      const problem = await response.clone().json().catch(() => ({}))
      if (problem.detail === 'document_version_changed' || (documentVersions && [403, 404].includes(response.status))) {
        aiMsg.content = '本轮未开始。请重新查看制度版本或检查资料权限。'
        aiMsg.weeklyReport = null
        aiMsg.terminalState = 'failed'
        input.value = draft
        reuseDraft.value = documentVersions && Object.keys(documentVersions).length
          ? { ...reusePin, week: { ...reusePin.week, documentVersions: null } } : reusePin
        referenceDocuments.value = []
        reuseStatus.value = aiMsg.content
        note(aiMsg.content, 'warn')
        repaint()
        syncActive()
        return
      }
    }
    if ((reusePin || expectedVersion || bindingForSend?.explicit) && [400, 409].includes(response.status)) {
      const problem = await response.clone().json().catch(() => ({}))
      const detail = problem?.detail
      const code = typeof detail === 'string' ? detail : detail?.code
      const metricRefused = ['metric_context_required', 'metric_binding_invalid', 'metric_binding_changed'].includes(code)
        || (bindingForSend?.expected_sha256 && typeof detail === 'string' && /指标|口径/.test(detail))
      if (code === 'dataset_version_changed' || metricRefused) {
        if (code === 'dataset_version_changed' && (searchVersion || reportVersion) && activeDataFilename.value === dataFilename) {
          chooseDataTable('')
          void loadDataFiles({ force: true })
        }
        const detailMessage = metricRefused && typeof detail?.message === 'string' ? detail.message : detail
        aiMsg.content = metricRefused
          ? `${errorDetail({ status: response.status, detail: detailMessage })} 本轮未开始计算。请重新选择计算规则，或改为按问题直接计算。`
          : '资料在准备问题后又有更新，本轮未开始计算。请核对当前版本和字段，再发起分析。'
        input.value = reusePin?.week ? draft : text
        if (reusePin?.week) {
          aiMsg.weeklyReport = null
          aiMsg.terminalState = 'failed'
          reuseDraft.value = reusePin
          repaint()
        }
        reuseStatus.value = aiMsg.content
        note(aiMsg.content, 'warn')
        syncActive()
        return
      }
    }

    if (response.status === 409) {
      const problem = await response.clone().json().catch(() => ({}))
      if (problem.detail?.code === 'metric_example_ambiguous') {
        aiMsg.content = problem.detail.message
        aiMsg.terminalState = 'failed'
        if (sessionId === activeId.value && dataFilename === activeDataFilename.value && !input.value) {
          input.value = draft
          if (problem.detail.choices?.length && problem.detail.version_id) {
            settingsOpen.value = false
            metricConflict.value = { session: sessionId, filename: dataFilename, version: problem.detail.version_id,
              choices: problem.detail.choices }
          }
        }
        repaint()
        syncActive()
        return
      }
    }

    // 读数在流之前读：响应头随状态行一起到，不必等最后一帧，也就不会被中途中断吃掉。
    readLaneHeaders(turn, aiMsg, response)

    const result = await consumeSseStream(response, aiMsg, {
      signal,
      onStatus: (status) => {
        turnStatus.value = { ...turnStatus.value, [turn]: status }
      },
      onHitl: ({ pending, labels, approvalId }) => {
        // 挂起期间仍可中断，所以先结束 loading 再展示待确认卡。
        rememberPendingAction(sessionId, aiMsg, pending, labels, approvalId)
        endStream(signal)
        announceApprovalUpdate()
      },
      onText: streamTick,
      onBatch: streamTick,
      onSources: (sources) => {
        sourceReads.value = { ...sourceReads.value, [turn]: sources }
      },
      onHeadline: (headline) => {
        // 🔴 键表而不是消息对象：messages 是 shallowRef，往消息对象上塞属性触发不了重渲染
        // ——卡片是首屏那一格，必须当场画出来，不能等下一次整体赋值顺便带出来。
        headlineReads.value = { ...headlineReads.value, [turn]: headline }
      },
      onCache: (cache) => {
        cacheReads.value = { ...cacheReads.value, [turn]: cache }
      },
      onQueued: (queue) => {
        // 回执里只有 request_id：位次与结果必须另读 GET /queue/status/{id}（判据④）。
        aiMsg.queuedReport = lane === 'report'
        cancelPhase.value = 'idle'
        turnStatus.value = storeBag(turnStatus, turn, null)
        repaint()
        watchQueueTurn(turn, queue?.requestId, { freshReport: lane === 'report' })
      },
      onUnknownEvent: (event) => {
        // 界面没认领的后端事件：告警在 lib/sessions.js 打一次，这里再画上屏一次，不静默吞。
        // 同时抄一份进消息对象：那一格会随会话落盘，刷新之后自陈还在（自陈不是控制台日志）。
        const seen = unseenReads.value[turn] || []
        if (seen.includes(event)) return
        unseenReads.value = { ...unseenReads.value, [turn]: [...seen, event] }
        aiMsg.unseenEvents = [...(Array.isArray(aiMsg.unseenEvents) ? aiMsg.unseenEvents : []), event]
      },
    })
    if (bindingForSend?.explicit && metricBinding.value === bindingForSend && result.ok
        && (['answered', 'awaiting_approval', 'queued'].includes(result.state?.terminal)
          || result.stopped === 'hitl' || aiMsg.queue)) {
      metricBinding.value = { ...bindingForSend, explicit: false }
    }

    aiMsg.terminalState = !result.ok || result.state?.terminal === 'failed' ? 'failed' : result.state?.terminal || ''

    if (!result.ok) {
      aiMsg.content = result.error
      if (result.errorCode === 'account_lookup_unavailable') {
        if (activeId.value === sessionId && !input.value) {
          input.value = draft
          reuseDraft.value = reusePin
        }
      } else if (result.stopped === 'http_error' && result.normalized) {
        note('本轮请求未能完成，请查看下方提示。', 'error')
        rejectedReads.value = { ...rejectedReads.value, [turn]: result.normalized }
      }
    } else if (result.state.terminal === 'failed') {
      if (!hasCalculationError(aiMsg)) {
        const text2 = friendlyErrorText(result.state)
        aiMsg.content = aiMsg.content ? `${aiMsg.content}\n${text2}` : text2
        note('这次回答未完成，请查看上方提示。', 'error')
      }
    } else if (result.state.terminal === 'cancelled') {
      if (!aiMsg.content) aiMsg.content = '本次回答已中断。'
      for (const step of aiMsg.steps || []) {
        if (!['completed', 'success', 'rejected'].includes(step.status)) step.status = 'cancelled'
      }
    } else if (result.stopped !== 'hitl' && !aiMsg.content) {
      if (!aiMsg.queue) aiMsg.content = '暂未收到回答内容。'
    }
    // R415：终态帧里服务端报的那一份表，跟在流之后抄 —— 它在最后一帧才到场。
    adoptServerDataRead(turn, aiMsg, result)
    adoptTerminalReads(turn, aiMsg, result)
    settleReportStepFromContent(aiMsg)
    // 已入队的本轮还没有终答，不能拿上次对话的结论填补。
    if (!aiMsg.queue) await reconcileAuthoritativeBody({
      ok: result.ok,
      stopped: result.stopped,
      terminal: result.state && result.state.terminal,
    })
    // 「命中缓存但来源已改版」这句只能真读 GET /documents/{filename}/versions 才说得出。
    // 放在流结束之后而不是 onCache 里：sources 帧在 text 之后到，先查会拿着空清单误报。
    await checkCacheStaleness(turn, aiMsg)
    syncActive()
    await scrollBottom()
  } catch (err) {
    if (err?.name !== 'AbortError' && !signal.aborted) {
      const sameSession = activeId.value === sessionId
      const restoreDraft = sameSession && !receivedResponse && !refreshRecord && !renderRequest
        && lane !== 'report' && !input.value
      if (restoreDraft) {
        input.value = draft
        reuseDraft.value = reusePin
      }
      aiMsg.terminalState = 'failed'
      const message = restoreDraft
        ? '连接中断，问题已保留。重新联网后，请先查看历史确认是否已有结果，再决定是否发送。'
        : '连接中断，暂时无法确认本次处理结果。重新联网后，可在历史对话里查看。'
      aiMsg.content = `[网络错误] ${message}`
      if (sameSession) note(message, 'error')
    }
    syncActive()
  } finally {
    aiMsg.waitingForAnswer = false
    turnStatus.value = storeBag(turnStatus, turn, null)
    endStream(signal)
    persist()
  }
}

function requestCancel() {
  if (cancelPhase.value !== 'idle') return
  cancelPhase.value = 'confirm'
}

async function confirmCancel() {
  if (cancelPhase.value === 'sending') return
  cancelPhase.value = 'sending'
  const sessionId = activeId.value
  const signal = getStreamSignal()
  const target = messages.value.at(-1)
  const isCurrentTurn = () => activeId.value === sessionId && messages.value.at(-1) === target
    && (!getStreamSignal() || getStreamSignal() === signal)
  const awaitingHitl = !!hitl.value
  const executingApproval = awaitingHitl && deciding.value && loading.value

  let cancelled = null
  let ok = false
  let status = 0
  try {
    const response = await authedFetch(`/ask/${sessionId}/cancel`, { method: 'POST' })
    status = response.status
    ok = response.ok
    if (ok) {
      let body = null
      try {
        body = await response.json()
      } catch (_) {
        body = null
      }
      cancelled = body?.cancelled
    }
  } catch (err) {
    if (!isCurrentTurn()) return
    note(`中断请求未能送达：${err.message || err}`, 'error')
  } finally {
    if (isCurrentTurn()) cancelPhase.value = 'idle'
  }
  if (!isCurrentTurn()) return
  if (signal && !getStreamSignal() && !awaitingHitl && target?.terminalState !== 'cancelled') return

  // The approval stream carries the server's terminal decision. Keep it open until it settles.
  if (executingApproval) {
    if (deciding.value && ok && cancelled === true) note('已请求取消，正在等待本次操作结束。', 'info')
    else if (deciding.value && status) note('暂未确认取消结果，请查看本次操作的状态。', 'warn')
    return
  }
  if (ok && cancelled === true) {
    abortStream()
    endStream()
  }

  if (ok && cancelled === true) {
    note('取消请求已登记，界面已停止接收后续内容；已完成的动作不会撤销。', 'info')
    const last = messages.value[messages.value.length - 1]
    if (last?.role === 'assistant') {
      last.terminalState = 'cancelled'
      if (!last.content) last.content = '本次回答已中断，未产出结论。'
      else if (!last.content.startsWith('本次回答已中断')) {
        last.content = '本次回答已中断。以下是停止前收到的内容。\n\n' + last.content
      }
      repaint()
    }
  } else if (ok && cancelled === false) {
    // HTTP 200 只说明请求被受理，不代表真的停掉了什么。
    note('暂未确认停止。如果回答已经完成，结果会保留。如有待确认操作，请打开待办核对。', 'warn')
  } else if (ok) {
    note('服务未返回中断结果，无法确认本轮回答是否已停止产出。', 'warn')
  } else if (status) {
    note(`中断请求未被受理（HTTP ${status}）。`, 'error')
  }

  if (awaitingHitl) {
    // 取消不是拒绝。先读服务端账：本轮已 abandoned 就收卡并恢复输入；
    // 只有账仍为 awaiting 时，才保留卡片让员工明确决定。
    let ledger = ''
    for (let attempt = 0; attempt < 10 && hitl.value; attempt += 1) {
      ledger = await refreshPendingDecision()
      if (activeId.value !== sessionId) return
      if (!hitl.value || ledger !== 'awaiting') break
      await new Promise(resolve => setTimeout(resolve, 200))
      if (activeId.value !== sessionId) return
    }
    if (hitl.value) {
      hitl.value = { ...hitl.value, interrupted: true }
      note(`${streamNote.value} 待确认动作仍保留，请明确选择执行或取消。`, 'warn')
    }
  }
  syncActive()
  persist()
}

async function refreshPendingDecision({ recoverReport = false, fromOtherTab = false, silent = false } = {}) {
  const pending = hitl.value
  const sessionId = activeId.value
  if (!pending) return ''
  try {
    const response = await http.get(`/hitl/decision/${encodeURIComponent(sessionId)}`, {
      params: { approval_id: pending.approvalId },
    })
    if (activeId.value !== sessionId || hitl.value !== pending) return ''
    const status = response.data?.ledger_status || ''
    if (silent && (deciding.value || checkingDecision.value || status === 'awaiting')) return status
    if (fromOtherTab && ['refused', 'failed', 'abandoned', 'resumed'].includes(status)) {
      await reconcileAuthoritativeBody()
      if (activeId.value !== sessionId || hitl.value !== pending || (silent && deciding.value)) return ''
    }
    if (status === 'awaiting') {
      hitl.value = { ...pending, decisionUnknown: false }
      if (pending.decisionUnknown || recoverReport) {
        note('')
        if (reportActivity.value?.sessionId === sessionId && reportActivity.value.phase === 'unknown') {
          dismissReportActivity()
        }
      }
    } else if (status === 'resumed' && recoverReport && reportConfirmation(pending)) {
      if (!fromOtherTab) await reconcileAuthoritativeBody()
      if (activeId.value !== sessionId || hitl.value !== pending) return ''
      const latest = messages.value.at(-1)
      const reportIds = latest?.answer_withheld ? [] : reportDownloadIds(latest?.content)
      if (reportIds.some(id => !pending.existingReportIds?.includes(id))) {
        hitl.value = null
        note('')
        if (reportActivity.value?.sessionId === sessionId && reportActivity.value.phase === 'unknown') {
          dismissReportActivity()
        }
      } else {
        hitl.value = { ...pending, decisionUnknown: true, checkStatus: 'resumed' }
        note('')
      }
    } else if (['refused', 'resumed', 'failed', 'abandoned', 'stale', 'expired', 'absent'].includes(status)) {
      hitl.value = null
      if (status === 'refused') {
        const aiMsg = messages.value[messages.value.length - 1]
        if (aiMsg?.role === 'assistant' && aiMsg.content === '拒绝请求已发送，正在核实决定。') {
          aiMsg.content = '已拒绝该动作。'
        }
        const step = aiMsg?.steps?.find(step => ['export', 'export_report'].includes(step.tool))
        if (step && !['completed', 'success'].includes(step.status)) step.status = 'rejected'
        if (!step && aiMsg?.role === 'assistant' && !aiMsg.answer_withheld && reportConfirmation(pending)) {
          aiMsg.steps = [...(aiMsg.steps || []), { tool: 'export', status: 'rejected' }]
        }
        messages.value = [...messages.value]
        if (aiMsg && exportReceipt(aiMsg)) note('')
        else note(reportConfirmation(pending) ? '已拒绝，本次未导出。' : '已拒绝，这次操作已取消。', 'info')
      } else if (['stale', 'expired', 'absent'].includes(status)) {
        note('这张确认卡已失效。请刷新待办或重新发起任务。', 'warn')
      } else if (status === 'resumed' && (parseCharts(messages.value.at(-1)?.content).length || messages.value.at(-1)?.content?.includes('未生成趋势图'))) {
        note('')
      } else if (status !== 'resumed' || !reportDownloadIds(messages.value.at(-1)?.content).length) {
        note('这次操作已处理，请查看上方的结果。', 'info')
      }
    } else {
      hitl.value = { ...pending, decisionUnknown: true, checkStatus: status }
      if (reportConfirmation(pending)) note('')
    }
    syncActive()
    persist()
    return status
  } catch (_) {
    if (silent || activeId.value !== sessionId || hitl.value !== pending) return ''
    hitl.value = { ...pending, decisionUnknown: true, checkStatus: '' }
    note(reportConfirmation(pending) ? '' : '暂时无法确认操作结果，请稍后再试。', 'warn')
    return ''
  }
}

function reportConfirmation(pending) {
  return Array.isArray(pending.pending) ? pending.pending.some(step => ['export', 'export_report'].includes(step)) : pending.pending?.action === 'export_report'
}

async function approve(approved) {
  const pending = hitl.value
  const sessionId = activeId.value
  if (!pending?.approvalId || deciding.value || checkingDecision.value || pending.decisionUnknown || reportApprovalInProgress(sessionId)) return
  note('')

  const aiMsg = messages.value[messages.value.length - 1]
  if (!aiMsg || aiMsg.role !== 'assistant') {
    loading.value = false
    syncActive()
    return
  }

  submittedScope.value = { session: sessionId, id: pending.approvalId, scope: approvalScope.value }
  deciding.value = true
  loading.value = true
  const isReport = reportConfirmation(pending)
  decisionStage.value = !approved ? '正在提交拒绝决定' : isReport ? '正在提交导出请求' : '正在提交确认'
  const activity = approved && isReport ? beginReportApproval(sessionId) : null
  const beforeApproval = String(aiMsg.content || '')
  let result
  const turn = turnKey(aiMsg, messages.value.length - 1)
  const signal = beginStream()
  let recoveredReport = ''
  let checkedStatus = ''
  async function recoverDecision() {
    endStream(signal)
    if (hitl.value !== pending || activeId.value !== sessionId) return
    if (isReport) hitl.value = { ...pending, existingReportIds: reportDownloadIds(beforeApproval) }
    checkedStatus = await refreshPendingDecision({ recoverReport: isReport })
    if (isReport && checkedStatus === 'resumed' && !hitl.value && activeId.value === sessionId) {
      recoveredReport = messages.value.at(-1)?.content || ''
      result = { ...result, state: { ...result?.state, terminal: 'completed' } }
    }
  }
  try {
    const response = await authedFetch('/approve', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      signal,
      body: JSON.stringify({ session_id: sessionId, approval_id: pending.approvalId, approved }),
    })

    if (activeId.value !== sessionId || hitl.value !== pending) return
    if (response?.ok) decisionStage.value = !approved ? '正在核对拒绝结果' : isReport ? '正在导出报告' : '正在执行'
    // 批准后这一轮的读数是第四态（resumed）：确认门把原始声明落在了门外面，界面照着说。
    readLaneHeaders(turn, aiMsg, response)
    result = await consumeSseStream(response, aiMsg, {
      signal,
      onQueued: () => { decisionStage.value = '已排队，等待处理' },
      onStatus: (status) => {
        turnStatus.value = { ...turnStatus.value, [turn]: status }
      },
      onHitl: ({ pending: nextPending, labels, approvalId }) => {
        rememberPendingAction(sessionId, aiMsg, nextPending, labels, approvalId)
        endStream(signal)
      },
      onText: streamTick,
      onBatch: streamTick,
    })

    if (activeId.value !== sessionId || signal.aborted) return
    const unfinishedReport = isReport && (result.stopped === 'no_body'
      || (result.ok && !result.state.terminal && !result.state.awaitingHitl && result.stopped !== 'hitl'))
    if (unfinishedReport || (!result.ok && (result.status === 409 || (isReport && result.status === 503)))) {
      await recoverDecision()
    } else if (!result.ok) {
      aiMsg.content = aiMsg.content
        ? `${aiMsg.content}\n[请求错误] ${result.error}`
        : `[请求错误] ${result.error}`
      note('未能确认是否受理。' + result.error, 'error')
    } else if (result.state.terminal === 'failed') {
      const failure = friendlyErrorText(result.state, approved ? '待确认动作执行失败' : '拒绝请求后的回答收尾失败')
      aiMsg.content = aiMsg.content ? `${aiMsg.content}\n${failure}` : failure
    } else if (result.state.terminal === 'cancelled') {
        const notice = '本次操作已取消，未执行后续动作；已完成的动作不会撤销。'
        aiMsg.content = /等待你确认|尚未产出回答内容/.test(aiMsg.content || '')
          ? notice : [aiMsg.content, notice].filter(Boolean).join('\n\n')
        for (const step of aiMsg.steps || []) {
          if (!['completed', 'success', 'rejected'].includes(step.status)) step.status = 'cancelled'
        }
    } else if (!aiMsg.content) {
      aiMsg.content = approved ? '已确认，但本轮没有返回内容。' : '拒绝请求已发送，正在核实决定。'
    }
    if (hitl.value === pending) {
      decisionStage.value = '正在核对操作结果'
      checkedStatus = await refreshPendingDecision()
    }
    // R415：批准续跑的那一轮与 /ask 同一格读数（R414 两条腿各一处），同一个抄法。
    adoptServerDataRead(turn, aiMsg, result)
    adoptTerminalReads(turn, aiMsg, result)
    settleReportStepFromContent(aiMsg)
    if (approved && result.state.terminal === 'failed') {
      const approvedSteps = Array.isArray(pending.pending)
        ? pending.pending
        : [{ generate_chart: 'chart', export_report: 'export' }[pending.pending?.action]]
      const failedSteps = (aiMsg.steps || []).filter(step =>
        approvedSteps.includes(step.tool) && !['completed', 'success', 'rejected', 'cancelled'].includes(step.status))
      for (const step of failedSteps) {
        step.status = 'failed'
        step.elapsed = step.elapsed ?? 0
      }
      if (failedSteps.length) {
        messages.value = [...messages.value]
      }
    }
    if (!unfinishedReport) await reconcileAuthoritativeBody({
      ok: result.ok,
      stopped: result.stopped,
      terminal: result.state && result.state.terminal,
    })
    syncActive()
    await scrollBottom()
  } catch (err) {
    if (activeId.value !== sessionId) return
    if (err?.name !== 'AbortError' && !signal.aborted) {
      decisionStage.value = '连接已中断，正在核对进度'
      note('连接已中断，正在核对本次操作的结果。', 'warn')
      await recoverDecision()
    }
    syncActive()
  } finally {
    // 无论走到哪条分支都必须复位，否则界面会永远停在「处理中」。
    endStream(signal)
    const answer = String(recoveredReport || aiMsg.content || '')
    activity?.finish(result, answer.startsWith(beforeApproval) ? answer.slice(beforeApproval.length) : answer)
    if (checkedStatus || result?.ok) announceApprovalUpdate()
    if (activity && ['awaiting', 'refused', 'stale', 'expired', 'absent'].includes(checkedStatus)
        && reportActivity.value?.sessionId === sessionId && reportActivity.value.phase === 'unknown') {
      dismissReportActivity()
    }
    decisionStage.value = ''
    submittedScope.value = null
    deciding.value = false
    cancelPhase.value = 'idle'
    persist()
  }
}

function handleKeydown(e) {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && e.keyCode !== 229) {
    e.preventDefault()
    send()
  }
}

// ==================== R150 · 三张脸：出处 / 缓存 / 排队 ====================
// 后端早就把这些字段吐到线上了（R41 的 sources、R35 的 cached 三枚、R26 的 queued），
// 界面上却一处读取方都没有：sources 被 isCanonicalEvent() 判成 canonical 之后落 default，
// 塞进 state.unknownEvents 就没人读过。这里补的就是读取方。
//
// 分工写死，免得「后端报了但界面没说」这类缺陷有两个可能归属：
//   lib/sessions.js   把帧读成事实（数字与键名）
//   lib/provenance.js 把事实说成人话（几种读法各说什么、哪两句必须分开）
//   本面板            只做取数与挂元素，不当第三套判断

// 每一枚读数的键都是「哪一轮」，见 turnKey()。消息对象上那份只负责落盘与历史复原。
const sourceReads = ref({})   // sources 帧的出处读数
const cacheReads = ref({})    // text 帧上那三枚缓存字段
const headlineReads = ref({})   // answer.headline 的首屏线索卡读数（R48）
const serverDataReads = ref({}) // R415 · 终态帧报回来的用表读数：一枚名字／空串／没这一格（不画）
const terminalReads = ref({}) // R510 · 终态帧那四枚键的读数：只装后端真交回来的键，没交的键整格缺席
const unseenReads = ref({})   // 本轮发出、界面尚未认领的事件名
const queueReads = ref({})    // GET /queue/status/{id} 的最近一次读数
const turnStatus = ref({})    // 当前流的排队或运行提示，按轮显示且不写入历史
const activeTurnStatus = computed(() => {
  const last = messages.value.at(-1)
  if (!loading.value || cancelPhase.value === 'sending' || last?.role !== 'assistant' || last.queue || last.content) return ''
  return turnStatus.value[turnKey(last, messages.value.length - 1)] || ''
})
const queuePieces = ref({})   // R558 · 队列道增量片段：上一发的游标 + 已经画上屏的那一截字
const queueFaults = ref({})   // 排队状态这一次没读回来时的原始错误
const queueStops = ref({})    // 这一轮的轮询被终止性判定叫停：停表之后读数不会自己回来
const queueWaits = ref({})    // R221 · 这一轮盯到点收表：只说「前台不再当场等」，不带失败判定
const rejectedReads = ref({}) // 入队这一步就失败（HTTP 5xx / 4xx）的归一结果
const cacheChecks = ref({})   // 改版核对：缺键=未查 / null=无从核对 / []=没改版 / [{}]=改版了
const queueStats = ref(null)  // GET /queue/stats 的最近一次读数（全局一块，不按轮次分）
// R268 · G06：这一轮「不排了」走到哪一步。phase 空 = 没点过；sending = 请求在飞；
// requested = 后端已登记取消标记（那一格叫 cancel_requested，任务离开队列、等 worker 收尾）；
// failed = 服务端回绝了，error 原样留着，那张脸的正文取的是 errcodes 那一份字典。
const queueCancels = ref({})
let queueCancelNoticeKey = ''

const preview = reactive({
  open: false,
  filename: '',
  kind: 'text',
  text: '',
  blobUrl: '',
  version: '',
  pageNumber: null,
  textLocationNotice: '',
  weeklySession: '',
  rowScope: null,
  error: '',
  loading: false,
  truncated: false,
})

const QUEUE_POLL_MS = 3000
const REPORT_FIRST_POLL_MS = 1000
const REPORT_FAST_WINDOW_MS = 12000
// R221 · 停表名单此前漏了后端真会交出来的第五枚终态：dead（死信）。
// 出处三条，逐条对过源码：
//   app/common/reliable_queue.py:248-251 —— 重试名额用完，或契约判定「重试也不会变」的
//     那一支，直接 rpush(dead_key) 再把状态写成 dead，一个名额都不占；
//   deploy/queue_worker.py:206 —— 只有落到 dead 才往会话历史补那一句；
//   app/api/v1/chat.py:3961 —— 状态既不是 done 也不是 queued 时，这一枚原样交回前端。
// 漏它的代价不是「少一句话」：那一发的计时器永不停，每 3 秒继续打一枪，打到页签关掉
// 为止（R218 读数 frontend_watch_has_no_deadline=true），屏上还停在最后一次读数上装死。
// dead 的脸不在这里另立：读数交给 lib/provenance.js 的 queueFace，它那句
// 「这一轮在后台执行失败，没有产出答案」本来就写着管「failed 与后端给的其它状态」，
// 原因仍走 normalizeError 那一份口径，本面板不当第三套判断，也不新增字典条目。
// R260 · 名单补进 R254 那枚新终态：awaiting_approval。挂起在等人批准的那一轮不再报 done
// （主树 8f89def；契约 docs/api/contract-v1.md 的 Long Task Status 一节），漏它的代价和漏
// dead 那一次一模一样：计时器永不停，每 3 秒打一枪直到看门狗到点，屏上还被换成到点那张
// 「已转后台，稍后可查回」的脸 —— 而那一轮的真实处境是【停在等人拍板，不点它不会自己好】。
// 契约那句话是这一格的判据：这枚状态对轮询是终态、对这一轮不是终态。停表说的是「不会有
// 新读数自己冒出来」，不是「这一轮办完了」：POST /api/v1/approve 还能把它推动，不必重发问题。
// 所以停表那一下必须改口，而且两句话都不许说（既不说失败、也不承诺稍后会好）；措辞住在
// lib/provenance.js 的 queueFace，本面板不当第三套判断，能点的那件东西走既有那一屏。
const QUEUE_SETTLED = ['done', 'cancelled', 'failed', 'expired', 'dead', 'awaiting_approval']

// 看门狗的另一半：前台等待有上限，盯到点就收表，并标注「已转后台，稍后可查回」。
// 到点 = 界面不再当场盯着，【不是】判定这一轮失败。任务此刻在不在跑、跑没跑完，
// 界面读不到，说失败就是假话；而瞬断、超时、5xx 那一族在到点之前一律照常重试，
// r198 乙组与 r202 丙组钉着的反向半条，本单一个字没放宽。
// 300 秒不是拍的：后端一枚任务的最长租约 lease_seconds=300（reliable_queue.py:67），
// 回执保留 result_ttl=1800（同文件 app/common/reliable_queue.py:70）——停表之后「稍后仍然查得回」还是真话。
const QUEUE_WAIT_DEADLINE_MS = 300000
// 由轮询时钟累计等待。浏览器节流或更改系统时间不会让前台提前停止查询。

// 轮询还有另一种停法：后端明确说「这一轮你再也读不回来了」。
// 名单只收终止性判定，出处 app/api/v1/chat.py::_authorize_queue_task 的五枚拒绝出口：
// 401 未登录一枚、404 任务不在队列里一枚、403 越权一枚，加上 R202 补的两枚（载荷读不出
// JSON 与载荷没登记 principal，两枚回的是同一个码）——那一族的回执同样没机会自己变好。
// 错误体是形状 1：detail 就是稳定码名。网络错误、超时与 5xx 一律不在名单里——瞬断不能
// 杀死排队状态的显示，那一族继续按 3 秒重试，脸上说的是「这次没读到」。
// 名单照旧逐格登记 (status, code)，不许退化成只看 status：403 那一段里除了上面点名的两格
// 还有别的判定，语义各是各的，整段放行等于替后端扩大判定。判码只走 lib/errcodes 那一份
// 口径（errorCodeOf），停的那一下说哪句话也只走那一份字典，面板不另立第二套分类。
const QUEUE_POLL_STOPPERS = [
  { status: 404, code: 'resource_not_found' },
  { status: 403, code: 'permission_denied' },
  { status: 403, code: 'authorization_unavailable' },
  { status: 401, code: 'authentication_required' },
]

/** 这一发失败算不算「终止性判定」：算就回那一格，不算回 null（继续轮）。 */
function queuePollStopper(err) {
  const status = Number(err?.response?.status ?? 0)
  if (!status) return null
  const code = errorCodeOf(err)
  return QUEUE_POLL_STOPPERS.find(item => item.status === status && item.code === code) || null
}
let queueWatches = []

/** 这一轮的脸挂在哪个键上：优先消息自带的 mid（随会话落盘），退回「会话 + 序号」。 */
function turnKey(msg, index) {
  if (msg && typeof msg.mid === 'string' && msg.mid) return `m${msg.mid}`
  return `${activeId.value}#${index}`
}

function storeBag(bag, key, value) {
  return { ...bag.value, [key]: value }
}

function readTurn(bag, msg, index) {
  return bag.value[turnKey(msg, index)] || null
}

function laneFaceOf(msg, index) {
  return readTurn(laneReads, msg, index) || msg.lane || null
}

/**
 * 档位读数的人话。四态分开说，一句都不许合并：
 *   explicit     你选的，而且图按它改派了腿；
 *   r42          没人选，系统按题面判的（这一格必须说得出"没人在选"这件事）；
 *   not_routed   这一轮压根没走图（缓存命中/排队），档位没参与路径；
 *   resumed      批准后从挂起点续跑，原始声明没跟着过来。
 * 后两态还要把"你明明选了 X"说回来，否则用户会以为自己的选择被无视是正常现象。
 */
function laneFaceText(read) {
  if (!read || !read.source) return ''
  const named = LANE_NAMES[read.lane] || ''
  const declaredName = LANE_NAMES[read.declared] || ''
  if (read.source === 'explicit') return `处理方式：${named}（手动选择）`
  if (read.source === 'r42') return `处理方式：${named || '系统判断'}（系统自动选择）`
  if (read.source === 'not_routed') {
    return declaredName
      ? `本次已排队或沿用之前的结果，未使用你选择的「${declaredName}」`
      : '本次已排队或沿用之前的结果，未单独选择处理方式。'
  }
  if (read.source === 'resumed') return '确认后已继续处理，使用系统默认设置。'
  return '暂时无法确认处理方式。'
}

/**
 * 出处那张脸。后端这一轮没发 sources 事件时返回 null，界面什么都不画。
 *
 * 这条留白是有意的：「没发出处事件」与「发了、但一条没检索到」是两件事，前者多半是这一轮
 * 压根没走文档检索（数据问答、寒暄），画一张「没有检索到可用文档」的卡等于替后端撒谎。
 */
const contextTurn = computed(() => {
  for (let index = messages.value.length - 1; index >= 0; index -= 1) {
    if (messages.value[index].role === 'assistant') return { msg: messages.value[index], index }
  }
  return null
})
const contextReportIds = computed(() => contextTurn.value?.msg.answer_withheld ? [] : reportDownloadIds(contextTurn.value?.msg.content))
const contextHasReport = computed(() => contextReportIds.value.length > 0)
const stepLabels = new Map([
  ['doc', '检索资料'], ['data', '分析数据'], ['chart', '生成图表'],
  ['export', '导出报告'], ['approval', '制度核查'],
])
function visibleSteps(msg) {
  if (!msg.content?.includes('未生成趋势图') || parseCharts(msg.content).length) return msg.steps
  return msg.steps.map(step => displayStepLabel(step) === '生成图表'
    ? { ...step, status: 'skipped', noChart: true } : step)
}
function displayStepLabel(step) {
  if (step.tool === 'answer_correction') return '核对并更新回答'
  const label = step.label?.trim()
  return label && label !== step.tool ? label : stepLabels.get(step.tool) || '处理任务'
}
// Historical messages can lack step metadata. Match only the service's
// clarification and explanation notices, never a general mention of a formula.
function analysisNotice(msg) {
  const text = (msg?.content || '').trim()
  if (text.startsWith('沿用上次结果，没有重新计算。')) return 'explanation'
  if (/^(请先说明怎样判定异常|请先选择已核实的指标|请说明要计算的字段|未找到这段对话中可核实|未能核对结果与原问题|未执行未经核实的计算|请选择原表，并说明|原任务有多个问题，请说明|请明确要改的字段|请确认要更改的|本次选择的版本与上次统计不同|请说明要对哪个字段计算)/.test(text)) return 'clarification'
  return ''
}
const contextNotice = computed(() => analysisNotice(contextTurn.value?.msg))
const canReportAnswer = computed(() => access.value.canAnalyze && !contextHasReport.value && !contextNotice.value)
const contextHasAnswer = computed(() => {
  if (contextNotice.value === 'clarification') return false
  const msg = contextTurn.value?.msg
  if (parkedText.test(msg?.content || '')) return false
  if (!msg?.content || msg.answer_withheld || contextIncomplete.value || loading.value || hitl.value) return false
  if (calculationFailed.value || contextCalculationStatus.value === 'loading') return false
  if (/^(?:任务已提交，|暂未收到回答内容。)/.test(msg.content)) return false
  if (msg.queue && !['done', 'completed', 'succeeded'].includes(msg.queue.status)) return false
  return true
})
const contextIncomplete = computed(() => {
  const msg = contextTurn.value?.msg
  return !!msg && (['failed', 'cancelled', 'interrupted'].includes(msg.terminalState)
    || (msg.steps || []).some(step => ['failed', 'error', 'rejected', 'cancelled', 'interrupted'].includes(step.status))
    || ['failed', 'cancelled'].includes(msg.queue?.status)
    || /^\[(?:请求错误|网络错误|错误)\]|^本次回答已中断/.test(msg.content || ''))
})
const contextAnalysisTurn = computed(() => {
  const turn = contextTurn.value
  if (!turn) return null
  const question = messages.value.slice(0, turn.index).findLast(msg => msg.role === 'user')
  if (!question?.content?.startsWith('请将以下已完成的分析原文排版导出')) return turn
  for (let index = turn.index - 1; index >= 0; index -= 1) {
    if (messages.value[index].role === 'assistant') return { msg: messages.value[index], index }
  }
  return turn
})
const contextSourceFace = computed(() => contextAnalysisTurn.value ? sourceFaceOf(contextAnalysisTurn.value.msg, contextAnalysisTurn.value.index) : null)
const contextSources = computed(() => contextSourceFace.value?.rows || [])
const { records: contextCalculations, status: contextCalculationStatus } = useCalculationContext(computed(() => ({
  session: activeId.value, request: turnIdOf(contextAnalysisTurn.value?.msg), loading: loading.value,
})))
function hasCalculationError(msg) {
  const content = msg?.content || ''
  return /^\s*(筛选条件无法执行|查询未完成)[：:]/.test(content)
    || /^\s*查询失败：LLM 生成的代码在沙箱中多次执行未通过/.test(content)
}
const calculationFailed = computed(() => {
  const rows = contextCalculations.value
  // Older histories may have only the user-facing failure text, without a request ID.
  if (hasCalculationError(contextAnalysisTurn.value?.msg)) return true
  return rows.length > 0 && rows.every(row => ['failed', 'cancelled', 'rejected'].includes(row.status))
})
const reportSource = computed(() => {
  if (!access.value.canAnalyze || activeReportCard.value || contextAnalysisTurn.value?.index !== contextTurn.value?.index) return null
  const verified = fromCalculation(contextCalculations.value)
  if (!verified) return null
  const scope = contextCalculations.value[0].result.analysis_scope
  const range = scope.period?.match(/^(\d{4}-\d\d-\d\d) 至 (\d{4}-\d\d-\d\d)（([^（）]+)）$/)
  if (!range || scope.sheet !== '单表' || scope.period_kind !== 'requested'
      || !scope.filter?.startsWith('实际筛选：' + scope.period + '；筛选前 ')) return null
  return { filename: verified.form.dataFilename, version: verified.version, metric: verified.form.metric,
    start: range[1], end: range[2], date_column: range[3] }
})
const inspectionSource = computed(() => inspectionDraft && access.value.canManageAlerts
  && contextAnalysisTurn.value?.index === contextTurn.value?.index && !activeReportCard.value
  ? fromCalculation(contextCalculations.value) : null)
async function startInspection() {
  if (!inspectionSource.value || !contextHasAnswer.value) return
  inspectionDraft.value = { ...inspectionSource.value, origin:route.fullPath }
  if (await router.push({name:'insights', query:{from:'answer'}})) inspectionDraft.value = null
}
const refreshableCalculation = computed(() => {
  if (contextCalculations.value.length !== 1) return null
  const [row] = contextCalculations.value
  return row?.status === 'completed' && row.parameters?.operation === 'analyze_data'
    && row.parameters.metric_binding?.sharing === 'authorized'
    && /^统计[1-9][0-9]{3}年(?:[1-9]|1[0-2])月的数据$/.test(row.parameters.query || '')
    && row.result?.analysis_scope?.period_kind === 'requested'
    && row.result.metric_result?.binding && !row.result.metric_result.dimension
    ? row : null
})
function refreshResult() {
  const row = refreshableCalculation.value
  if (row && !loading.value && !hitl.value && !input.value.trim()) {
    return send(row.parameters.filename, row)
  }
}
const replayableRender = computed(() => {
  const msg = contextTurn.value?.msg
  if (!msg?.renderRequest) return null
  if (msg.renderRequest.documents?.length) {
    const [name] = msg.renderRequest.documents
    return msg.content.includes(`依据《${name}》的原文`) ? msg.renderRequest : null
  }
  if (!/\/api\/v1\/artifacts\/[\w-]+\/(?:download|content)/.test(msg.content)) return null
  const rendered = contextCalculations.value.filter(row => row.status === 'completed')
  return rendered.length && rendered.every(row => row.parameters?.operation === 'analyze_data' && !row.parameters?.metric_binding
    && row.parameters?.filename === msg.renderRequest.data_filename
    && row.parameters?.query?.trim() === msg.renderRequest.message.trim())
    ? { ...msg.renderRequest, calculationId: rendered[0].calculation_run_id } : null
})
function regenerateRender() {
  const request = replayableRender.value
  if (request && !loading.value && !hitl.value && !input.value.trim()) {
    return send(request.data_filename, null, request)
  }
}
const showEarlierTurns = ref(false)
const latestQuestionIndex = computed(() => messages.value.findLastIndex(msg => msg.role === 'user'))
const contextOrigin = computed(() => messages.value[latestQuestionIndex.value]?.taskOrigin || effectiveOrigin.value)
function questionText(msg) {
  const content = documentQuestion(msg?.content, [])
  if (content.startsWith('请将以下已完成的分析原文排版导出')) {
    const original = content.match(/分析问题：([\s\S]*?)\n\n(?:实际使用的数据文件|数据文件)：/)
    return original ? `生成本次报告：${original[1]}` : '将已完成的分析导出为报告'
  }
  return content
}
function jumpToAnswerPart(index, part) {
  if (part === 'followup') {
    focusQuestion()
    return
  }
  const row = document.querySelector(`.msg-row[data-turn="${index}"]`)
  const body = row?.querySelector('.msg-content')
  const number = [...(body?.querySelectorAll('b, strong') || [])]
    .find(node => /合计|总计|记录/.test(node.textContent || ''))
  const target = part === 'source'
    ? row?.querySelector('[data-testid="source-card"]') || document.querySelector('[data-testid="analysis-evidence"]')
    : number || body
  if (!target) return
  const behavior = window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth'
  const pane = chatEl.value
  if (pane?.contains(target)) {
    // 只在回答区定位，避免把手机上的标题和输入栏一起卷走。
    const top = pane.scrollTop + target.getBoundingClientRect().top - pane.getBoundingClientRect().top - 12
    pane.scrollTo({ top, behavior })
  } else {
    target.scrollIntoView({ behavior, block: 'nearest' })
  }
}
function hasCalculatedFigure(msg) {
  return /(?:合计|总计|记录数)[：:]|\d+\s*条记录/.test(String(msg?.content || ''))
}
const hasChatEvidence = computed(() => Boolean(messages.value.length || (!analysisTemplate.value &&
  (activeDataFilename.value || referenceDocuments.value.length || contextOrigin.value))))
const reportAwaitingConfirmation = computed(() => {
  if (hitl.value) return true
  const turn = contextTurn.value
  return turn?.msg.queue?.status === 'awaiting_approval'
    && queueFaceOf(turn.msg, turn.index)?.kind === 'parked-approval'
})
const taskStatus = computed(() => {
  if (cancelPhase.value === 'sending') return { label: '正在停止', tone: 'working' }
  if (deciding.value) return { label: '正在处理确认结果', tone: 'working' }
  if (hitl.value?.decisionUnknown) return { label: '待核对操作结果', tone: 'attention' }
  if (reportAwaitingConfirmation.value) return { label: '等待操作确认', tone: 'attention' }
  if (restoredDecisionNotice.value && !loading.value) return { label: restoredDecisionNotice.value, tone: 'attention' }
  if (contextTurn.value?.msg.terminalState === 'cancelled') return { label: '本轮已停止', tone: 'attention' }
  if (contextHasReport.value) return { label: '报告已生成', tone: 'ready' }
  const queue = contextTurn.value?.msg.queue?.status
  if (queue === 'cancelled') return { label: '任务已取消', tone: 'idle' }
  if (['failed', 'expired', 'dead'].includes(queue)) return { label: '任务未完成', tone: 'attention' }
  if (queue === 'queued') return { label: '已排队', tone: 'working' }
  if (queue === 'cancel_requested') return { label: '正在取消', tone: 'working' }
  if (loading.value || queue === 'processing') return { label: '正在处理', tone: 'working' }
  if (contextNotice.value === 'clarification') return { label: '请补充统计条件', tone: 'attention' }
  if (contextNotice.value === 'explanation') return { label: '上次计算说明', tone: 'ready' }
  if (calculationFailed.value) return { label: '计算未完成，请核对筛选条件后重新提问', tone: 'attention' }
  if (metricConflict.value) return { label: '请选择计算规则', tone: 'attention' }
  if (metricBinding.value?.fromChoice && metricBinding.value.explicit && metricBinding.value.definition_id) return { label: '已选规则，请确认后发送', tone: 'ready' }
  if (contextIncomplete.value) return { label: '本轮未完成', tone: 'attention' }
  if (contextCalculationStatus.value === 'loading') return { label: '正在核对处理结果', tone: 'working' }
  if (contextHasAnswer.value) return { label: '回答已就绪', tone: 'ready' }
  return { label: '等待提问', tone: 'idle' }
})
function focusApproval() {
  const target = approvalCard.value?.querySelector('button:not(:disabled)')
  approvalCard.value?.scrollIntoView({ block: 'center' })
  target?.focus({ preventScroll: true })
}
const contextUsedData = computed(() => {
  const files = [...new Set(contextCalculations.value.filter(row => row.status === 'completed')
    .map(row => row.parameters?.filename).filter(Boolean))]
  if (files.length === 1) return files[0]
  const turn = contextAnalysisTurn.value
  if (!turn) return ''
  const filename = readTurn(serverDataReads, turn.msg, turn.index) || turn.msg.serverDataFilename
  return typeof filename === 'string' ? filename : ''
})
const contextScope = computed(() => {
  if (turnIdOf(contextAnalysisTurn.value?.msg)) return {}
  const content = String(contextAnalysisTurn.value?.msg.content || '').replace(/\*\*/g, '')
  const read = label => {
    const values = [...content.matchAll(new RegExp(`^${label}[：:]\\s*([^\\n]+)`, 'gm'))]
      .map(match => match[1].trim())
    return values.length > 1 && new Set(values).size > 1
      ? `涉及多个${label}，请逐题查看分析结果`
      : values[0] || ''
  }
  return { period: read('期间'), filter: read('筛选'), unit: read('单位') }
})
const contextRecordedData = computed(() => {
  const content = String(contextAnalysisTurn.value?.msg.content || '').replace(/\*\*/g, '')
  return content.match(/^文件[：:]\s*[《「]([^》」\n]+)[》」]/m)?.[1] || ''
})
function focusQuestion() {
  document.querySelector('[data-testid="chat-input"]')?.focus()
}
function keepMobileInputVisible() {
  if (!window.matchMedia('(max-width: 760px), (pointer: coarse), (max-height: 420px)').matches) return
  requestAnimationFrame(() => {
    const field = document.activeElement
    if (!field?.matches('[data-testid="chat-input"]')) return
    const viewport = window.visualViewport
    const bottom = viewport ? viewport.offsetTop + viewport.height : window.innerHeight
    const nav = document.querySelector('[data-testid="mobile-bottom-nav"]')
    const limit = nav?.offsetHeight ? Math.min(bottom, nav.getBoundingClientRect().top) : bottom
    const wrapper = field.closest('.analysis-draft .input-wrapper') || field
    if (wrapper.getBoundingClientRect().bottom <= limit - 8) return
    // The draft can scroll inside the chat panel as well as the page.
    const margin = wrapper.style.scrollMarginBottom
    wrapper.style.scrollMarginBottom = Math.max(0, window.innerHeight - limit) + 8 + 'px'
    wrapper.scrollIntoView({ block: 'end', inline: 'nearest', behavior: 'instant' })
    wrapper.style.scrollMarginBottom = margin
  })
}
async function requestContextReport() {
  if (!canReportAnswer.value || loading.value || hitl.value || !contextHasAnswer.value) return
  const turn = contextTurn.value
  const question = messages.value.slice(0, turn.index).findLast(msg => msg.role === 'user')?.content || ''
  const filename = contextUsedData.value
  const draft = input.value
  const lane = selectedLane.value
  const selectedData = activeDataFilename.value
  const selectedMetric = metricBinding.value
  const selectedDocuments = [...referenceDocuments.value]
  referenceDocuments.value = [...(turn.msg.documentFilenames || referenceDocuments.value)]
  const week = turn.msg.weeklyReport
  const weeklyData = week && !week.edited && filename && !referenceDocuments.value.length
  input.value = weeklyData ? `${question}\n导出一份 PDF，标题是「经营周报 ${week.start}」，不生成图表。` : [
    '请将以下已完成的分析原文排版导出为 PDF 报告。仅使用提供的分析内容，保留原有计算结果、范围、引用和限制；不要重新分析数据、查询其他文档或添加未提供的业务结论。',
    ...(week ? [`标题是「经营周报 ${week.start}」`] : []),
    `分析问题：${question}`,
    filename ? `实际使用的数据文件：${filename}` : '数据文件：以分析原文记载为准；未记载的资料不要补写。',
    '分析原文开始：', turn.msg.content, '分析原文结束。',
  ].join('\n\n')
  if (week && filename) {
    reuseDraft.value = { filename, session_id: activeId.value, version_id: week.version_id, documentVersions: week.documentVersions }
    metricBinding.value = week.metric ? { ...week.metric, explicit: true } : null
  }
  chooseLane('report')
  try {
    await nextTick()
    await send(filename)
  } finally {
    input.value = draft
    chooseLane(lane)
    activeDataFilename.value = selectedData
    if (week && filename) metricBinding.value = selectedMetric
    referenceDocuments.value = selectedDocuments
    syncActive()
  }
}

const feedbackReceipts = ref({})
const feedbackError = ref(false)
let feedbackRead = 0
async function loadFeedback(turn = '') {
  const id = activeId.value
  const serial = ++feedbackRead
  if (!id) return
  if (turn) feedbackReceipts.value[turn] = { state: 'pending' }
  try {
    const { data } = await http.get('/feedback/answers', { params: { session_id: id } })
    if (id !== activeId.value || serial !== feedbackRead) return
    feedbackReceipts.value = Object.fromEntries(data.items.map(item => [item.turn_id, item]))
    feedbackError.value = false
  } catch {
    if (id === activeId.value && serial === feedbackRead) {
      feedbackReceipts.value = {}
      feedbackError.value = true
    }
  }
}
watch(activeId, () => {
  ++feedbackRead
  feedbackReceipts.value = {}
  feedbackError.value = false
})
watch(() => [activeId.value, !loading.value && messages.value.some((m, i) =>
  turnIdOf(m) && sourceFaceOf(m, i)?.kind === 'visible')], ([id, ready], previous) => {
  if (id && ready && (previous?.[0] !== id || !previous?.[1])) loadFeedback()
}, { immediate: true, flush: 'post' })
onActivated(() => { if (Object.keys(feedbackReceipts.value).length) loadFeedback() })
function sourceFaceOf(msg, index) {
  if (msg.answer_withheld) return null
  const face = sourcesFace(readTurn(sourceReads, msg, index) || msg.sources,
    { answerFailed: msg.terminalState === 'failed', answer: msg.content })
  if (face?.kind === 'none' && (hasCalculationError(msg) || analysisNotice(msg))) return null
  const filename = readTurn(serverDataReads, msg, index) || msg.serverDataFilename
  if (face?.kind === 'none' && typeof filename === 'string' && filename) {
    return { ...face, headline: '本轮依据数据表', reason: `统计来自「${filename}」，可到“资料中心”的“经营数据”页面核对原始内容。` }
  }
  if (face?.kind === 'none' && parseCharts(msg.content).length) {
    return { ...face, headline: '本轮图表没有文档引用', reason: '图表已附在回答中，可打开核对，也可到“成果”查看和下载。' }
  }
  if (face?.kind === 'none' && msg.terminalState !== 'failed') {
    const question = messages.value[index - 1]
    if (question?.role === 'user' && /(?:不需要|不要|无需|不必|不用)(?:再)?引用(?:企业|公司|相关)?(?:制度|政策|规定|文档|资料)(?=[，。！？；、\s]|$)/.test(question.content)) {
      return { ...face, headline: '本轮未引用文档', reason: '以上回答仅供参考，不能作为公司制度依据。' }
    }
  }
  return face
}

/**
 * 首屏那张卡的读数（R48 路线甲）。本轮没收到 answer.headline 就返回 null，整条不渲染——
 * 「没发卡」（无来源／无权限那一支）与「发了卡但正文没补齐」是两张脸，后者由组件里的
 * unfilled 承担，这里不替它说话。消息对象上那一份只负责随会话落盘与历史复原。
 */
function headlineOf(msg, index) {
  if (msg.answer_withheld) return null
  return readTurn(headlineReads, msg, index) || msg.headline || null
}

function showTableDetails(msg, index) {
  // 有选表或用表记录时仍分开显示两者。纯文档问答不提示用户去找一张未指定的表。
  if (msg.dataFilename || msg.serverDataFilename || readTurn(serverDataReads, msg, index)) return true
  const sources = readTurn(sourceReads, msg, index) || msg.sources
  return laneFaceOf(msg, index)?.lane !== 'qa' || !sources?.rows?.length
}

// 找回的历史消息可能只有正文和引用。引用有独立入口，不据此显示空的详情。
function hasProcessingDetails(msg, index) {
  return Boolean(
    cacheFaceOf(msg, index) || (showTableDetails(msg, index) && (dataTableOf(msg) || serverDataOf(msg, index))) ||
    terminalSessionFace(msg, index) || terminalWorkerFace(msg, index) ||
    terminalElapsedFace(msg, index) || terminalAnswerFace(msg, index) ||
    (!msg.queue && laneFaceText(laneFaceOf(msg, index))) || unseenOf(msg, index).length
  )
}

function cacheFaceOf(msg, index) {
  // 读数的来源只有 text 帧那三枚字段；一枚都没有就把这一轮读成「实时算」（证据写在句子里）。
  const read = readTurn(cacheReads, msg, index) || msg.cache || null
  return cacheFace(read, cacheChecks.value[turnKey(msg, index)])
}

/**
 * 轮询被终止性判定叫停那一轮的脸。
 *
 * 为什么不复用 queuePollFailedFace：它句尾写着「界面每 3 秒再读一次状态」，表都停了
 * 还这么说就是假话。为什么要在面板里写这一句：「自己还在不在轮」只有面板知道，
 * lib/provenance.js 只把读数说成人话，它读不到这张表。措辞仍走同一份字典——正文取
 * normalizeError(err).message，码名小字走 errorCodeLabel()，本函数只补一句「不再查询」。
 */
function queuePollStoppedFace(error) {
  const result = normalizeError(error)
  return {
    kind: 'unreadable-stopped',
    headline: '无法获取任务进度，已停止自动查询',
    detail: `${result.message}请先核对原对话或成果中心，再决定是否重新提问。`,
    codeLabel: errorCodeLabel(result),
    tone: 'warn',
    retryable: result.retryable,
    ahead: null,
  }
}

/**
 * 前台盯到点收表那一轮的脸（R221 判据②）。
 *
 * 与上面那张停表脸的分别，就是这一单的语义红线：终止性判定说的是「这一轮你再也读不
 * 回来了」（后端已经判死），到点说的只是「界面不再当场盯着」。所以这张脸
 * 不许出现「失败／没有产出答案」那类判定，不许借 queueFace 继续画「前面还有 N 人」
 * （表停了还在报位次就是假话），也不许留「每 3 秒再读一次」那句。
 * 「稍后可查回」同样不是安慰话：面板重新挂载时 restoreQueuedTurns() 会替没有正文的
 * 轮次重新盯上，而回执在服务器还要留 1800 秒，比这一轮盯的时间长。
 * 字段形状照上面两张脸那一份，不另起一套；codeLabel 留空是诚实的——到点这件事没有
 * 错误码可归，硬凑一枚就是自造第二套口径。
 */
function queuePollWaitFace() {
  return {
    kind: 'waited-background',
    headline: '任务仍在后台处理',
    detail: '可以先离开，稍后回到这条对话查看结果。刷新页面会重新查询进度。',
    codeLabel: '',
    tone: 'info',
    retryable: false,
    ahead: null,
  }
}

/**
 * 「不排了」那枚按钮的唯一置真处（R268 · G06）。
 *
 * 只给那两枚【还没落定】的脸：排队中 / 正在跑。落定那一族（跑完 / 已取消 / 失败 / 过期 / 死信）、
 * 挂起等人拍板那一格、以及本面板自己画的「读不到 / 停表 / 到点」那三张脸一律不给 ——
 * 对着不会再动的东西说「不排了」是假控件，对着「状态读不回来」那一轮说「不排了」更是把两条腿
 * 混成一条腿（那条腿是输入框旁边的「中断本次回答」，走的是会话取消，不在这枚按钮的份内）。
 * 取消在飞时按钮转忙（原语的 loading），上一次没办成时它自己换文案，不另立第二枚控件。
 */
const QUEUE_CANCELLABLE_KINDS = ['queued', 'processing']

function withCancelHandle(face, cancel) {
  if (!face) return null
  if (cancel && cancel.phase === 'failed') return { ...face, cancellable: true, cancelRetry: true }
  if (!QUEUE_CANCELLABLE_KINDS.includes(face.kind)) return face
  const next = { ...face, cancellable: true }
  if (cancel && cancel.phase === 'sending') next.cancelling = true
  return next
}

/**
 * 取消已登记、但这一轮还没落定（后端那一格叫 cancel_requested：标记写下去了，握着任务的 worker
 * 下一次检查时判死）。契约那句判据是：从这里起它只会落「已取消」，永远不会变成「跑完」，所以两头
 * 都不许站——借 queueFace 最后那格兜底就说成「后台执行失败」（人刚按了中断，界面反过来说系统坏了，
 * 正是改前那一版的假话），提前说「已取消」又是替后端宣布还没发生的事。
 * 🔴 R293 · 一件事全站一种说法：措辞的唯一出处是 lib/provenance.js:386，面板这一格不再另存一份。
 */
function queueCancelPendingFace() {
  // 面板这一层只决定「哪一枚状态该取哪张脸」，一句话都不在这里写：传进去的是后端那一枚状态名，
  // 不是面板自造的词，也不复制它的任何一句措辞。codeLabel 一并交给 lib —— 那张脸本来没有这一格，
  // 而 QueueFace.vue 只画 headline / detail / tone / ahead 与三枚按钮，没有第四处会读它。
  // 这份注释此前写着「codeLabel 留空：登记这件事没有错误码可归」；那句话如今由 lib 那张脸自己负责
  // ——它没给这一格就是没有，硬留一枚空串只是把第二事实源换个地方继续摆着。
  // 为什么两条腿必须走到同一张脸：员工当场按下中断走的是这里（queueFaceOf :1311），刷新或换回这
  // 条会话走的是 :1317 那份落盘读数 —— R293 补上写点之后两条腿读到的是同一枚 status，措辞只要还
  // 有一份留在面板里，屏幕就会因「有没有刷新过」而改口。函数名保留：r268 :387 拿它取这一格的脸。
  return queueFace({ status: 'cancel_requested' })
}

/**
 * 判据①要的是「读服务端错误码并用人话说出来」。这一句取的是 errcodes 那一份字典里【该码】的
 * 那一句（唯一真相源，面板不另编一套判定，也不自造第二张表）。为什么还要过这一道：
 * lib/errcodes.js:415-421 的 fromEnvelope 把后端 envelope 里那行 message 顶在字典句之前，
 * 而 POST /queue/{id}/cancel 的 503 那一格回的是给开发者看的英文正文
 * （app/api/v1/chat.py:4388 带的是 str(QueueConnectionError)），照原样念给员工听就不是人话。
 * 码认不进枚举时退回 normalizeError 自己的兜底句，一句都不硬编。
 * 🔴 本函数只改【面板取句的那一格】，字典一行未动（lib/errcodes.js 归块 G）；那一条政策差异
 * 已写进交回的转出项。
 */
function dictionarySentence(result) {
  const code = errorCodeOf(result)
  const entry = code && Object.prototype.hasOwnProperty.call(ERROR_CODES, code) ? ERROR_CODES[code] : null
  return entry ? entry.message : result.message
}

/**
 * 取消没办成：原因那一句取服务端那一格的码（normalizeError 那一份字典），面板不另编。
 * 「暂时无法确认任务是否已取消」是这一格才有的事实，字典里没有第二份会替它说；两句话各说各的，
 * 合成一句就变成「不知道哪儿坏了」那一类敷衍。retryable 写死 true 是有意与字典脱钩：
 * 这一层的重试对象是「取消」这个动作本身，不是那一轮问答。
 */
function queueCancelFailedFace(error) {
  const result = normalizeError(error)
  return {
    kind: 'cancel-failed',
    headline: '这一轮没能取消',
    detail: `${dictionarySentence(result)}系统会继续查询进度，请先核对任务状态。`,
    codeLabel: errorCodeLabel(result),
    tone: 'warn',
    retryable: true,
    ahead: null,
  }
}

function queueFaceOf(msg, index) {
  const key = turnKey(msg, index)
  if (rejectedReads.value[key]) return queueRejectedFace(rejectedReads.value[key])
  // 停表优先于一切读数：这一轮此前只要读到过一次 queued，不特别处理就会永远画着
  // 「前面还有 N 人」——那是本单病灶的屏幕半，另一半是每 3 秒一笔被拒的台账。
  if (queueStops.value[key]) return queuePollStoppedFace(queueStops.value[key])
  // R221 · 到点收表同样优先于读数：不拦这一格，这一轮会永远停在最后一次读到的
  // 「前面还有 N 人」——那正是本单要治的永久 spinner。迟到的读数把正文补回来之后
  // 这一张脸就不必再说了，所以让位给正文。
  if (queueWaits.value[key] && !msg.content) return queuePollWaitFace()
  const cancel = queueCancels.value[key] || null
  const read = queueReads.value[key] || null
  let face
  if (cancel && cancel.phase === 'failed') {
    face = queueCancelFailedFace(cancel.error)
  } else if (read && !QUEUE_SETTLED.includes(read.status)
    && (read.status === 'cancel_requested' || (cancel && cancel.phase === 'requested'))) {
    face = queueCancelPendingFace()
  } else if (queueFaults.value[key] && (!read || !QUEUE_SETTLED.includes(read.status))) {
    face = queuePollFailedFace(queueFaults.value[key])
  } else if (!read) {
    // 只收到 queued 回执、状态还没读回来：说「已排上队、位次未读到」，不补 0 也不猜人数。
    // R268 把这半句改成读回执自己那枚状态（原来写死 queued）：取消落定之后这一轮重新挂载时
    // 读数表是空的，写死就把它画回「排队中」——那是判据①点名的第二种假话。
    face = msg.queue ? queueFace(msg.queue) : null
  } else {
    face = queueFace(read)
  }
  return withCancelHandle(face, cancel)
}

function queueStatsOf() {
  return queueStatsFace(queueStats.value)
}

function unseenOf(msg, index) {
  const live = readTurn(unseenReads, msg, index)
  const stored = Array.isArray(msg.unseenEvents) ? msg.unseenEvents : []
  const arrived = Array.isArray(live) ? live : []
  return [...new Set([...stored, ...arrived])]
}

/**
 * R558 · 队列道「屏上要有脸」：正在跑的这一轮，把增量片段当**草稿**画上屏。
 *
 * 它是草稿不是终答：`msg.pieceDraft` 记着这件事，终态到货时 `applyQueuedAnswer` 整段替换
 * 而不是接着加——这一轮屏上最终只有一条答案，判据③ 那把尺子量的就是这件事。走的是
 * `msg.content` 本来那一条渲染腿：零新组件、零新 CSS、零新增裸色值。
 */
function applyQueuedPiece(key, text) {
  const index = messages.value.findIndex((msg, at) => turnKey(msg, at) === key)
  if (index < 0) return
  const msg = messages.value[index]
  if (msg.role !== 'assistant' || msg.pieceSettled || msg.queuedReport) return
  msg.content = text
  msg.pieceDraft = true
  syncActive()
}

/** 排队答案补回这条回答：这一轮界面没有实时流，正文只来自状态读数里的 result。 */
function applyQueuedAnswer(key, answer) {
  const index = messages.value.findIndex((msg, at) => turnKey(msg, at) === key)
  if (index < 0) return
  const msg = messages.value[index]
  // R558：草稿可以被终答整段替换（`pieceDraft` 为真时那一格本来就不是「已经有答案」）；
  // 其余情形维持原口径——已经有正文就不许多写一条，这正是「每轮一条答案」的屏侧那半。
  if (msg.content && !msg.pieceDraft) return
  msg.content = answer
  msg.pieceDraft = false
  msg.pieceSettled = true
  repaint()
  syncActive()
}

/**
 * R519 · 队列道那一格的屏侧读者：`GET /queue/status/{id}` 的终态读数里有 `data_filename` 才抄。
 *
 * 上面那一支（同步道与批准续跑）读的是 SSE 终态帧，抄法叫 adoptServerDataRead；排队那一轮在
 * `queued` 回执之后就离开了那条流，服务端「这一轮真算的是哪份文件」改由这扇轮询面交回来
 * （app/api/v1/chat.py::queue_terminal_readout：载荷里有那一格才照说，没有就整格缺席）。落点与
 * serverDataOf 读的是同一格，所以那一句不必认腿。
 * 🔴 三态照旧，但队列这扇面只到场两态：报名字（读到非空字符串）与不画（整格缺席——R504 之前的
 * 旧行、那一轮零枚或多枚，后端都不落这一枚键）。「说不准」在这里没有对应物：`terminal_data_filename`
 * 交空串时挂载件就整格不落键，投影件又只搬非空的那一枚，所以本件收到空串同样不写 —— 写出去就是把
 * 「后端没说话」说成「后端说了说不清」。上面那枚 `read` 刻意没多带这一格：它是排队脸的输入，
 * 键集不该被本单扩宽。也不拿 msg.dataFilename（发依据）顶它。非空才抄、先到者胜，与 lib/sessions.js
 * `done` 那一支同一条优先级：两枚同源，后到的不许给先到的改口。
 */
function adoptQueueDataRead(key, readout) {
  const read = typeof readout?.data_filename === 'string' ? readout.data_filename : ''
  if (!read) return
  const index = messages.value.findIndex((msg, at) => turnKey(msg, at) === key)
  if (index < 0) return
  const msg = messages.value[index]
  if (serverDataReads.value[key] || msg.serverDataFilename) return
  serverDataReads.value = storeBag(serverDataReads, key, read)
  msg.serverDataFilename = read
  syncActive()
}

function watchQueueTurn(key, requestId, { freshReport = false } = {}) {
  if (!requestId) return
  const watching = queueWatches.find(item => item.key === key)
  if (watching) { void watching.tick({ elapsedMs: 0 }); return }
  const entry = { key, timer: 0, elapsedMs: 0, inFlight: false, fast: freshReport }
  // 重新盯上 = 又一轮前台等待：上一轮到点的痕要清掉，否则那张脸会盖住新读数。
  queueWaits.value = storeBag(queueWaits, key, null)
  const stop = () => {
    clearInterval(entry.timer)
    queueWatches = queueWatches.filter(item => item !== entry)
  }
  /** 判据②：到点只收表，这一轮的成败一个字都不改判——读不到就是读不到，不替后端宣布失败。 */
  const stopAtDeadline = () => {
    queueWaits.value = storeBag(queueWaits, key, true)
    stop()
  }
  const tick = async ({ elapsedMs = QUEUE_POLL_MS, readStats = true } = {}) => {
    entry.elapsedMs += elapsedMs
    if (entry.elapsedMs >= QUEUE_WAIT_DEADLINE_MS) {
      stopAtDeadline()
      return
    }
    if (entry.inFlight) return
    entry.inFlight = true
    try {
      // R558 · 甲案投递面：轮询带上上一发交回的游标，读回的 text 就是新长出来的那一截字。
      const pieceSeen = queuePieces.value[key] || null
      const pieceCursor = pieceSeen && Number.isFinite(Number(pieceSeen.cursor))
        ? Number(pieceSeen.cursor)
        : 0
      const status = await http.get(
        `/queue/status/${encodeURIComponent(requestId)}?since=${pieceCursor}`
      )
      if (!queueWatches.includes(entry)) return
      const piece = status.data?.stream_pieces || null
      const attempt = Number(status.data?.failure?.attempts || 0)
      if (pieceSeen && pieceSeen.attempt !== attempt) {
        queuePieces.value = storeBag(queuePieces, key, { cursor: 0, text: '', attempt })
        applyQueuedPiece(key, '')
        return
      }
      if (piece && typeof piece.text === 'string' && piece.text) {
        const merged = (pieceSeen ? pieceSeen.text : '') + piece.text
        queuePieces.value = storeBag(queuePieces, key, {
          cursor: Number.isFinite(Number(piece.cursor)) ? Number(piece.cursor) : pieceCursor,
          text: merged,
          attempt,
          truncated: Number(piece.truncated) > 0,
        })
        // 报告在批准前的片段可能只是任务分派说明，等待正式结果。
        applyQueuedPiece(key, merged)
      }
      const read = {
        status: typeof status.data?.status === 'string' ? status.data.status : '',
        position: Number.isFinite(Number(status.data?.position)) ? Number(status.data.position) : null,
        failure: status.data?.failure || null,
        result: typeof status.data?.result === 'string' ? status.data.result : '',
        // R254 交回的可批准把手：后端只在 done / awaiting_approval 两枚状态下给这一格，
        // 挂起那一轮的 result 恒为 null（契约：notice 是说明，不是正文）。这里只做
        // 「读到才带下来」，一律不解读 —— 说什么、给不给入口，都在 lib/provenance.js。
        approval: status.data?.approval && typeof status.data.approval === 'object' ? status.data.approval : null,
      }
      queueReads.value = storeBag(queueReads, key, read)
      if (QUEUE_SETTLED.includes(read.status) || read.status === 'cancel_requested') {
        queueCancels.value = storeBag(queueCancels, key, null)
        if (queueCancelNoticeKey === key && streamNote.value === '取消请求结果尚未确认，正在查询任务状态。') {
          note('')
          queueCancelNoticeKey = ''
        }
      }
      const turn = messages.value.find((msg, at) => turnKey(msg, at) === key)
      if (turn?.queue && turn.queue.status !== read.status) {
        turn.queue = { ...turn.queue, status: read.status }
        if (turn.pieceDraft && QUEUE_SETTLED.includes(read.status) && !read.result) {
          turn.content = ''
          turn.pieceDraft = false
        }
        repaint()
        syncActive()
      }
      queueFaults.value = storeBag(queueFaults, key, null)
      if (read.status === 'done' && read.result) applyQueuedAnswer(key, read.result)
      // R519：队列道那一格同样只在后端真交回来时才抄，缺席与空串一个字都不写。
      adoptQueueDataRead(key, status.data)
      if (QUEUE_SETTLED.includes(read.status)) stop()
    } catch (err) {
      if (!queueWatches.includes(entry)) return
      queueFaults.value = storeBag(queueFaults, key, err)
      if (queuePollStopper(err)) {
        // 终止性判定：继续打只会把同一句拒绝反复写进后端台账（一枚失效页签约 1200 笔/小时），
        // 屏上也不会因此多出一个字。收表，并把原因画成人话（见 queuePollStoppedFace）。
        queueStops.value = storeBag(queueStops, key, err)
        stop()
      } else if (entry.fast) {
        startRegularPolling()
      }
    } finally {
      entry.inFlight = false
    }
    if (!readStats) return
    try {
      const stats = await http.get('/queue/stats')
      queueStats.value = stats.data || null
    } catch (_) {
      // 全局等待人数读不到就不说这一行，不影响这一轮的位次与状态。
      queueStats.value = null
    }
  }
  const startRegularPolling = () => {
    clearInterval(entry.timer)
    entry.fast = false
    entry.timer = setInterval(tick, QUEUE_POLL_MS)
  }
  entry.tick = tick
  queueWatches.push(entry)
  if (freshReport) {
    entry.timer = setInterval(() => {
      const elapsed = entry.elapsedMs + REPORT_FIRST_POLL_MS
      if (elapsed >= REPORT_FAST_WINDOW_MS) startRegularPolling()
      void tick({ elapsedMs: REPORT_FIRST_POLL_MS, readStats: elapsed % QUEUE_POLL_MS === 0 })
    }, REPORT_FIRST_POLL_MS)
  } else {
    startRegularPolling()
  }
  void tick({ elapsedMs: 0 })
}

/**
 * 只停【这一轮】的表（R268 · G06）：取消落定之后这一轮不会再有新读数，继续打就是每 3 秒一笔
 * 没人看的请求。别的轮次各盯各的，一概不动 —— 那是按轮记账的本意。
 */
function stopQueueWatch(key) {
  queueWatches.filter(entry => entry.key === key).forEach(entry => clearInterval(entry.timer))
  queueWatches = queueWatches.filter(entry => entry.key !== key)
}

// 面板常驻 v-show，卸载不是常态；但真卸载时必须停表：排队轮询会在别人不看的界面上一直打接口。
function stopQueueWatches() {
  queueWatches.forEach(entry => clearInterval(entry.timer))
  queueWatches = []
}

/** 刷新或切回来接着盯：queued 那一轮的答案在 Redis 回执过期前仍然读得到，读数过期就画过期。 */
function restoreQueuedTurns({ refresh = false } = {}) {
  messages.value.forEach((msg, index) => {
    if (msg?.role !== 'assistant' || !msg.queue?.requestId) return
    // 旧版本会把排队提示写进正文。恢复这类记录时仍需读取实际结果。
    if (msg.content === '任务已提交，进度见下方提示。') msg.content = ''
    if (!refresh && msg.content && !msg.pieceDraft) return
    if (refresh && ['done', 'cancelled', 'failed', 'expired', 'dead'].includes(msg.queue.status)) return
    watchQueueTurn(turnKey(msg, index), msg.queue.requestId)
  })
}

/** GET /queue/{id}/cancel 的回执只有一枚真话可说：cancelled 为 true 且后端此刻读到的那一格状态。
 *  后端在 404 / 403 / 503 那几格回的是错误（见下面 catch 那一段），200 时回的就是这三枚键。 */
function cancelReceiptOf(response) {
  const body = response?.data && typeof response.data === 'object' ? response.data : null
  if (!body) return { receipt: false, cancelled: false, status: '' }
  return {
    receipt: true,
    cancelled: body.cancelled === true,
    status: typeof body.status === 'string' ? body.status : '',
  }
}

/**
 * 「不排了」唯一的落点：POST /queue/{request_id}/cancel。
 *
 * 三条判据各管一段：
 * ① 走的就是排队那条腿 —— 与输入框旁边那枚「中断本次回答」（/ask/{session_id}/cancel）不是
 *   同一条腿，一枚管还没开始跑的、一枚管正在往屏上显示的，两枚各说各的，这里不借那一枚。
 * ② 说出口必须是事实：后端回 cancelled + status，界面照那两枚说。status 是 cancelled 才算
 *   「已取消」；是 cancel_requested（任务已经离开待发队列、等 worker 收尾）只能说「已登记」。
 *   HTTP 200 但回执里没有那枚 true —— 界面闭嘴说「服务没回结果」，不脑补成成功。
 * ③ 失败必须读服务端错误码并用人话说出来：正文走 normalizeError 那一份字典（404 那一格说的是
 *   要找的内容不存在、403 那一格说的是权限、503 那一格说的是队列服务连不上），面板不自造
 *   第二套判定，也不把三格并成一句「取消失败」。
 * request_id 只从这一轮的 queued 回执里取（lib/sessions.js 的 queueFromFrame），没有就点不动。
 */
async function cancelQueuedTurn(msg, index) {
  const key = turnKey(msg, index)
  const requestId = typeof msg?.queue?.requestId === 'string' ? msg.queue.requestId : ''
  if (!requestId) return
  if (queueCancels.value[key]?.phase === 'sending') return
  queueCancels.value = storeBag(queueCancels, key, { phase: 'sending' })
  let response = null
  let failure = null
  try {
    response = await http.post(`/queue/${encodeURIComponent(requestId)}/cancel`)
  } catch (err) {
    failure = err
  }
  if (failure) {
    queueCancels.value = storeBag(queueCancels, key, { phase: 'failed', error: failure })
    queueCancelNoticeKey = failure.response?.status ? '' : key
    const result = normalizeError(failure)
    note(failure.response?.status ? `这一轮没能取消：${dictionarySentence(result)}`
      : '取消请求结果尚未确认，正在查询任务状态。', failure.response?.status ? 'error' : 'warn')
    watchQueueTurn(key, requestId)
    return
  }
  const receipt = cancelReceiptOf(response)
  if (!receipt.receipt || !receipt.cancelled) {
    // 后端把 cancelled 说成 false 的那种落点（契约：那一枚只报「这一格有没有真东西被取消掉」）
    // 与回执形状读不到是同一件事：界面没有证据，就不许宣布取消成功。
    queueCancels.value = storeBag(queueCancels, key, { phase: 'unreadable' })
    note('取消请求已经发出，但服务没有回「已取消」，界面不替它宣布结果。', 'warn')
    return
  }
  if (receipt.status === 'cancelled') {
    stopQueueWatch(key)
    queueWaits.value = storeBag(queueWaits, key, null)
    queueReads.value = storeBag(queueReads, key, {
      status: 'cancelled', position: null, failure: null, result: '', approval: null,
    })
    // 消息对象上那一份管落盘与重挂载：没有它，刷新一次这一轮又会画回「排队中」。
    if (msg) msg.queue = { ...(msg.queue || {}), requestId, status: 'cancelled' }
    queueCancels.value = storeBag(queueCancels, key, null)
    note('这一轮排队任务已取消，界面不再读它的状态。', 'info')
    syncActive()
    persist()
    return
  }
  // 落定之前那一格（cancel_requested）：把后端给的状态原样收进读数表，表继续开着。
  if (receipt.status) {
    queueReads.value = storeBag(queueReads, key, {
      status: receipt.status, position: null, failure: null, result: '', approval: null,
    })
    // 🔴 R293 · 上面那一格只活过一次浏览：刷新或换回这条会话时 queueReads 是空的，屏上说话的是
    // 消息对象上那一份。它此前只有 cancelled 那一支才写，于是这一格落不进盘：重新挂载时
    // restoreQueuedTurns 还没长出活读数，:1310 那条守卫的前置条件 read && 整条跳过，:1317 就把
    // 落盘那一格原样交给 queueFace，画回「排队中」。形状照 cancelled 那一支逐字同构，差别只有一处
    // ——这里落的是后端给的【非终态】。落盘不等于当终态画：表继续开着（不调 stopQueueWatch），
    // 不给重试钮（kind 不在 QUEUE_CANCELLABLE_KINDS），也不宣布「已取消」，那三件事由 lib 那张脸管。
    if (msg) {
      msg.queue = { ...(msg.queue || {}), requestId, status: receipt.status }
      // 只补盘，不调 syncActive：还没落定的一轮不该顺手把这条会话的 updatedAt 顶到侧栏最前，
      // 那是「已取消」那一支才有的动作。send() 起这一轮时已经 syncActive 过，会话登记在案。
      persist()
    }
  }
  queueCancels.value = storeBag(queueCancels, key, { phase: 'requested' })
  note('取消已登记：这一轮不会再产出答案，落定之前界面继续读它的状态。', 'info')
}

/**
 * 缓存改版的核对：真读 GET /documents/{filename}/versions，界面自己不造时间。
 *
 * 三条退路都明说，不并成一句「已核对」：
 *   答案没带生成时间 / 这一轮压根没交出来源文件 / 版本接口读不到 -> null（无从核对）
 *   读到了但每一版都早于生成时间 -> []（确实没改版）
 *   有晚于生成时间的版本 -> 逐文件名带上最新版本号与入库时间
 */
async function checkCacheStaleness(key, msg) {
  const cache = msg.cache
  if (!cache || cache.cached !== true) return
  const born = cache.generatedAt
  const files = [...new Set((msg.sources?.rows || []).map(row => row.filename).filter(Boolean))]
  if (!born || !files.length) {
    cacheChecks.value = storeBag(cacheChecks, key, null)
    return
  }
  const stale = []
  for (const filename of files) {
    try {
      const res = await http.get(`/documents/${encodeURIComponent(filename)}/versions`)
      const revisions = revisionsAfter(born, res.data?.versions)
      if (revisions === null) {
        cacheChecks.value = storeBag(cacheChecks, key, null)
        return
      }
      if (revisions.length) {
        stale.push({
          filename,
          revisions,
          latestVersion: revisions[0].version,
          latestMoment: revisions[0].moment,
        })
      }
    } catch (err) {
      cacheChecks.value = storeBag(cacheChecks, key, null)
      return
    }
  }
  cacheChecks.value = storeBag(cacheChecks, key, stale)
}

/** 出处卡片与历史记录共用原文预览。 */
let sourcePreviewRequest = 0
const visibleCitations = computed(() => messages.value.flatMap((msg, index) => {
  if (msg.role !== 'assistant' || msg.answer_withheld) return []
  return (readTurn(sourceReads, msg, index) || msg.sources)?.rows?.map(row => row.filename).filter(Boolean) || []
}))
watch(activeId, closeSourcePreview)
onDeactivated(closeSourcePreview)
onUnmounted(closeSourcePreview)

async function openSourcePreview(row) {
  const filename = typeof row?.filename === 'string' ? row.filename.trim() : ''
  if (!filename) return
  const request = ++sourcePreviewRequest
  if (preview.blobUrl) {
    URL.revokeObjectURL(preview.blobUrl)
    preview.blobUrl = ''
  }
  preview.open = true
  preview.filename = filename
  preview.version = /^\d+$/.test(row?.versionId || '') ? String(row.versionId) : ''
  preview.weeklySession = row.weeklySession || ''
  preview.pageNumber = preview.version && !preview.weeklySession ? row.pageNumber ?? null : null
  preview.kind = 'text'
  preview.textLocationNotice = ''
  preview.text = ''
  preview.error = ''
  preview.loading = true
  preview.truncated = false
  preview.rowScope = null
  try {
    const endpoint = `/documents/${encodeURIComponent(filename)}`
    if (row.weeklySession) {
      const { data } = await http.get(`${endpoint}/versions`)
      const latest = (data?.versions || []).reduce((version, item) => Math.max(version, Number(item.version) || 0), 0)
      if (!latest) throw new Error('当前没有可查看的制度版本。')
      if (request !== sourcePreviewRequest || activeId.value !== row.weeklySession) return
      preview.version = String(latest)
    }
    const version = preview.weeklySession ? { expected_version: preview.version || undefined }
      : { version_number: preview.version || undefined }
    const location = preview.version && !preview.weeklySession ? row.textLocation : null
    const res = await http.get(`${endpoint}/preview`, { params: { ...version, ...location?.query } })
    if (request !== sourcePreviewRequest) return
    preview.kind = res.data?.kind || 'text'
    preview.text = res.data?.text || ''
    if (location) {
      const located = documentTextLocation(res.data?.locator)
      preview.textLocationNotice = located ? `引用位置：${located.label}` : '无法定位引用位置，已打开原文件。'
    } else if (!preview.weeklySession && preview.kind === 'text') {
      preview.textLocationNotice = '此引用未记录精确位置，已打开原文件。'
    }
    preview.truncated = Boolean(res.data?.truncated)
    preview.rowScope = res.data?.row_scope ?? null
    if (preview.kind === 'pdf') {
      const file = await http.get(`/documents/${encodeURIComponent(filename)}/file`, {
        responseType: 'blob',
        params: { inline: true, ...version },
      })
      if (request !== sourcePreviewRequest) return
      preview.blobUrl = URL.createObjectURL(file.data)
    }
  } catch (err) {
    if (request === sourcePreviewRequest) preview.error = errorDetail(err, '文件预览失败')
  } finally {
    if (request === sourcePreviewRequest) preview.loading = false
  }
}

// Unmount denied content immediately, without retaining it through the leave transition.
const previewAccessKey = ref(0)
function revokeSourcePreview() {
  previewAccessKey.value++
  closeSourcePreview()
}

function closeSourcePreview() {
  sourcePreviewRequest++
  preview.open = false
  preview.text = ''
  preview.filename = ''
  preview.rowScope = null
  if (preview.blobUrl) {
    URL.revokeObjectURL(preview.blobUrl)
    preview.blobUrl = ''
  }
}

async function downloadSourcedFile() {
  const filename = preview.filename
  if (!filename) return
  try {
    const file = await http.get(`/documents/${encodeURIComponent(filename)}/file`, {
      responseType: 'blob',
      params: { inline: false, ...(preview.weeklySession ? { expected_version: preview.version || undefined }
        : { version_number: preview.version || undefined }) },
    })
    const url = URL.createObjectURL(file.data)
    const link = document.createElement('a')
    link.href = url
    link.download = filename
    link.click()
    setTimeout(() => URL.revokeObjectURL(url), 60000)
  } catch (err) {
    if ([403, 404].includes(err?.response?.status) && preview.filename === filename) {
      revokeSourcePreview()
      await reconcileAuthoritativeBody()
    }
    note(`原文没能下载：${errorDetail(err, '文件下载失败')}`, 'error')
  }
}

/** 排队被拒且可重试：把原问题照原样再问一次，不改字、不猜意图。 */
function retryTurn(index) {
  if (loading.value || hitl.value) return
  let question = ''
  for (let at = index; at >= 0; at -= 1) {
    if (messages.value[at]?.role === 'user') {
      question = String(messages.value[at].content || '')
      break
    }
  }
  if (!question.trim()) return
  input.value = question
  send()
}

/**
 * 挂起待批准那一轮唯一能点的东西：把用户送到【既有】那一屏去（路由 name: approval，
 * 屏上挂的就是 HitlPendingPanel，行是 HitlPendingRow，批准发的是 POST /approve）。
 *
 * 为什么不在这里替后端把 decide_body 发出去：批准这件事的归属判定在服务端
 * （_authorize_session_request），既有那一屏已经走通了那扇门并把它的所有收尾脸都画全了
 * （办完 / 没办成 / 批过而那一轮跑挂了）。在这里再抄一份 approve() 就是第二套批准路径，
 * 两套口径各说各的话是本仓点过名的病。后端交回的 decide_method / decide_path / decide_body
 * 原样留在这一轮的读数里（见上面那份 read.approval），要做就地批准的下一单从那儿接，
 * 不必再改契约。
 * 这一枚只做跳转、不做判定：面板本身就是挂在路由上的屏，路由实例恒在；裸渲染（单测里
 * 没有路由上下文）取不到时这一格只是不动作，界面上那句话仍然说得出真相。
 */
function openApprovalTurn(action) {
  if (!action || action.kind !== 'hitl-pending') return
  if (!router) return
  router.push({ name: 'approval', query: { session: action.sessionId, approval: action.approvalId } })
}

// ==================== Markdown ====================

/**
 * Markdown 表格 → 真表格。必须在「换行」那两步之前走完：表格是一行一行竖线拼起来的，
 * 晚一步每行都会被换成 <br>，剩下的就是 10-07 屏上那一坨——客户问「柱状图数据」，
 * 看到的是一堆竖线：| 月份 | 报销金额（元） | 环比变化 | 一行行堆着，既不是表也不是图。
 * 只认「表头行 + |---| 分隔行」这一形，对不上的一律原样交回，不猜。
 */
function renderMdTables(html) {
  const lines = html.split('\n')
  const out = []
  const isRow = (line) => /^\s*\|.*\|\s*$/.test(line || '')
  const cells = (line) => line.trim().replace(/^\|/, '').replace(/\|$/, '').split('|')
    .map((cell) => cell.trim())
  for (let index = 0; index < lines.length; index += 1) {
    const head = lines[index]
    const rule = lines[index + 1] || ''
    if (!isRow(head) || !isRow(rule) || !/-{2,}/.test(rule)) {
      out.push(lines[index])
      continue
    }
    const body = []
    index += 2
    while (index < lines.length && isRow(lines[index])) {
      body.push(cells(lines[index]))
      index += 1
    }
    index -= 1
    out.push(
      '<div class="md-table-scroll" tabindex="0" role="region" aria-label="分析数据表"><table class="md-table"><thead><tr>'
      + cells(head).map((cell) => `<th>${cell}</th>`).join('')
      + '</tr></thead><tbody>'
      + body.map((row) => `<tr>${row.map((cell) => `<td>${cell}</td>`).join('')}</tr>`).join('')
      + '</tbody></table></div>',
    )
  }
  return out.join('\n')
}


// Only reformat generated calculation metadata. Keep the stored answer, identifiers
// used for audit/downloads and quoted code intact.
function readableCalculation(raw) {
  if (!raw.includes('；版本：') && !raw.includes('；口径ID：')) return raw
  return raw.split('```').map((part, i) => {
    if (i % 2) return part
    return part
      .replace(/^(来源：.+；工作表：.+)；版本：[a-f0-9]{32}:v(\d+)。$/gmi, '$1；第 $2 版。')
      .replace(/^计算公式：(.+?)；口径版本：([^\n；]+)；口径ID：md:[a-f0-9]{32}。(?:\n\n定义：\1(?=\n|$))?/gmi,
        (_, formula, version) => {
          const label = metricWording(formula)
          return '计算方法：' + label + '（规则版本 ' + version + '）'
        })
      .replace(/^登记的核对依据：(.+?)#version=(\d+) · /gm, '核对依据：$1（第 $2 版） · ')
  }).join('```')
}

// Older replies may quote retrieval headers. Keep the file and version readable.
function readableQuotes(raw) {
  return raw
    .replace(/^(来源[：:][^\n]+?)\s+版本[:：](\d+)\s+片段[:：]\S+\s+相关度[:：]\S+\s*$/gm, '$1（第 $2 版）')
    .replace(/^(来源[：:][^\n]+)\n片段[:：][ \t]*\n+[`]{3}(?:text)?\n([\s\S]*?)\n[`]{3}/gm,
      (_, source, quote) => source + '\n\n' + quote.split('\n').map(line => '> ' + line).join('\n'))
}

function renderMd(raw) {
  if (!raw) return ''
  let html = readableCalculation(readableQuotes(raw).replace(
    /^查询失败：LLM 生成的代码在沙箱中多次执行未通过，请换个问法。$/m,
    '查询未完成：这次无法计算。请检查所选表格和计算条件，也可以换一种方式描述。',
  ))
    .replace(/[（(]error_code=[a-zA-Z0-9_:-]+[）)]/g, '')
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')

  html = html.replace(/```(\w*)\n([\s\S]*?)```/g, (_, lang, code) => {
    const l = lang || ''
    return `<div class="code-block"><div class="code-lang">${l}</div><pre><code>${code.trim()}</code></pre></div>`
  })

  html = html.replace(/`([^`]+)`/g, '<code>$1</code>')
  html = html.replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>')
  html = html.replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2" target="_blank" class="md-link">$1</a>')
  html = html.replace(/^&gt;\s?(.*)$/gm, '<blockquote>$1</blockquote>')
  html = html.replace(/^[-*]\s+(.*)$/gm, '<li>$1</li>')
  html = renderMdTables(html)
  html = html.replace(/^(#{1,6})\s+(.*)$/gm, (_, hashes, text) => {
    const level = Math.min(hashes.length, 6)
    return `<h${level}>${text}</h${level}>`
  })
  html = html.replace(/\n\n/g, '</p><p>')
  html = html.replace(/\n/g, '<br>')
  html = `<p>${html}</p>`

  return html
}
</script>
<template>
  <section class="assistant-task chat-studio" :class="{ 'assistant-task--start': !messages.length && !deepBlocked,
    'has-conversation': messages.length, 'with-history': sidebarOpen, 'with-evidence': evidenceOpen && hasChatEvidence,
    'report-focus': activeReportCard, 'tools-open': toolsOpen }" @keydown.esc="toolsOpen = false">
  <div class="assistant-workspace">
  <div class="chat-layout" data-testid="chat-panel">
    <!-- ===== 会话侧边栏 ===== -->
    <aside v-if="sidebarOpen" class="session-sidebar">
      <div class="sidebar-hd">
        <strong>历史对话</strong>
        <UiButton variant="secondary" size="sm" data-testid="new-session" :disabled="sessionLocked" @click="startNewTask">
          <Plus :size="16" />新对话
        </UiButton>
        <UiButton variant="ghost" size="sm" class="close-history" aria-label="关闭历史" @click="sidebarOpen = false"><X :size="18" /></UiButton>
      </div>
      <div class="history-search">
        <Search :size="16" aria-hidden="true" />
        <UiSearchSuggestions v-model="historyQuery" label="搜索历史对话" placeholder="搜索标题或日期"
          :items="historyChoices.slice(0, 5)" :more-available="historyChoices.length > 5"
          @toggle="historySuggesting = $event" empty-hint="没找到这段对话？试试下方的“找回历史对话”。" @select="openSession($event.id)" />
      </div>

      <template v-if="sidebarOpen">
        <!-- R268 · G04：这一枚才是「换台电脑历史还在」的那条路。今天它只在被点下去的那一刻
             发 GET /sessions（面板挂载时一枚请求都不发），把名单并进来：本机有正文的一条不动，
             本机没有的那些行先只带标题 / 问数 / 时间，正文要点开才取。
             读回来是空的与读不回来是两句话，下面那行逐格说（见 serverPullFace）。 -->
        <div v-if="historyNotice" class="history-notice" role="status" data-testid="history-notice" :class="{ 'has-error': historyNotice.error }">
          <span><template v-if="historyNotice.title">“{{ historyNotice.title }}”</template>{{ historyNotice.text }}</span>
          <UiButton variant="ghost" size="sm" aria-label="关闭历史消息" @click="historyNotice = null"><X :size="16" /></UiButton>
        </div>
        <div v-show="!historySuggesting || !historyQuery.trim()" class="session-list">
          <!-- 这一列本地那份今天还在读（lib/sessions.js），但 R268 之后它不再唯一：上面那枚
               「找回历史对话」会打一次 GET /sessions 并把名单并进来，于是「看不着这一格」今天
               有了第三种落法（不是你的 / 读不到 / 形状不对），那几张脸在列表下面逐格说。 -->
          <p v-if="!historyRows.length" class="history-empty">{{ historyQuery ? '没有匹配的对话' : '还没有历史对话' }}</p>
          <template v-for="[group, rows] in historyRows" :key="group">
          <h3 class="history-group">{{ group }}</h3>
          <div v-for="s in rows" :key="s.id"
               :class="['session-item', { active: s.id === sessionId, 'confirm-delete': pendingSessionDelete === String(s.id) }]"
               @click="openSession(s.id)">
            <MessageSquareMore :size="16" aria-hidden="true" />
            <div class="session-info" role="button" tabindex="0" @keydown.enter.prevent="openSession(s.id)" @keydown.space.prevent="openSession(s.id)">
              <div class="session-title" :title="historyTitle(s) + ' · ' + historyStamp(s)">{{ historyTitle(s) }}</div>
              <span v-if="repeatedTitles.has(historyTitle(s))" class="session-stamp">{{ historyStamp(s) }}</span>
              <span v-if="openingSession === s.id" role="status">正在打开…</span>
              <span v-else-if="sessionBodyFault?.id === String(s.id)" class="session-fault">暂时无法打开</span>
            </div>
            <!-- R268 · G15：第一次点击只把这一行改成「确认删除？」，同一行第二次点击才发 DELETE。
                 待确认态记的是【哪一行】，换一行点只会把确认挪过去（状态机取自产物列表那份）。 -->
            <UiButton
              class="session-del"
              variant="ghost"
              size="sm"
              data-testid="session-del"
              :aria-label="(pendingSessionDelete === String(s.id) ? '确认删除' : '删除') + '“' + historyTitle(s) + '”'"
              :disabled="!!deletingSessionId || (s.id === activeId && (loading || !!hitl))"
              :loading="deletingSessionId === String(s.id)"
              :title="sessionDeleteLabel(s.id)"
              @keydown.esc.stop="cancelSessionDelete"
              @click.stop="deleteSession(s.id)"
            >{{ sessionDeleteLabel(s.id) }}</UiButton>
            <UiButton v-if="pendingSessionDelete === String(s.id)" variant="ghost" size="sm"
              data-testid="session-delete-cancel" @click.stop="cancelSessionDelete">取消</UiButton>
          </div>
          </template>
          <p
            v-if="sessionBodyFault"
            class="session-meta"
            role="status"
            :data-tone="sessionBodyFault.tone"
            :data-session="sessionBodyFault.id"
            data-testid="session-body-fault"
          >{{ sessionBodyFault.text }}</p>
        </div>
        <div class="history-restore">
          <p v-if="deletingSessionId" role="status">正在删除对话…</p>
          <p v-if="serverPullFace(serverPull)" id="history-restore-hint" role="status"
             :data-tone="serverPullFace(serverPull).tone" :data-phase="serverPull.phase"
             data-testid="session-pull-face">{{ serverPullFace(serverPull).text }}</p>
          <p v-else id="history-restore-hint">换了设备，或少了几条对话？</p>
          <UiButton variant="secondary" size="sm" data-testid="session-pull" aria-describedby="history-restore-hint"
            :disabled="!!deletingSessionId" :loading="serverPull.phase === 'sending'" @click="pullServerSessions">
            <template #icon><History :size="16" aria-hidden="true" /></template>
            {{ serverPull.phase === 'sending' ? '正在查找…' : serverPull.phase === 'failed' ? '重新查找' : '找回历史对话' }}
          </UiButton>
        </div>
      </template>
    </aside>

    <!-- ===== 主聊天区 ===== -->
    <div class="chat-panel">
  <header v-if="!analysisTemplate || messages.length || sidebarOpen || modelStateValue !== 'ready'" class="assistant-task__head">
    <h2><Sparkle :size="20" fill="currentColor" /><span data-testid="chat-screen-name">智能助手</span></h2>
    <ModelPicker :key="sessionId" v-model="modelChoice" :disabled="sessionLocked" @change="syncActive" />
    <div class="assistant-task__tools">
      <span v-if="modelStateValue !== 'ready'" class="assistant-model-status" :data-state="modelStateValue" data-testid="model-status">{{ modelStateText }}</span>
      <UiButton v-if="hasChatEvidence" variant="ghost" size="sm" :aria-expanded="evidenceOpen" @click="evidenceOpen = !evidenceOpen; sidebarOpen = !evidenceOpen && Boolean(desktopChat?.matches)">{{ evidenceOpen ? '收起依据' : '依据' }}</UiButton>
      <ProjectProgress v-if="progressCode && access.canAnalyze" :code="progressCode" @close="progressCode=''" @ask="askAboutProject" />
      <WorkspaceSearch ref="finder" :seed="projectCode" :can-analyze="access.canAnalyze" :disabled="loading || !!hitl || !!activeWeeklyDraft" @select="useSearchItem" />
      <UiButton variant="ghost" size="sm" data-testid="sidebar-toggle" :aria-expanded="sidebarOpen" @click="sidebarOpen = !sidebarOpen; evidenceOpen = false">
        <History :size="17" aria-hidden="true" />{{ sidebarOpen ? '收起历史' : '历史对话' }}
      </UiButton>
      <UiButton v-if="!sidebarOpen" variant="primary" data-testid="new-session" :disabled="sessionLocked" @click="startNewTask"><Plus :size="18" aria-hidden="true" />新对话</UiButton>
    </div>
  </header>
  <div v-if="!activeReportCard && taskStatus.tone !== 'idle'" class="assistant-task__status" :data-state="taskStatus.tone" data-testid="task-workflow">
    <span role="status">{{ taskStatus.label }}</span>
    <UiButton v-if="hitl && !deciding" variant="secondary" size="sm" data-testid="workflow-confirm" @click="focusApproval">
      {{ hitl.decisionUnknown ? '去核对结果' : '去确认' }}
    </UiButton>
    <UiButton v-else-if="contextReportIds.length === 1 && taskStatus.tone === 'ready'" variant="primary" size="sm"
              data-testid="workflow-open-report" @click="reportPreviewId = contextReportIds[0]">打开报告</UiButton>
    <UiButton v-else-if="contextReportIds.length > 1 && taskStatus.tone === 'ready'" variant="secondary" size="sm"
              @click="router?.push({ name: 'artifacts' })">查看成果</UiButton>
  </div>

      <div v-if="modelStateValue === 'down'" class="model-degraded-notice" role="status" data-testid="model-degraded-notice">
        本地聊天模型暂不可用。问答可能只显示原文片段。请联系管理员检查模型服务。
      </div>

      <!-- R268 · G07：权重之外那几格不对劲，一格一句，逐格画在这里。
           改前只认一枚权重缺失码，其余降级全在绿点后面装健康；现在 lib/health.js 一族一张脸，
           检索模型 / 队列 / 只读 / 依赖 / 账号库 / 没走加速 六句两两不同（判据③不许并格）。
           读不到 = 一句都不画；「不认识的那一格」那一族单独有一句，不闭嘴。 -->
      <div v-if="runtimeFaceList.length" class="model-degraded-notice" role="status" data-testid="runtime-faces">
        <p v-for="face in runtimeFaceList" :key="face.kind + (face.id || '')"
           class="runtime-face" data-testid="runtime-face" :data-kind="face.kind">
          {{ face.headline }}。{{ face.detail }}
        </p>
      </div>

      <!-- R458 · 判据②：「再看一次」这一枚入口长在消费读数的这张脸上，不长在壳层（壳层那三枚
           控件棘轮一字未动，App.vue 那一枚文件也一枚未改）。纪律照本文件 session-pull 那一族：挂载期一枚
           请求都不发，员工伸手才发；读数没回来的那一刻按不动第二枚；那行字带一枚会自己退场的
           timer，卸载时清干净。文案只说人话：路径、方法、后端码名一个字都不上屏（判据④）。 -->
      <div v-if="modelStateValue !== 'ready' || runtimeRecheck.phase !== 'idle'" class="runtime-recheck" data-testid="runtime-recheck">
        <UiButton
          class="runtime-recheck-btn"
          size="sm"
          data-testid="runtime-recheck-button"
          title="刷新服务状态"
          :loading="runtimeRecheck.phase === 'sending'"
          @click="recheckRuntimeHealth"
        >刷新服务状态</UiButton>
        <p
          v-if="runtimeRecheckFace(runtimeRecheck)"
          class="runtime-recheck-face"
          role="status"
          :data-tone="runtimeRecheckFace(runtimeRecheck).tone"
          :data-phase="runtimeRecheck.phase"
          data-testid="runtime-recheck-face"
        >{{ runtimeRecheckFace(runtimeRecheck).text }}</p>
      </div>

      <div class="chat-messages" ref="chatEl" @scroll.passive="onScroll">
        <UiButton v-if="latestQuestionIndex > 0" variant="ghost" size="sm" class="earlier-turns-toggle" @click="showEarlierTurns = !showEarlierTurns">{{ showEarlierTurns ? '收起前面的分析' : '查看前面的分析与追问' }}</UiButton>
        <!-- R174 · 深链落点先说一句，再画会话本体。落不到的那几张脸各自一句（判据①第 4 件），
             其中 blocking 那几张干脆把会话区盖住：宁可不画，也不许把另一条会话当成链接的落点。 -->
        <p v-if="deepLink && deepLink.state === 'reading'" class="deep-link-note" data-tone="info"
           data-state="reading" data-testid="deep-link-note">
          正在打开原分析…
        </p>
        <div v-else-if="deepFace && (deepFace.blocking || !(preparedReturn || analysisTemplate || templatePickerOpen))" class="deep-link-note" :data-tone="deepFace.tone"
             :role="deepFace.tone === 'error' ? 'alert' : 'status'" :data-face="deepLink.face"
             :data-session="deepLink.session || null" :data-request="deepLink.request || null"
             data-testid="deep-link-note">
          <span class="deep-link-text">{{ deepFace.text }}</span>
          <UiButton v-if="deepFace.retry" class="deep-link-retry" size="sm"
                    data-testid="deep-link-retry" @click="applyDeepLink()">{{ deepLink.face === 'answerPending' ? '检查原结果' : '重试' }}</UiButton>
        </div>
        <div v-if="!deepBlocked && (showTemplateWelcome || templatePickerOpen)" class="welcome-screen">
          <div class="welcome-glow"></div>
          <div class="welcome-card">
            <AssistantActions v-if="showTemplateWelcome" ref="assistantActions" :session="activeId" :text="input" :busy="loading || !!hitl"
              @search="finder?.start(input.trim())" @templates="templatePickerOpen ? templatePickerOpen = false : openAnalysisTemplates()"
              @analyze="prepareAnalysisTemplate" @business="templatePickerOpen = false" @report="beginReport" @clear="input = ''" />
            <h3 v-if="access.canAnalyze && templatePickerOpen" ref="analysisTemplateHeading" tabindex="-1">选择分析模板</h3>
            <div v-if="access.canAnalyze && templatePickerOpen" class="analysis-template-grid" aria-label="常用分析模板">
              <UiButton v-for="template in ANALYSIS_TEMPLATES" :key="template.id" variant="secondary" :title="template.description"
                :disabled="loading || !!hitl" :data-testid="`assistant-template-${template.id}`" @click="prepareAnalysisTemplate(template)">
                <component :is="templateIcons[template.id]" :size="24" aria-hidden="true" /><strong>{{ template.label }}</strong>
              </UiButton>
            </div>
          </div>
        </div>

        <!-- 链接落不到可看的东西之前，这一条会话整段先不画：拿另一条补位就是「静默落到最新一轮」。 -->
        <TransitionGroup v-if="!deepBlocked" :key="sessionId" name="msg">
          <div v-for="(msg, i) in messages" :key="i"
               v-show="showEarlierTurns || i >= latestQuestionIndex || i === deepTurn"
               :data-turn="i"
               :data-deep-target="i === deepTurn ? '1' : null"
               :class="['msg-row', msg.role, { 'is-deep-target': i === deepTurn }]">
            <div class="turn-heading">
              <span class="turn-icon"><UserRound v-if="msg.role === 'user'" :size="18" /><Sparkle v-else :size="17" fill="currentColor" /></span>
              {{ msg.role === 'user' ? '我' : '智能助手' }} <time v-if="turnTime(msg)">{{ turnTime(msg) }}</time>
            </div>
            <div v-if="reportCard(msg, i) && !(hitl && i === messages.length - 1)" class="export-receipt">
              <div v-for="receipt in [exportReceipt(msg)]" :key="receipt.id || 'refused'" class="receipt-card">
                <CircleCheck v-if="receipt.id" :size="27" color="#008453" />
                <CircleX v-else :size="27" color="#c82b36" />
                <div role="status"><strong>{{ receipt.title }}</strong>
                  <p>{{ receipt.id ? '报告已生成，可预览或下载。' : '本次没有生成 PDF 报告。' }}</p>
                </div>
                <div v-if="receiptSource(msg, i)" class="decision-file"><FileSpreadsheet :size="17" />{{ receiptSource(msg, i) }}<small>PDF</small></div>
                <div v-if="receipt.id" class="hitl-actions">
                  <UiButton variant="secondary" size="sm" data-testid="result-open-report" @click="reportPreviewId = receipt.id">预览报告</UiButton>
                  <a class="receipt-download" :href="'/api/v1/artifacts/' + receipt.id + '/download'" @click="downloadReport($event, turnKey(msg, i))">
                    <Download :size="16" />下载 PDF
                  </a>
                </div>
                <p v-if="reportDownloading === turnKey(msg, i)" role="status">正在下载报告…</p>
                <p v-if="reportDownloadError?.turn === turnKey(msg, i)" role="alert">下载失败，请检查权限或重试。</p>
              </div>
            </div>
            <!-- HITL 确认弹窗 -->
            <div v-if="hitl && i === messages.length - 1" class="hitl-bar">
              <div :ref="element => approvalCard = element" :class="['hitl-card', { interrupted: hitl.interrupted }]">
                <div class="hitl-icon" aria-hidden="true">
                  <RefreshCw v-if="approvalBusy || checkingDecision" class="decision-spin" :size="22" />
                  <FileText v-else :size="32" />
                </div>
                <div class="hitl-text" role="status" aria-live="polite">
                  <b>{{ decisionTitle }}</b>
                  <span v-if="hitl.interrupted && !approvalBusy" class="hitl-note">已停止接收回答。已完成的动作不会撤销。</span>
                  <span v-if="!hitl.approvalId" class="hitl-note">这张确认卡已失效。请刷新待办或重新发起任务。</span>
                  <span v-if="checkingDecision">正在查看这次操作的进度，请稍候…</span>
                  <span v-else-if="hitl.decisionUnknown && !approvalBusy" class="hitl-note">
                    {{ hitl.checkStatus === 'processing' ? '已收到你的决定，请稍后查看结果。'
                      : hitl.checkStatus === 'resumed' ? '已收到确认，报告还没显示。请稍后再查看。'
                      : '暂时没收到结果。请恢复连接后再查看，无需重复提交。' }}
                  </span>
                  <span v-else-if="approvalBusy">{{ decisionStage === '正在导出报告' ? '正在生成 PDF 报告，请稍候…' : '请稍候，可以稍后回到这条对话查看结果。' }}</span>
                  <span v-else-if="reportConfirmation(hitl) && hitl.approvalId">{{ approvalSource ? '将基于以下文件导出为 PDF' : '将本轮分析导出为 PDF' }}</span>
                  <span v-else v-for="(lbl, li) in hitl.labels" :key="li">{{ lbl }}</span>
                  <span v-if="chartOnlyNotice && !approvalBusy && !hitl.decisionUnknown" class="hitl-note">这一步只生成图表。导出 PDF 需要另行确认。如果之后没有出现导出提示，可点「生成本次报告」。</span>
                  <small v-if="hitl.approvalId && (reportConfirmation(hitl) || chartOnlyNotice)" class="decision-meta">
                    <span v-if="approvalScope?.period" class="decision-period">统计期间　{{ approvalScope.period }}</span>
                    <template v-if="approvalSource">{{ approvalVersion || (contextCalculationStatus === 'loading' ? '正在核对版本' : '版本未标注') }} · </template>确认编号尾号 {{ hitl.approvalId.slice(-8) }}
                  </small>
                </div>
                <div v-if="approvalSource" class="decision-file"><FileSpreadsheet :size="17" />{{ approvalSource }}<small v-if="reportConfirmation(hitl)">PDF</small></div>
                <details :key="hitl.approvalId" v-if="approvalQuestion && (reportConfirmation(hitl) || chartOnlyNotice) && !approvalBusy" class="decision-scope">
                  <summary>核对原问题和统计范围</summary>
                  <p>{{ approvalQuestion }}</p>
                </details>
                <div v-if="!approvalBusy && !checkingDecision && hitl.approvalId" class="hitl-actions">
                  <UiButton v-if="!hitl.decisionUnknown" class="hitl-btn cancel" variant="secondary" data-testid="hitl-reject" @click="approve(false)">拒绝</UiButton>
                  <UiButton v-if="!hitl.decisionUnknown" class="hitl-btn approve" variant="primary" data-testid="hitl-approve-chat" @click="approve(true)">{{ reportConfirmation(hitl) ? '确认导出' : chartOnlyNotice ? '生成图表' : '确认执行' }}</UiButton>
                  <UiButton v-if="hitl.decisionUnknown" variant="secondary" :loading="checkingDecision" :disabled="deciding || checkingDecision" @click="checkDecision">重新查看结果</UiButton>
                </div>
              </div>
            </div>

            <component :is="reportCard(msg, i) ? 'details' : 'div'" class="msg-bubble-wrap">
              <summary v-if="reportCard(msg, i)">查看分析明细与依据</summary>
              <!-- 可视标记：链接点中的那一轮，一眼看得出就是这条。 -->
              <p v-if="i === deepTurn" class="deep-link-badge" role="status"
                 data-testid="deep-link-badge" :data-request="msg.requestId || null">{{ deepBadge }}</p>
              <div :class="['msg-bubble', msg.role]">

                <nav v-if="msg.role === 'assistant' && i === contextTurn?.index && contextHasAnswer && (hasCalculatedFigure(msg) || contextSources.length || msg.content.length > 240)"
                     class="mobile-answer-jumps" aria-label="本次回答快捷定位" data-testid="mobile-answer-jumps">
                  <UiButton v-if="hasCalculatedFigure(msg)" variant="secondary" @click="jumpToAnswerPart(i, 'result')">看计算</UiButton>
                  <UiButton v-if="contextSources.length" variant="secondary" @click="jumpToAnswerPart(i, 'source')">核对依据</UiButton>
                  <UiButton variant="secondary" @click="jumpToAnswerPart(i, 'followup')">继续提问</UiButton>
                </nav>
                <small v-if="msg.modelRoute" class="model-route">本轮选用 {{ msg.modelRoute }}</small>
                <!-- 进度卡片 -->
                <div v-if="msg.steps && msg.steps.length" class="steps-bar">
                  <div v-for="(st, si) in visibleSteps(msg)" :key="si"
                       :class="['step-card', st.status]">
                    <span class="step-icon" aria-hidden="true">{{ st.noChart ? '—' : stepOutcomeFace(st).icon }}</span>
                    <span class="step-label">{{ displayStepLabel(st) }}</span>
                    <span class="step-outcome">{{ st.noChart ? '未生成' : stepOutcomeFace(st).text }}</span>
                    <span v-if="st.elapsed != null" class="step-time">{{ st.elapsed }}s</span>
                    <span v-else-if="st.status === 'running'" class="step-time pulse">…</span>
                  </div>
                </div>

                <!-- R48 路线甲 · 首屏那张卡：读 answer.headline，画在正文之前。
                     这里只是挂载点：读数走按键表（headlineOf，与 sourceFaceOf 同一打法），没事件不渲染、
                     按轮挂 key（与 SourceCard 同一打法）。三张脸与措辞在组件里，本面板不加判断。 -->
                <AnswerHeadlineCard
                  v-if="msg.role === 'assistant' && headlineOf(msg, i)"
                  :key="`headline-${turnKey(msg, i)}`"
                  :headline="headlineOf(msg, i)"
                  :has-answer="Boolean(msg.content)"
                  :has-source-list="Boolean(sourceFaceOf(msg, i)?.searchable)"
                  :answer-failed="msg.terminalState === 'failed'"
                  :streaming="Boolean(loading && i === messages.length - 1)"
                />
                <!-- 本轮的图表卡片排在正文之前：R725 把图片地址贴在终答末尾，于是图永远站在
                     整面文字墙的最下面（10-07 现读：卡片顶在 4965 px 处，正文墙 4500 px），
                     客户不滚到底就以为「图没画出来」。图先上屏，正文跟在后面。 -->
                <template v-if="msg.role === 'assistant'">
                  <ChartViewer v-for="(ch, ci) in parseCharts(msg.content)"
                               :key="`chart-${ci}`" :src="ch.src" :caption="ch.caption" />
                </template>
                <div v-if="msg.role === 'assistant' && loading && i === messages.length - 1 && !msg.content && !msg.queue && !msg.steps?.length"
                     class="typing-dots">
                  <span></span><span></span><span></span>
                </div>
                <template v-else-if="msg.role === 'assistant' && !msg.answer_withheld && weeklyBreakdown(msg.content)">
                  <section v-for="change in [weeklyBreakdown(msg.content)]" :key="i" class="weekly-change"
                           v-number-links="numberLinks(msg)">
                    <div class="msg-content" v-html="renderMd(change.summary)" />
                    <p v-if="!change.weekly && msg.content.includes('未生成趋势图')">未生成趋势图。可选取完整的周一到周日再比较。</p>
                    <details>
                      <summary>{{ change.weekly ? '查看每周合计与分组变化' : '查看统计期间与筛选条件' }}</summary>
                      <div class="msg-content" v-html="renderMd(change.basis)" />
                    </details>
                    <details>
                      <summary>查看原始明细与数据来源</summary>
                      <div class="msg-content weekly-rows" v-html="renderMd(change.rows)" />
                    </details>
                    <UiButton v-if="access.canAnalyze && (turnIdOf(msg) || weeklyChartId(msg))" size="sm" variant="secondary"
                      :disabled="loading || !!hitl || checkingSelection || !!activeWeeklyDraft"
                      @click="reuseWeeklySource(msg)">用这张表追问</UiButton>
                  </section>
                </template>
                <div v-else-if="msg.role === 'assistant'" v-number-links="numberLinks(msg)"
                     class="msg-content" @click="downloadReport($event, turnKey(msg, i))" v-html="renderMd(stripChartMarkers(approvalBody(msg, i)))" />
                <template v-if="msg.role === 'user'">
                  <div class="msg-content mobile-question-full" :class="{ 'mobile-question-full--collapsible': contextHasAnswer && i === latestQuestionIndex && questionText(msg).length > 100 }">{{ questionText(msg) }}</div>
                  <details v-if="contextHasAnswer && i === latestQuestionIndex && questionText(msg).length > 100" class="mobile-question-details" data-testid="mobile-question-details">
                    <summary><strong>查看本次问题</strong><span>{{ questionText(msg) }}</span></summary>
                    <div class="msg-content">{{ questionText(msg) }}</div>
                  </details>
                  <div v-if="i === messages.length - 1 && !deepFace && !sessionLocked && !preparedReturn && !analysisTemplate && !templatePickerOpen"
                       class="question-scope" role="status">
                    {{ sessionBodyFault?.id === activeId ? sessionBodyFault.text : '历史里暂时没有这次回答。检查原结果不会重新提问。' }}
                    <UiButton size="sm" variant="secondary" :loading="openingSession === activeId" @click="openSession(activeId)">检查原结果</UiButton>
                  </div>
                  <p v-if="documentNamesFromQuestion(msg.content).length" class="question-scope">
                    本次限定资料 · {{ documentNamesFromQuestion(msg.content).join('、') }}
                  </p>
                </template>
                <p v-if="reportDownloading === turnKey(msg, i)" role="status">正在下载报告…</p>
                <UiErrorState v-if="reportDownloadError?.turn === turnKey(msg, i)"
                              title="报告下载失败" :description="errorDetail(reportDownloadError.cause, '请检查权限或稍后重试。')"
                              :raw-error="reportDownloadError.cause" :retryable="false" dense />

                <!-- R150 · 三张脸。字段都是后端早已发出的（sources / cached / queued），
                     这里只是第一次有人读它们。措辞与判据在 lib/provenance.js，本面板不当第三套判断。
                     sourceFaceOf / cacheFaceOf / queueFaceOf 各调两次（v-if 与 :face）是有意的：
                     数据住在 shallowRef 的消息对象上，包一层 computed 会缓存成旧值。 -->
                <div v-if="msg.role === 'assistant'" class="face-stack" data-testid="r150-faces">
                  <!-- R197 · 出处卡按【哪一轮】挂 key，不按【下标】：R195 那两枚一次性动作的态是按
                       filename 存在卡片实例里的，而外层消息循环是按位次挂 key 的，不补这枚按轮 key
                       的话切会话时实例被复用，上一轮那把「已记下」的锁会跟着文件名跟到新一轮去。
                       形状照下面的 CacheFace，键走既有 turnKey()；判据钉在 components/__tests__/
                       r197-turn-key-inheritance.test.js（乙段直接从本行源码抠 key）。 -->
                  <SourceCard
                    v-if="sourceFaceOf(msg, i)"
                    :face="sourceFaceOf(msg, i)"
                    :key="`source-${turnKey(msg, i)}`"
                    :thread-id="feedbackTurnKey(activeId, turnIdOf(msg), i)"
                    @preview="openSourcePreview"
                  />
                  <AnswerFeedback v-if="activeId && turnIdOf(msg) && !msg.answer_withheld && !loading"
                    :key="activeId + turnIdOf(msg)" :session="activeId" :turn="turnIdOf(msg)"
                    :face="sourceFaceOf(msg, i)" :receipt="feedbackReceipts[turnIdOf(msg)]"
                    :unavailable="feedbackError" @refresh="loadFeedback" />
                  <!-- 「实时算」也是必须说出口的一态（不是留白），但它只对当场看到的轮次说。 -->
                  <QueueFace
                    v-if="queueFaceOf(msg, i)"
                    :face="queueFaceOf(msg, i)"
                    :stats="queueStatsOf()"
                    @retry="retryTurn(i)"
                    @action="openApprovalTurn"
                    @cancel="cancelQueuedTurn(msg, i)"
                  />
                  <details v-if="hasProcessingDetails(msg, i)" class="processing-details">
                    <summary>查看处理详情</summary>
                  <CacheFace v-if="cacheFaceOf(msg, i)" :face="cacheFaceOf(msg, i)" :key="`cache-${turnKey(msg, i)}`" />
                  <!-- R268 · G03：这一轮发出去时带的是哪张表。与档位那句同一形状：读的是【发出
                       去的那一份】（发依据）；服务端真正用了哪张表由下面那一格报，两句各说各的事。 -->
                  <p v-if="showTableDetails(msg, i) && dataTableOf(msg)" class="lane-readout" role="status"
                     data-testid="data-table-readout">{{ dataTableOf(msg) }}</p>
                  <!-- R415 · 与上面那句并存，但来源不同轨：这一句读的是服务端在终态帧里报回来的
                       那一份（三态各有名字）。字段没来就整条不画 —— 那一格宁可空着，也绝不拿上面
                       那句发依据填它。线上到屏上那一截已由 R424 接线（接线点见文件头 R415/R424）。 -->
                  <p v-if="showTableDetails(msg, i) && serverDataOf(msg, i)" class="lane-readout" role="status"
                     data-testid="server-data-readout">{{ serverDataOf(msg, i) }}</p>
                  <!-- R510 · 终态帧其余四枚键：一枚键一张脸，四句并排但不揉成一句。
                       后端给了才画；给了空值就明说空值；这一格没来就整条不出现（与上面那一格、与同屏
                       lane-readout 同一口径）。四枚都不拿本地现成的数回填：会话号有 activeId、答案长度
                       数得出 msg.content.length、耗时自己能掐表，那些都不是后端报回来的读数。 -->
                  <p v-if="terminalSessionFace(msg, i)" class="lane-readout" role="status" data-testid="terminal-session-readout">{{ terminalSessionFace(msg, i) }}</p>
                  <p v-if="terminalWorkerFace(msg, i)" class="lane-readout" role="status" data-testid="terminal-worker-readout">{{ terminalWorkerFace(msg, i) }}</p>
                  <p v-if="terminalElapsedFace(msg, i)" class="lane-readout" role="status" data-testid="terminal-elapsed-readout">{{ terminalElapsedFace(msg, i) }}</p>
                  <p v-if="terminalAnswerFace(msg, i)" class="lane-readout" role="status" data-testid="terminal-answer-readout">{{ terminalAnswerFace(msg, i) }}</p>
                  <!-- 档位那张脸：读的是响应头给的本轮真读数，不是选择框的当前值。
                       用户中途改选择框不会回改已落定的那一轮；后端没发读数就整条不画。 -->
                  <p v-if="!msg.queue && laneFaceText(laneFaceOf(msg, i))" class="lane-readout" role="status"
                     data-testid="lane-readout">{{ laneFaceText(laneFaceOf(msg, i)) }}</p>
                  <!-- 界面没认领的后端事件：画成系统自陈，而不是静默丢进 unknownEvents 当没看见。
                       这行的「技术信息」四个字同时是 V6 裸码闸门认得的诊断区标记。 -->
                  <p v-if="unseenOf(msg, i).length" class="face-unseen" role="status" data-testid="face-unseen">
                    部分处理记录无法显示，仍可查看回答正文。
                  </p>
                  </details>
                </div>
              </div>
            </component>

          </div>
        </TransitionGroup>
        <footer v-if="contextHasAnswer && (!activeReportCard || replayableRender || refreshableCalculation)" class="analysis-result-actions">
          <p v-if="canReportAnswer">报告将保留本次分析内容、计算结果与引用依据。</p>
          <UiButton v-if="access.canAnalyze && refreshableCalculation" variant="secondary" size="sm" data-testid="context-refresh-data"
            :disabled="Boolean(hitl) || Boolean(input.trim())" @click="refreshResult">刷新数据</UiButton>
          <UiButton v-if="access.canAnalyze && replayableRender" variant="secondary" size="sm" data-testid="context-regenerate-render"
            :disabled="Boolean(hitl) || Boolean(input.trim())" @click="regenerateRender">{{ replayableRender.documents?.length ? '重新查询' : contextHasReport ? '重新生成报告' : '重新生成' }}</UiButton>
          <ReportTemplates v-if="reportSource" :key="activeId" :seed="reportSource" />
          <UiButton v-if="inspectionSource" variant="secondary" size="sm" @click="startInspection">设为巡检</UiButton>
          <UiButton v-if="!activeReportCard" variant="secondary" size="sm" @click="focusQuestion">继续追问</UiButton>
          <UiButton v-if="canReportAnswer" variant="primary" size="sm" data-testid="context-generate-report" @click="requestContextReport">生成本次报告</UiButton>
          <UiButton v-if="!activeReportCard && contextReportIds.length === 1" variant="primary" size="sm" data-testid="result-open-report"
                    @click="reportPreviewId = contextReportIds[0]">打开报告</UiButton>
        </footer>
        <ReportPreviewDialog v-if="reportPreviewId" :artifact-id="reportPreviewId" @close="reportPreviewId = ''" />
      </div>

      <!-- 输入区 -->
      <div class="chat-input-bar" :class="{ 'analysis-draft': analysisTemplate, 'analysis-draft--compact': messages.length && analysisTemplate }">
        <div v-if="!messages.length && !deepBlocked && !analysisTemplate && !activeWeeklyDraft" class="ask-heading">
          <svg viewBox="0 0 40 40" width="38" height="38" aria-hidden="true"><path fill="currentColor" d="M20 1Q23 16 39 20Q23 23 20 39Q16 23 1 20Q16 16 20 1Z" /></svg>
          <h2>今天想做什么？</h2>
        </div>
          <UiButton v-if="preparedReturn && !analysisTemplate && !deepBlocked && !activeWeeklyDraft" variant="secondary" size="sm"
            :disabled="loading || !!hitl" @click="returnToOriginalQuestion">返回原问题</UiButton>
        <div v-if="access.canAnalyze && !loading && !hitl && !deepBlocked && !showTemplateWelcome && !activeWeeklyDraft" class="analysis-template-actions">
          <UiButton v-if="analysisTemplate" variant="ghost" @click="leaveAnalysisTemplate()">
            <template #icon><ArrowLeft :size="18" /></template>返回原对话
          </UiButton>
          <UiButton v-if="templatePickerOpen" variant="ghost" size="sm"
            @click="templatePickerOpen = false; focusQuestion()">关闭模板选择</UiButton>
          <UiButton v-else variant="ghost" size="sm" :disabled="loading || !!hitl" @click="openAnalysisTemplates">
            <template v-if="analysisTemplate" #icon><RefreshCw :size="16" /></template>
            {{ analysisTemplate ? '更换模板' : '选择分析模板' }}
          </UiButton>
        </div>
        <div class="question-task">
        <template v-if="analysisTemplate">
          <header class="question-task__head">
            <component :is="templateIcons[analysisTemplate.id]" class="question-task__icon" aria-hidden="true" />
            <div><h2>{{ analysisTemplate.label }}</h2><p>{{ analysisTemplate.description }}</p></div>
            <svg v-if="!messages.length" aria-hidden="true" class="question-task__wave" viewBox="0 0 240 74" fill="none">
              <defs><linearGradient id="analysis-wash" x2="0" y2="1"><stop stop-color="currentColor" stop-opacity=".18"/><stop offset="1" stop-color="currentColor" stop-opacity="0"/></linearGradient></defs>
              <path d="M0 70 Q44 35 69 44 T119 34 T172 24 T232 9 V74 H0Z" fill="url(#analysis-wash)" />
              <path d="M0 70 Q44 35 69 44 T119 34 T172 24 T232 9" stroke="currentColor" stroke-width="1.6" />
              <circle cx="232" cy="9" r="4" fill="currentColor" />
            </svg>
          </header>
          <h3>分析数据</h3>
          <div class="question-task__source">
            <FileSpreadsheet :size="21" aria-hidden="true" />
            <span>{{ activeDataFilename || '尚未选择数据表' }}</span>
            <UiButton variant="ghost" @click="sourcePicker = 'table'" data-testid="template-pick-data">
              {{ activeDataFilename ? '更换数据' : '选择数据' }} <ChevronRight :size="16" aria-hidden="true" />
            </UiButton>
            <UiButton v-if="activeDataFilename" variant="ghost" aria-label="取消选择数据" @click="chooseDataTable('')"><X :size="16" aria-hidden="true" /></UiButton>
          </div>
          <div v-if="referenceDocuments.length" class="question-task__references">
            <UiButton v-for="name in referenceDocuments" :key="name" variant="secondary" :aria-label="'移除文档 ' + name"
              @click="removeReferenceDocument(name)">{{ name }} <X :size="14" aria-hidden="true" /></UiButton>
          </div>
          <AnalysisSourcePicker :kind="sourcePicker" :tables="dataTableChoices(false)" :current="activeDataFilename"
            :tables-state="dataFilesState" :documents="referenceDocuments"
            @reload="loadDataFiles({ force: true })" @select-table="chooseDataTable" @select-documents="setTemplateDocuments" @close="sourcePicker = ''" />
          <h3><label for="analysis-input">想分析什么？</label></h3>
        </template>
        <section v-if="activeWeeklyDraft" ref="weeklyDraftCard" class="analysis-input-settings weekly-settings"
          aria-label="周报设置" tabindex="-1" data-testid="weekly-draft">
          <h3>本周报告</h3>
          <label for="weekly-start">周开始日期</label>
          <input id="weekly-start" type="date" :value="activeWeeklyDraft.start" required
            :disabled="loading" @change="selectReportWeek" />
          <p>统计 {{ activeWeeklyDraft.start }} 至 {{ activeWeeklyDraft.end }}。</p>
          <p>数据表　{{ activeDataFilename }} · {{ datasetVersionLabel(reuseDraft.version_id) || '版本号未标注' }}
            <span v-if="activeWeeklyDraft.oldVersion !== reuseDraft.version_id">（原周报使用 {{ datasetVersionLabel(activeWeeklyDraft.oldVersion) || '未标注版本的数据' }}）</span>
          </p>
          <p>计算方式　{{ metricBinding?.label || '沿用上次的计算方式' }}</p>
          <template v-if="weeklyReview === 'period'">
            <p role="status">问题中的日期与周报期间不一致。请用上方日期选择器调整期间，或恢复本周原问题。</p>
            <UiButton variant="secondary" size="sm" @click="input = activeWeeklyDraft.question">恢复本周原问题</UiButton>
          </template>
          <template v-else-if="weeklyReview === 'scope'">
            <p role="status">请核对修改后的统计条件。确认后将按当前问题和已选资料分析。</p>
            <UiButton variant="secondary" size="sm" @click="reviewWeeklyQuestion">确认统计条件</UiButton>
          </template>
          <div v-if="activeWeeklyDraft.documents.length">
            <p v-if="activeWeeklyDraft.documentVersions === null">请先查看并选择本周适用的制度，也可以只分析数据。</p>
            <ul>
              <li v-for="document in activeWeeklyDraft.documents" :key="document.filename">
                {{ document.filename }} · {{ activeWeeklyDraft.documentVersions?.[document.filename]
                  ? `已选第 ${activeWeeklyDraft.documentVersions[document.filename]} 版` : document.status }}
                <UiButton variant="ghost" size="sm" data-testid="weekly-preview-policy"
                  @click="previewWeeklyDocument(document)">{{ document.status === '已有新版' ? '查看新版' : '查看制度' }}</UiButton>
              </li>
            </ul>
            <UiButton variant="secondary" size="sm" data-testid="weekly-data-only"
              @click="chooseWeeklyDocuments({})">本次只分析数据</UiButton>
            <span v-if="activeWeeklyDraft.documentVersions && !Object.keys(activeWeeklyDraft.documentVersions).length"> 已选择只分析数据</span>
          </div>
        </section>
        <div v-if="!analysisTemplate && !activeWeeklyDraft && !loading && !hitl && (projectCode || searchSelection || referenceDocuments.length)" class="search-picks">
          <template v-if="searchSelection">
            <span>{{ searchSelection.title }} · {{ searchSelection.meta }}</span>
            <template v-if="searchSelection.scope">
              <strong>沿用筛选 · {{ searchSelection.scope }}</strong>
              <UiButton variant="secondary" size="sm" @click="removePriorScope">取消原筛选</UiButton>
            </template>
            <UiButton variant="ghost" size="sm" @click="finder.start(projectCode)">更换数据表</UiButton>
            <UiButton variant="ghost" size="sm" @click="chooseDataTable('')">取消选表</UiButton>
          </template>
          <UiButton v-else-if="projectCode" variant="ghost" size="sm" @click="finder.start(projectCode)">查找 {{ projectCode }} 的资料</UiButton>
          <UiButton v-if="access.canAnalyze && projectIn(input)" variant="ghost" size="sm" @click="progressCode=projectIn(input).toUpperCase()">查看项目进度</UiButton>
          <UiButton v-for="name in referenceDocuments" :key="name" variant="secondary" size="sm" :aria-label="'取消选用 ' + name" @click="removeReferenceDocument(name)">
            {{ name }} <X :size="16" aria-hidden="true" />
          </UiButton>
        </div>
        <UiButton custom-layout v-if="access.canAnalyze && activeDataFilename && !analysisTemplate && !activeWeeklyDraft && !searchSelection && !loading && !hitl && !settingsOpen"
          class="current-table" type="button" aria-controls="question-settings" :title="activeDataFilename"
          @click="settingsOpen = true">
          <FileSpreadsheet :size="16" aria-hidden="true" /><span>{{ activeDataFilename }}</span>更换数据<ChevronRight :size="15" aria-hidden="true" />
        </UiButton>
        <section v-if="access.canAnalyze" v-show="settingsOpen && !loading && !hitl" id="question-settings" class="analysis-input-settings" aria-label="任务设置">
          <UiButton v-if="messages.length" size="sm" variant="ghost" class="close-task-settings" @click="settingsOpen = false">完成设置 <X :size="16" aria-hidden="true" /></UiButton>
        <!-- R141 · 档位选择器。三件事在这一屏上闭环，缺一件就不许上屏：
             ① 选中项写进地址（?lane=），刷新与转发都留得住；
             ② 发出去真的带这一格（send 的 body 里那一行 lane）；
             ③ 每一轮画回**档位读数**（下面气泡里的 lane-readout），读不到就不画。
             用原生 <select> 而不是自造下拉：键盘/读屏/输入法行为不用重新发明，也不新增色值。 -->
        <div class="lane-bar" data-testid="chat-lane-picker">
          <label class="lane-label" for="chat-lane-select">任务方式</label>
          <select id="chat-lane-select" class="lane-picker" :value="selectedLane"
                  @change="chooseLane($event.target.value)">
            <option v-for="choice in LANE_CHOICES" :key="choice.value" :value="choice.value">
              {{ choice.label }}
            </option>
          </select>
          <span class="lane-promise" data-testid="chat-lane-promise">{{ LANE_PROMISES[selectedLane] }}</span>
        </div>
        <!-- R268 · G03 · 数据表这一格与上面那枚档位控件同一条规矩：选择框说的是「下一轮发出去
             带哪张表」，气泡里那句说的是「那一轮发出去带了哪张表」，两格各管一头，都不冒充
             后端的用表读数。打开、改选或刷新时才读取清单。 -->
        <div v-if="!analysisTemplate && !activeWeeklyDraft" class="lane-bar" data-testid="chat-data-table-picker">
          <UiSelect searchable label="使用的经营数据" data-testid="chat-data-table-select" :model-value="activeDataFilename"
            :disabled="Boolean(activeWeeklyDraft)" :options="[{ value: '', label: '不指定' }, ...dataTableChoices()]"
            @open="loadDataFiles()" @change="changeTableInSettings" />
          <UiButton
            class="face-pill"
            variant="ghost"
            size="sm"
            data-testid="chat-data-table-reload"
            :loading="dataFilesState === 'loading'"
            @click="loadDataFiles({ force: true })"
          >刷新文件列表</UiButton>
          <span class="lane-promise" data-testid="chat-data-table-face">{{ dataTableFaceText() }}</span>
        </div>
        <div
          v-if="metricBinding?.session_id === activeId && metricBinding?.filename === activeDataFilename && (metricBinding.definition_id || metricBinding.explicit)"
          class="metric-binding-setting"
          data-testid="chat-metric-binding"
        >
          <span v-if="metricBinding.definition_id">本次使用的计算规则为{{ metricBinding.label }}</span>
          <span v-else>{{ metricBinding.cancelled ? '本次改为按问题直接计算。' : '本次按问题直接计算。' }}</span>
          <UiButton
            v-if="metricBinding.definition_id"
            variant="ghost"
            size="sm"
            data-testid="chat-metric-cancel"
            @click="cancelMetricBinding"
          >按问题直接计算</UiButton>
        </div>
        <!-- 失败提示原先只是换行色的 <p role="status">：读屏不会打断，等于把错误当通知。
             这些句子都是一次性结果，不是一条能重试的面板加载，所以 retryable=false。 -->
        </section>
        <div v-if="pdfLaneMismatch" class="pdf-lane-hint" role="status">
          <span>当前选的是「{{ LANE_NAMES[selectedLane] }}」，发送后不会导出 PDF。</span>
          <UiButton variant="secondary" size="sm" @click="selectReportLane">改为生成报告</UiButton>
          <UiButton variant="ghost" size="sm" @click="send(activeDataFilename, null, null, true)">仍按原方式发送</UiButton>
        </div>
        <UiErrorState v-if="streamNote && noteTone === 'error'" :title="streamNote" :retryable="false" dense />
        <p v-else-if="streamNote" :class="['stream-note', noteTone]" role="status" data-testid="chat-note">{{ streamNote }}</p>
        <aside ref="choicePanel" v-if="metricConflict" class="metric-choice" aria-label="选择计算规则">
          <strong>要用哪条规则计算？</strong>
          <UiButton class="metric-option" v-for="row in metricConflict.choices" :key="row.definition_id" type="button" @click="chooseCalculationRule(row)">
            <b>{{ row.metric_name }} · 第 {{ row.definition_version }} 版</b>
            <span>{{ row.definition }} · {{ metricWording(row.formula) }}（{{ row.unit }}）</span>
            <span v-for="(value, field) in row.filters" :key="field">仅统计{{ field }}为{{ value }}的记录</span>
            <small>依据 {{ row.source.replace(/#version=(\d+)$/, '（第 $1 版）') }} · {{ row.section }}</small>
          </UiButton>
          <UiButton label="暂不选择" variant="ghost" @click="metricConflict = null" />
        </aside>
        <div class="input-wrapper">
          <UiButton v-if="messages.length && !loading && !hitl" variant="ghost" class="composer-more"
            :aria-expanded="toolsOpen" :aria-label="toolsOpen ? '收起提问工具' : '展开提问工具'" @click="toolsOpen = !toolsOpen">
            <Plus :size="20" />
          </UiButton>
        <textarea
            id="analysis-input" data-testid="chat-input"
            v-model="input"
            aria-label="输入问题" :placeholder="hitl ? '处理上方确认后可继续提问' : '请输入你的问题…'"
            @keydown="handleKeydown"
            @focus="keepMobileInputVisible"
            @input="analysisDraftOpen = true; keepMobileInputVisible()"
            :disabled="loading || !!hitl"
            :rows="input.length > 100 || input.includes('\n') ? 6 : input.length > 12 ? 3 : 1"
          />
          <div v-if="!loading && !hitl" class="ask-tools">
            <UiButton v-if="analysisTemplate" variant="ghost" data-testid="template-pick-documents" @click="sourcePicker = 'documents'">
              <Paperclip :size="18" aria-hidden="true" /><span>选择文档</span>
            </UiButton>
            <UiButton v-else-if="!activeWeeklyDraft" variant="ghost" type="button" aria-label="选择文档" title="选择文档" @click="router?.push({ name: 'feed', query: { tab: 'docs' } })">
              <FileText :size="18" aria-hidden="true" /><span>选择文档</span>
            </UiButton>
            <UiButton variant="ghost" aria-label="选择数据" title="选择数据" v-if="access.canAnalyze && !analysisTemplate && !activeWeeklyDraft" type="button" @click="router?.push({ name: 'feed', query: { tab: 'data' } })">
              <Table2 :size="18" aria-hidden="true" /><span>选择数据</span>
            </UiButton>
            <UiButton variant="ghost" v-if="access.canAnalyze" type="button" aria-controls="question-settings" :aria-label="settingsOpen ? '收起设置' : '设置'" title="任务设置"
              :aria-expanded="settingsOpen" @click="settingsOpen = !settingsOpen">
              <SlidersHorizontal :size="18" aria-hidden="true" /><span>{{ settingsOpen ? '收起设置' : '设置' }}</span>
            </UiButton>
          </div>
          <div v-if="cancelPhase === 'confirm'" class="cancel-confirm" data-testid="chat-cancel-confirm">
            <span class="cancel-confirm-text">中断后将停止接收回答，并请求取消后续处理。已完成的操作不会撤销。待确认的操作仍需单独处理。</span>
            <UiButton class="send-pill danger" variant="danger" data-testid="chat-cancel-confirm-yes" @click="confirmCancel">确认中断</UiButton>
            <UiButton class="send-pill ghost" variant="ghost" data-testid="chat-cancel-confirm-no" @click="cancelPhase = 'idle'">返回</UiButton>
          </div>
          <UiButton
            v-else-if="loading && !hitl && !contextTurn?.msg.queue"
            class="send-pill cancel-generation"
            variant="danger"
            data-testid="chat-cancel"
            :loading="cancelPhase === 'sending'"
            @click="requestCancel"
          >{{ cancelPhase === 'sending' ? '正在停止' : '中断本次回答' }}</UiButton>
          <!-- 忙碌态由原语处理；周报改动在通过核对后才可发送。 -->
          <UiButton
            v-else
            class="send-pill"
            variant="primary"
            data-testid="chat-send" aria-label="发送"
            :disabled="!!hitl || !input.trim() || Boolean(weeklyReview) || pdfLaneMismatch"
            :loading="loading"
            @click="send()"
          >
            <component :is="analysisTemplate || messages.length ? Send : ArrowUp" :size="18" aria-hidden="true" /><span>发送</span>
          </UiButton>
        </div>
        <p v-if="analysisTemplate && !messages.length" class="question-task__hint"><Info :size="16" aria-hidden="true" />返回后，原对话中的草稿会保留。</p>
        </div>
        <p v-if="activeTurnStatus" class="input-footer turn-status" role="status" data-testid="ask-turn-status">{{ activeTurnStatus }}</p>
      </div>
    </div>
    <NumberSource v-if="numberSource" :target="numberSource" @close="closeNumber" />
    <DocumentPreviewModal
      :key="previewAccessKey"
      :open="preview.open"
      :filename="preview.filename"
      :document-version="preview.error ? null : preview.version || null"
      :page-number="preview.pageNumber"
      :text-location-notice="preview.textLocationNotice"
      :kind="preview.kind"
      :text="preview.text"
      :blob-url="preview.blobUrl"
      :loading="preview.loading"
      :error="preview.error"
      :truncated="preview.truncated"
      :row-scope="preview.rowScope"
      @close="closeSourcePreview"
      @download="downloadSourcedFile"
    >
      <template v-if="preview.weeklySession && preview.version && !preview.loading && !preview.error" #actions>
        <UiButton variant="primary" size="sm" data-testid="weekly-use-policy" @click="useWeeklyPreview">
          本周使用第 {{ preview.version }} 版
        </UiButton>
      </template>
    </DocumentPreviewModal>
  </div>
  <AnalysisContext v-if="hasChatEvidence" v-show="evidenceOpen" :selected-data="activeDataFilename" :reference-documents="referenceDocuments"
    :calculations="contextCalculations" :calculation-status="contextCalculationStatus"
    :has-recorded-request="Boolean(turnIdOf(contextAnalysisTurn?.msg))"
    :reuse-disabled="Boolean(hitl) || reuseBusy || Boolean(input.trim())" :reuse-status="reuseStatus"
    @reuse="reuseAnalysis" @weekly-reuse="row => reuseAnalysis(row, true)"
    @remove-reference="removeReferenceDocument" @clear-references="clearReferenceDocuments"
    :origin="contextOrigin"
    :used-data="contextUsedData" :recorded-data="contextRecordedData" :sources="contextSources" :source-face="contextSourceFace" :scope="contextScope" :loading="loading" :has-answer="contextHasAnswer"
    @preview="openSourcePreview" @goto="router?.push(typeof $event === 'string' ? { name: $event } : $event)"
    @focus="focusQuestion"
    @report="requestContextReport"
  />
  </div>
  </section>
</template>

<style scoped>
/* ===== 整体布局 ===== */
.chat-layout {
  flex: 1;
  display: flex;
  height: 100%;
  overflow: hidden;
}

/* ===== 会话侧边栏 ===== */
.session-sidebar {
  width: 200px;
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  border-right: 1px solid rgba(0,0,0,0.06);
  background: rgba(248,249,252,0.9);
  transition: width 0.25s ease;
  overflow: hidden;
}
.session-sidebar.collapsed {
  width: 32px;
}
.session-sidebar.collapsed .sidebar-hd {
  flex-direction: column;
  padding: 10px 0;
}

.sidebar-hd {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 12px 8px;
  flex-shrink: 0;
}
/* 收起时：toggle 居中 */
.session-sidebar.collapsed .sidebar-hd {
  justify-content: center;
  padding: 10px 4px;
}
.sidebar-title {
  font-size: 13px;
  font-weight: 600;
  color: #303133;
  white-space: nowrap;
}
.sidebar-toggle {
  background: none;
  border: none;
  cursor: pointer;
  font-size: 11px;
  color: #909399;
  padding: 4px 6px;
  border-radius: 4px;
  flex-shrink: 0;
}
.sidebar-toggle:hover { color: #409eff; background: rgba(64,158,255,0.08); }

.history-restore {
  flex: none;
  padding: 10px 14px max(12px, env(safe-area-inset-bottom));
  border-top: 1px solid #e0e8f4;
}
.history-restore p { margin: 0 0 7px; color: #526583; font-size: 13px; line-height: 1.5; }
.history-restore p[data-tone="warn"] { color: #a1391e; }
.history-restore .ui-button { width: 100%; min-height: 38px; color: #2054b8; }
@media (max-width: 620px) { .history-restore .ui-button { min-height: 44px; } }

.session-list {
  flex: 1;
  overflow-y: auto;
  padding: 0 6px;
}

.session-list::-webkit-scrollbar { width: 3px; }
.session-list::-webkit-scrollbar-thumb { background: #d0d5dd; border-radius: 3px; }

.session-item {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 10px;
  border-radius: 8px;
  margin-bottom: 2px;
  cursor: pointer;
  transition: all 0.15s;
  border: 1px solid transparent;
}
.session-item:hover { background: rgba(64,158,255,0.04); }
.session-item.active {
  background: rgba(64,158,255,0.08);
  border-color: rgba(64,158,255,0.15);
}

.session-info {
  flex: 1;
  min-width: 0;
}
.question-scope {
  font-size: var(--t-sm);
  color: var(--text-2);
  margin: 8px 0 0;
  overflow-wrap: anywhere;
}
.session-title {
  font-size: 12px;
  font-weight: 500;
  color: #303133;
  white-space: normal;
  overflow-wrap: anywhere;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  text-overflow: ellipsis;
}
.session-meta {
  font-size: 10px;
  color: #c0c4cc;
  margin-top: 2px;
}

.session-del {
  background: none;
  border: none;
  color: #c0c4cc;
  cursor: pointer;
  font-size: 11px;
  padding: 3px 5px;
  border-radius: 4px;
  flex-shrink: 0;
  opacity: 0;
  transition: all 0.15s;
}
.session-item:hover .session-del { opacity: 1; }
.session-del:hover { color: #f56c6c; background: rgba(245,108,108,0.08); }

/* ===== 聊天面板 ===== */
.chat-panel {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
}

/* ===== 顶栏 ===== */
.chat-topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 24px;
  height: 56px;
  background: rgba(255,255,255,0.7);
  backdrop-filter: blur(8px);
  border-bottom: 1px solid rgba(0,0,0,0.04);
  flex-shrink: 0;
}
.chat-topbar-left { display: flex; align-items: center; gap: 8px; }
.chat-dot {
  width: 8px; height: 8px; border-radius: 50%;
  background: var(--muted);
}
.chat-dot--ready {
  background: var(--green);
  box-shadow: 0 0 6px var(--green);
}
.chat-dot--down { background: var(--amber); }
.model-route { display: block; margin-bottom: 6px; color: var(--text-secondary, #52647d); overflow-wrap: anywhere; }
.chat-title { font-size: 15px; font-weight: 600; }

.model-status {
  padding: 6px 16px;
  border-radius: 20px;
  font-size: 12px;
  font-weight: 500;
  color: var(--muted);
  border: 1px solid var(--line);
}
.model-status--ready { color: var(--green); }
.model-status--down {
  color: var(--amber);
  border-color: var(--amber);
}

.model-degraded-notice {
  padding: 8px 24px;
  font-size: 12px;
  line-height: 1.6;
  color: var(--amber);
  border-top: 1px solid var(--line);
  border-bottom: 1px solid var(--line);
}

/* ===== 消息区 ===== */
.chat-messages {
  flex: 1;
  overflow-y: auto;
  padding: 24px;
}
.chat-messages::-webkit-scrollbar { width: 5px; }
.chat-messages::-webkit-scrollbar-thumb { background: #d0d5dd; border-radius: 5px; }

/* R174 · 深链那一句与「就是这一轮」那枚标记：只借 theme.css 既有令牌，零裸色值。 */
.deep-link-note {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--s-2);
  margin: 0 0 var(--s-2);
  padding: var(--s-2) var(--s-3);
  border: 1px solid var(--line);
  border-left: 3px solid var(--muted);
  border-radius: var(--radius-sm);
  color: var(--ink-soft);
  font-size: var(--t-xs);
  line-height: 1.6;
}

.deep-link-note[data-tone='error'] {
  border-left-color: var(--danger);
}

.deep-link-note[data-tone='warn'] {
  border-left-color: var(--warning);
}

.deep-link-note[data-tone='info'] {
  border-left-color: var(--cyan);
}

/* R268 · 只加选择器别名，一条声明都不新增：色值棘轮（lint:colors 的 148）不动。 */
.face-pill,
.deep-link-retry {
  padding: var(--s-1) var(--s-2);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  background: var(--surface-3);
  color: var(--text);
  font-size: var(--t-xs);
  cursor: pointer;
}

.deep-link-badge {
  margin: 0 0 var(--s-1);
  color: var(--muted);
  font-size: var(--t-xs);
}

.msg-row.is-deep-target .msg-bubble {
  outline: 2px solid var(--accent);
}

/* ===== 欢迎页 ===== */
.welcome-screen {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 100%;
  position: relative;
}
.welcome-glow {
  position: absolute;
  top: 50%; left: 50%;
  transform: translate(-50%, -50%);
  width: 400px; height: 400px;
  background: radial-gradient(circle, rgba(64,158,255,0.08) 0%, transparent 70%);
  pointer-events: none;
}
.welcome-card { text-align: center; position: relative; }
.wc-icon {
  font-size: 52px;
  margin-bottom: 12px;
  animation: float 3s ease-in-out infinite;
}
@keyframes float {
  0%, 100% { transform: translateY(0); }
  50% { transform: translateY(-8px); }
}
.welcome-card h1 {
  font-size: 28px; font-weight: 700;
  background: linear-gradient(135deg, #1a1a2e, #409eff);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  margin-bottom: 6px;
}
.wc-sub { font-size: 14px; color: #909399; margin-bottom: 32px; }
.wc-features { display: flex; flex-direction: column; gap: 12px; margin-bottom: 28px; }
.wc-feat {
  display: flex; align-items: center; gap: 10px;
  padding: 12px 20px;
  background: rgba(255,255,255,0.8);
  border-radius: 10px;
  border: 1px solid rgba(0,0,0,0.04);
  font-size: 14px; color: #303133;
}
.wc-feat-icon { font-size: 18px; }

/* ===== 消息行 ===== */
.msg-row {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  margin-bottom: 24px;
  max-width: 85%;
}
.msg-row.assistant { align-self: flex-start; }
.msg-row.user { margin-left: auto; flex-direction: row-reverse; }

.msg-avatar {
  width: 36px; height: 36px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 18px;
  flex-shrink: 0;
}
.msg-avatar.ai { background: linear-gradient(135deg, #e8f4fd, #d4e9ff); }
.msg-avatar.user { background: linear-gradient(135deg, #409eff, #66b1ff); }

.msg-bubble-wrap { flex: 1; min-width: 0; }
.msg-bubble {
  padding: 12px 18px;
  border-radius: 16px;
  font-size: 14px;
  line-height: 1.7;
  word-break: break-word;
}
.msg-bubble.assistant {
  background: #fff;
  border: 1px solid rgba(0,0,0,0.05);
  border-top-left-radius: 4px;
  box-shadow: 0 1px 4px rgba(0,0,0,0.03);
}
.msg-bubble.user {
  background: linear-gradient(135deg, #409eff, #3a8ee6);
  color: #fff;
  border-top-right-radius: 4px;
}

/* ===== 打字动画 ===== */
.turn-status { margin: 8px 0 0; color: #52627a; font-size: 13px; }
.typing-dots { display: flex; gap: 4px; padding: 4px 0; }
.typing-dots span {
  width: 6px; height: 6px;
  border-radius: 50%;
  background: #909399;
  animation: dotBounce 1.4s infinite both;
}
.typing-dots span:nth-child(2) { animation-delay: 0.2s; }
.typing-dots span:nth-child(3) { animation-delay: 0.4s; }
@keyframes dotBounce {
  0%, 80%, 100% { transform: scale(0.6); opacity: 0.3; }
  40% { transform: scale(1); opacity: 1; }
}

/* ===== 进度卡片 ===== */
.steps-bar { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 10px; }
.step-card {
  display: flex; align-items: center; gap: 6px;
  padding: 6px 12px;
  border-radius: 8px;
  font-size: 12px;
  border: 1px solid #e4e7ed;
  background: #fafbfc;
  transition: all 0.3s ease;
}
.step-card.running {
  border-color: #409eff;
  background: rgba(64,158,255,0.04);
  box-shadow: 0 0 0 2px rgba(64,158,255,0.12);
  animation: stepPulse 2s ease-in-out infinite;
}
.step-card.completed, .step-card.success {
  border-color: #b3e19d;
  background: rgba(103,194,58,0.04);
}
.step-card.failed { border-color: var(--danger); }
.step-card.cancelled, .step-card.rejected, .step-card.refused { border-color: var(--muted); }
.step-outcome { color: var(--ink-soft); }
@keyframes stepPulse {
  0%, 100% { box-shadow: 0 0 0 2px rgba(64,158,255,0.12); }
  50% { box-shadow: 0 0 0 4px rgba(64,158,255,0.06); }
}
.step-icon { font-size: 13px; flex-shrink: 0; }
.step-card.running .step-icon { animation: spin 1.5s linear infinite; }
.step-label { color: #303133; font-weight: 500; white-space: nowrap; }
.step-time { font-size: 11px; color: #909399; flex-shrink: 0; }
.step-time.pulse { color: #409eff; animation: dotPulse 0.8s ease-in-out infinite; }
@keyframes dotPulse {
  0%, 100% { opacity: 0.4; }
  50% { opacity: 1; }
}

/* ===== Markdown 样式 ===== */
.msg-content :deep(.code-block) {
  background: #1a1a2e;
  border-radius: 8px;
  margin: 10px 0;
  overflow: hidden;
}
.msg-content :deep(.code-lang) {
  padding: 6px 14px;
  font-size: 11px;
  color: #8899aa;
  text-transform: uppercase;
  letter-spacing: 1px;
  border-bottom: 1px solid rgba(255,255,255,0.06);
}
.msg-content :deep(.code-block pre) { padding: 14px; overflow-x: auto; margin: 0; }
.msg-content :deep(.code-block code) {
  font-family: 'Cascadia Code', 'Fira Code', 'Consolas', monospace;
  font-size: 13px; color: #f2f6ff; line-height: 1.6;
  white-space: pre-wrap; overflow-wrap: anywhere;
}
.msg-content :deep(code) {
  font-family: 'Cascadia Code', 'Fira Code', 'Consolas', monospace;
  font-size: 13px;
  background: rgba(0,0,0,0.05);
  padding: 2px 6px;
  border-radius: 4px;
  color: #e43;
}
.msg-content :deep(blockquote) {
  border-left: 3px solid #409eff;
  padding: 8px 14px;
  margin: 8px 0;
  background: rgba(64,158,255,0.04);
  border-radius: 0 6px 6px 0;
  color: #606266;
}
.msg-content :deep(li) { margin: 4px 0 4px 20px; }
.msg-content :deep(h1), .msg-content :deep(h2) { font-size: 16px; }
.msg-content :deep(h3), .msg-content :deep(h4) { font-size: 15px; }
.msg-content :deep(h5), .msg-content :deep(h6) { font-size: 14px; }
.msg-content :deep(h1), .msg-content :deep(h2), .msg-content :deep(h3),
.msg-content :deep(h4), .msg-content :deep(h5), .msg-content :deep(h6) {
  /* 字色跟着气泡走：这一屏是深色底，写死深色字＝标题直接看不见（16:0x 现读那张屏）。 */
  margin: 12px 0 6px; font-weight: 700; color: inherit; line-height: 1.5;
}
.msg-content :deep(.md-table-scroll) {
  max-width: 100%;
  overflow-x: auto;
  margin: 8px 0;
}
.msg-content :deep(.md-table-scroll:focus-visible) {
  outline: 2px solid var(--accent);
  outline-offset: -2px;
}
.chat-studio .weekly-change details .msg-content {
  max-height: none;
  overflow: visible;
}
.weekly-change details .msg-content :deep(.md-table-scroll),
.msg-content :deep(.md-table-scroll:has(tr:nth-child(10) .answer-number)) {
  max-height: 35dvh;
  overflow: auto;
  scroll-padding-top: 42px;
}
.weekly-change details .msg-content :deep(.md-table thead th),
.msg-content :deep(.md-table:has(tr:nth-child(10) .answer-number) thead th) {
  position: sticky;
  top: 0;
  z-index: 1;
  background: #f1f6ff;
  box-shadow: 0 1px #d9e4f6;
}
@media (max-width: 600px) {
  .weekly-change details .msg-content :deep(.md-table th:nth-child(2):last-child) {
    white-space: normal;
  }
  .msg-content :deep(.md-table td .answer-number) { min-height: 30px; min-width: 30px; }
}
.msg-content :deep(.md-table) {
  border-collapse: collapse; width: 100%; font-size: 13px;
}
.msg-content :deep(.md-table th), .msg-content :deep(.md-table td) {
  border: 1px solid #e2e8f0; padding: 6px 10px; text-align: left; vertical-align: top;
}
.msg-content :deep(.md-table th) {
  background: rgba(127, 127, 127, 0.18); font-weight: 600; color: inherit;
}
@media (max-width: 600px) {
  .msg-content :deep(.md-table th), .msg-content :deep(.md-table td) {
    white-space: nowrap; padding-inline: 6px;
  }
  .msg-content :deep(.md-table td:last-child) {
    max-width: 12rem;
    white-space: normal;
  }
  .msg-content :deep(.md-table:has(td:nth-child(3):last-child .answer-number) th:nth-child(2)) {
    white-space: normal;
  }
}
.msg-content :deep(.answer-number) {
  white-space: nowrap;
  border: 0; padding: 0 2px; margin: 0; color: var(--accent); font: inherit; font-weight: 700;
  text-decoration: underline dashed; text-underline-offset: 4px; cursor: pointer;
  background: transparent; border-radius: 4px; font-variant-numeric: tabular-nums;
}
.msg-content :deep(.answer-number:hover), .msg-content :deep(.answer-number:focus-visible) {
  background: color-mix(in srgb, var(--accent) 10%, transparent); text-decoration-style: solid;
}
.msg-content :deep(b) { font-weight: 600; color: #1a1a2e; }

/* ===== 输入区 ===== */
.analysis-template-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 8px;
}

.chat-input-bar {
  padding: 16px 24px 12px;
  background: rgba(255,255,255,0.7);
  backdrop-filter: blur(8px);
  border-top: 1px solid rgba(0,0,0,0.04);
  flex-shrink: 0;
}
.input-wrapper {
  display: flex;
  gap: 10px;
  background: #fff;
  border: 1px solid #e4e7ed;
  border-radius: 14px;
  padding: 8px 8px 8px 18px;
  transition: all 0.2s;
  align-items: flex-end;
}
.input-wrapper:focus-within {
  border-color: #409eff;
  box-shadow: 0 0 0 3px rgba(64,158,255,0.08);
}
.app-root .assistant-task.chat-studio.has-conversation .analysis-draft .input-wrapper [data-testid="chat-send"] :deep(svg) {
  display: block;
}
.input-wrapper textarea {
  flex: 1;
  field-sizing: content;
  overflow-y: auto;
  border: none;
  outline: none;
  font-size: 14px;
  line-height: 1.5;
  resize: none;
  padding: 6px 0;
  font-family: inherit;
  max-height: 120px;
}
.send-pill {
  width: 40px; height: 40px;
  border: none;
  background: linear-gradient(135deg, #409eff, #3a8ee6);
  color: #fff;
  border-radius: 10px;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.2s;
  flex-shrink: 0;
}
.send-pill:hover {
  background: linear-gradient(135deg, #66b1ff, #409eff);
  box-shadow: 0 4px 12px rgba(64,158,255,0.3);
  transform: scale(1.05);
}
.send-pill:disabled {
  background: #c8d6e5;
  box-shadow: none;
  cursor: not-allowed;
  transform: none;
}
.mini-spinner {
  width: 14px; height: 14px;
  border: 2px solid rgba(255,255,255,0.3);
  border-top-color: #fff;
  border-radius: 50%;
  animation: spin 0.6s linear infinite;
}
.input-footer {
  text-align: center;
  font-size: 11px;
  color: #c0c4cc;
  margin-top: 8px;
}

/* ===== HITL 确认栏 ===== */
.hitl-bar {
  display: flex;
  justify-content: flex-start;
  padding: 0 0 12px 46px;
}
.history-notice {
  display: flex;
  align-items: flex-start;
  gap: 4px;
  margin: 8px 12px;
  padding: 10px;
  font-size: 13px;
  line-height: 1.6;
  overflow-wrap: anywhere;
  color: var(--text);
  background: var(--surface-1);
  border: 1px solid var(--line);
  border-radius: 10px;
}
.history-notice.has-error { border-inline-start: 3px solid var(--warning); }
.history-notice span { flex: 1; min-width: 0; }
.hitl-card {
  box-sizing: border-box;
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  align-items: start;
  gap: 12px;
  width: min(100%, 600px);
  min-width: 0;
  padding: 18px;
  border: 1px solid var(--line);
  border-radius: 14px;
  background: color-mix(in srgb, var(--primary, #3169f2) 8%, transparent);
}
.hitl-icon { color: var(--primary, #3169f2); }
.hitl-text { display: grid; gap: 6px; font-size: 14px; line-height: 1.5; overflow-wrap: anywhere; color: var(--ink-soft); }
.hitl-text b { font-size: 16px; color: var(--text); }
.decision-file { display: flex; gap: 8px; align-items: center; padding: 8px 10px; border-radius: 8px; background: var(--surface-1); }
.decision-file svg { flex-shrink: 0; }
.hitl-actions { display: flex; grid-column: 1 / -1; justify-content: flex-end; gap: 10px; }
.hitl-actions .hitl-btn { min-width: 88px; }
@keyframes decisionRotate { to { transform: rotate(360deg); } }
@media (prefers-reduced-motion: no-preference) {
  .decision-spin { animation: decisionRotate 1.4s linear infinite; }
}

@media (max-width: 760px) {
  .hitl-bar { padding: 0 0 12px; }
  .hitl-card {
    box-sizing: border-box;
    display: grid;
    grid-template-columns: auto minmax(0, 1fr);
    width: 100%;
    gap: 10px 12px;
    padding: 14px;
  }
  .hitl-text { overflow-wrap: anywhere; }
  .hitl-actions {
    grid-column: 1 / -1;
    width: 100%;
    flex-wrap: wrap;
  }
  .hitl-actions > .ui-button { flex: 1 1 auto; min-height: 44px; }
}

/* ===== 消息动画 ===== */
.msg-enter-active { transition: all 0.35s ease; }
.msg-enter-from { opacity: 0; transform: translateY(12px); }
.msg-move { transition: transform 0.3s ease; }

.chat-layout,
.chat-panel {
  color: var(--text);
}

.session-sidebar {
  background: rgba(13, 20, 34, .78);
  border-right-color: var(--line);
}

.sidebar-title,
.session-title,
.chat-title,
.step-label,
.msg-content :deep(b) {
  color: var(--text);
}

.sidebar-toggle,
.session-meta,
.model-status,
.input-footer,
.step-time {
  color: var(--muted);
}

.sidebar-toggle:hover,
.session-item:hover {
  color: var(--cyan);
  background: rgba(53, 211, 200, .08);
}

.session-item.active {
  border-color: rgba(53, 211, 200, .36);
  color: var(--cyan);
  background: rgba(53, 211, 200, .08);
}

.chat-topbar,
.chat-input-bar {
  background: rgba(13, 20, 34, .86);
  border-color: var(--line);
}

.model-status {
  background: rgba(101, 212, 154, .08);
  border-color: rgba(101, 212, 154, .22);
  color: var(--green);
}

.chat-messages {
  background:
    radial-gradient(circle at 60% 18%, rgba(106, 140, 255, .08), transparent 30rem),
    transparent;
}

.wc-sub {
  color: var(--muted);
}

.welcome-card h1 {
  background: linear-gradient(135deg, #f0f4fb, var(--cyan));
  -webkit-background-clip: text;
}

.wc-feat {
  background: rgba(17, 27, 44, .82);
  border-color: var(--line);
  color: var(--ink-soft);
}

.msg-bubble.assistant {
  background: rgba(17, 27, 44, .9);
  border-color: var(--line);
  box-shadow: 0 12px 30px rgba(0, 0, 0, .16);
}

.msg-avatar.ai {
  background: linear-gradient(135deg, rgba(53, 211, 200, .28), rgba(106, 140, 255, .28));
}

.msg-avatar.user {
  background: linear-gradient(135deg, var(--blue), var(--violet));
}

.step-card {
  border-color: var(--line);
  background: rgba(255, 255, 255, .035);
}

.step-card.running {
  border-color: rgba(106, 140, 255, .62);
  background: rgba(106, 140, 255, .1);
}

.step-card.done {
  border-color: rgba(101, 212, 154, .4);
  background: rgba(101, 212, 154, .08);
}

.msg-content :deep(code) {
  background: rgba(255, 255, 255, .08);
  color: #9de9df;
}

.msg-content :deep(blockquote) {
  color: var(--ink-soft);
  border-left-color: var(--cyan);
  background: rgba(53, 211, 200, .06);
}

.input-wrapper {
  background: #111b2c;
  border-color: var(--line-strong);
}

.input-wrapper textarea {
  color: var(--text);
}

.input-wrapper textarea::placeholder {
  color: var(--muted);
}

.send-pill {
  background: linear-gradient(135deg, var(--blue), var(--violet));
}

.send-pill:disabled {
  background: rgba(157, 178, 207, .2);
}

/* 中断本次回答的二次确认与结果提示：文字按钮不能沿用 40x40 图标胶囊 */
.pdf-lane-hint {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 12px;
  padding: 10px 12px;
  margin-bottom: 8px;
  background: #fff8ec;
  color: #804500;
  border: 1px solid #f5d9ac;
  border-radius: 8px;
  font-size: 14px;
  line-height: 1.5;
}
.pdf-lane-hint > span { flex: 1 1 210px; }
@media (max-width: 600px) {
  .pdf-lane-hint { gap: 6px; }
  .pdf-lane-hint > span { flex-basis: 100%; }
  .pdf-lane-hint .ui-button { flex: 1; min-height: 40px; padding-inline: 6px; }
}
.stream-note {
  margin: 0 0 6px;
  font-size: 12px;
  line-height: 1.5;
  color: #9eacc1;
}
.stream-note.warn { color: #e6a23c; }
.hitl-card.interrupted { border-color: rgba(230, 162, 60, .55); }
.hitl-note { color: #e6a23c; font-size: 12px; }
.cancel-confirm { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.cancel-confirm-text { font-size: 12px; color: #e6a23c; line-height: 1.5; }
.send-pill.cancel-generation,
.send-pill.danger,
.send-pill.ghost {
  width: auto;
  min-width: 40px;
  padding: 0 14px;
  font-size: 12px;
  font-family: inherit;
  white-space: nowrap;
}
.send-pill.cancel-generation { background: #f56c6c; }
.send-pill.danger { background: #f56c6c; }
.send-pill.danger:hover { background: #f78c8c; }
.send-pill.ghost {
  background: transparent;
  border: 1px solid rgba(157, 178, 207, .34);
  color: #9eacc1;
}
.send-pill.ghost:hover {
  background: rgba(157, 178, 207, .12);
  transform: none;
}

/* R150 · 三张脸的容器。色值纪律：这里一个新裸色都不写，全部借 theme.css 的 token——
   lint:colors 的告警数此刻正好顶在 334 条预算上，多一条 CI 当场红。需要新 token 走回执具名上报。 */
.face-stack {
  display: flex;
  flex-direction: column;
  gap: var(--s-1);
  margin-top: var(--s-2);
}

.face-unseen {
  margin: 0;
  padding: var(--s-1) var(--s-2);
  border: 1px dashed var(--border-2);
  border-radius: var(--r-sm);
  font-size: var(--t-xs);
  color: var(--text-3);
}
/* ===== R141 · 档位选择器与生效读数 =====
   一条裸色值都不写：色值预算 148 是上限，多一条 CI 当场红；这里全部走 theme.css 的 token。 */
.lane-bar {
  display: flex;
  align-items: center;
  gap: var(--s-2);
  margin-bottom: var(--s-2);
  flex-wrap: wrap;
}
.lane-label {
  font-size: var(--t-xs);
  color: var(--text-3);
}
.lane-picker {
  font-size: var(--t-xs);
  color: var(--text-2);
  background: var(--surface-2);
  border: 1px solid var(--border-2);
  border-radius: var(--r-sm);
  padding: var(--s-1) var(--s-2);
}
.lane-promise {
  font-size: var(--t-xs);
  color: var(--text-3);
}
.metric-binding-setting {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--s-2);
  min-width: 0;
  margin: 0 0 var(--s-2);
  overflow-wrap: anywhere;
  font-size: var(--t-xs);
  color: var(--text-2);
}
.runtime-face {
  margin: 0;
}

/* R458 · 「再看一次」贴在上一串降级脸的同一格里：间距与字号全走 token，色一枚裸值都不添。 */
.runtime-recheck {
  display: flex;
  align-items: center;
  gap: var(--s-2);
  padding: var(--s-2) 24px;
  border-bottom: 1px solid var(--line);
}
.runtime-recheck-face {
  margin: 0;
  font-size: var(--t-xs);
  color: var(--text-3);
}
.runtime-recheck-face[data-tone='warn'] {
  color: var(--amber);
}

.lane-readout {
  margin: 0;
  padding: var(--s-1) var(--s-2);
  border: 1px dashed var(--border-2);
  border-radius: var(--r-sm);
  font-size: var(--t-xs);
  color: var(--text-3);
}
</style>

<style scoped>
.search-picks { display:flex; flex-wrap:wrap; align-items:center; gap:6px; padding:8px; background:var(--bg-panel-2); border-radius:10px; overflow-wrap:anywhere; }
.search-picks :deep(.ui-button) { max-width:100%; white-space:normal; }
.current-table { display:flex; width:100%; align-items:center; gap:6px; border:0; border-radius:8px; padding:9px 10px; background:var(--surface-3); color:var(--accent); font:inherit; font-size:.85rem; cursor:pointer; }
.current-table span { flex:1; color:var(--text-1); text-align:start; overflow:hidden; white-space:nowrap; text-overflow:ellipsis; }
.close-task-settings { margin-inline-start:auto; }
.metric-choice { display: grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,18rem),1fr)); gap: .55rem; padding: .6rem; }
.metric-choice > strong,.metric-choice > :last-child { grid-column:1/-1; }
@media(max-width:600px) {
  .metric-choice { padding: .25rem; font-size: .88rem; gap: .35rem; }
  .metric-choice .metric-option { padding: .55rem; }
}
.metric-choice .metric-option { display: grid; gap: .3rem; padding: .8rem; color: var(--text-1); text-align: left; font: inherit; cursor: pointer; overflow-wrap: anywhere; border: 1px solid var(--line); border-radius: .7rem; background: var(--surface-1); }
.metric-choice .metric-option :deep(.ui-button__label) { display: grid; gap: .3rem; white-space: normal; }
.metric-choice button:hover { border-color: var(--accent); }
.metric-choice small { color: var(--text-2); }
</style>

<style>
@import './chat-studio.css';
.chat-studio .assistant-task__head { container-type: inline-size; }
@container (max-width: 700px) {
  .app-root .assistant-task.chat-studio .assistant-task__tools { gap: 2px; }
  .app-root .assistant-task.chat-studio .assistant-task__tools .ui-button { padding-inline: 6px; min-height: 44px; font-size: 13px; }
  .chat-studio .assistant-task__tools .assistant-model-status { order: 1; flex-basis: 100%; }
  .chat-studio .assistant-task__tools :is([data-testid="workspace-search"],[data-testid="sidebar-toggle"],[data-testid="new-session"]) svg { display: none; }
}
@media (max-width: 450px) {
  .app-root .assistant-task.chat-studio .assistant-task__head { gap: 4px; }
  .app-root .assistant-task.chat-studio .assistant-task__tools .ui-button { min-width: 44px; padding-inline: 4px; }
}
@media (max-width: 355px) {
  .app-root .assistant-task.chat-studio .assistant-task__tools .ui-button { padding-inline: 2px; }
}
</style>
