<!--
  异常与告警（W7 起接真告警链 · 看板 §4F.5 裁定 (c) 的前端半边；R271 补上「看到了能就地办完」那半条）

  这一页原先是一台「客户端自问自答」的演示机：五格手填阈值 + 三行写死在前端常量里的编造数值，
  POST /insights/detect 只对送上去的 rows 做算术，不查库（后端 R14 未落地），
  于是屏上的「待关注 N 条」既不是告警也不是异常。现在整条链路换成服务端真端点：
    GET    /alerts              触发中的告警（后端 LIMIT 100）
    GET    /alerts/rules        已登记的规则
    POST   /alerts/rules        新增一条
    DELETE /alerts/rules/{id}   删除一条（两步确认）
    POST   /alerts/check        手动巡检一次（会写库并发通知，所以只有人手点才发）
    POST   /alerts/{id}/ack     确认：open -> acknowledged，落确认人与确认时间
    POST   /alerts/{id}/close   关闭：open / acknowledged -> closed，closed 是终态
    POST   /alerts/{id}/assign  转派：只换处置人、不动状态；请求体只有目标用户名一格

  四张脸必须分开（R1 裁定 (c)：后端零改动，GET /alerts 对 staff 保持 403）：
    401 -> 登录状态已失效        403 -> 这个账号没有查看告警的权限（并说明去哪申请）
    200 空 -> 当前没有触发中的告警  200 有行 -> 列表
  处置三枚动作另加六张脸，一张都不许顶替另一张：401 登录失效 / 403 没有处置告警的权限 /
  404 这一条读不到 / 409 刚被别人改过 / 400 转派目标不合格 / 剩下的才归「这一件没做完」。
  再加两张：编号读不出来所以请求根本没发，与「写成了但列表读不回来」的降级。
  这八张与上面四张谁也不许顶替谁，判据与话术都在 lib/alerts.js，逐张比对钉在 r271-alert-loop.test.js。
  每一枚处置动作交回的都是**处置之后的那一行**，所以这一屏先让服务端那一行上屏、再按
  GET /alerts 重读一次：刷新后仍看得见是谁、什么时候办的，凭的是读回来的一行，
  不是弹一条提示，也不是前端自己盖的时钟。

  判据与文案都在 lib/alerts.js 里单点实现，本文件只做状态编排与渲染，
  所以「失败被画成空态」这件事不可能在这里再写错一遍。

  从通知等入口带编号进入时，直接读取单条详情。巡检、规则增删与处置仍由人工触发。
-->
<script>
export default { name: 'InsightPanel' }

</script>

<script setup>
import { FilePlus2, Layers, Plus } from 'lucide-vue-next'
import InspectionHistory from './InspectionHistory.vue'
import HistorySearch from './ui/HistorySearch.vue'
import HistoryPages from './ui/HistoryPages.vue'
import RecordFinder from './ui/RecordFinder.vue'
import ProjectRecordRows from './project-graph/ProjectRecordRows.vue'
import OrderReconciliation from './OrderReconciliation.vue'
import InspectionFollowup from './InspectionFollowup.vue'
import { computed, inject, nextTick, onMounted, ref, watch } from 'vue'
import { fromRule } from '../lib/inspectionDraft'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { http, USER_KEY } from '../lib/http'
import RelatedEvidence from './project-graph/RelatedEvidence.vue'
const evidenceId = ref(null)
import { projectGraphLocation } from '../lib/project-graph'
import { datasetVersionLabel } from '../lib/analysis-reuse'
import { useChatArtifactDownload } from '../composables/useChatArtifactDownload'
import { loading as analysisLoading, hitl } from '../lib/sessions'
import {
  operatorLabel,
  ALERT_ACTION_NOTES,
  listRows,
  ALERTS_EMPTY_DESCRIPTION,
  ALERTS_EMPTY_TITLE,
  DISPOSED_BUT_UNREADABLE,
  INVALID_ID_FAILURE,
  RULES_EMPTY_DESCRIPTION,
  RULES_EMPTY_TITLE,
  RULE_OPERATORS,
  advanceRuleDelete,
  advanceTwoStep,
  assigneeError,
  checkOutcomeView,
  createRule,
  disposeAlert,
  disposalFailureView,
  disposalOutcomeView,
  emptyRuleForm,
  faceOf,
  fetchAlert,
  fetchAlertPage,
  fetchRecipients,
  setRuleEnabled,
  fetchAlertAssignees,
  fetchRules,
  mapAlertRow,
  mapRuleRow,
  readFailureView,
  removeRule,
  runCheck,
  shapeFailureView,
  validateRuleForm,
} from '../lib/alerts'
import { UiButton, UiEmptyState, UiErrorState, UiField, UiLoadingState, UiSelect } from './ui'
import AlertPeriodComparison from './AlertPeriodComparison.vue'
import UiSearchSuggestions from './ui/UiSearchSuggestions.vue'
import { sortSuggestions } from '../composables/useSearchSuggestions'

const emit = defineEmits(['ask'])
const route = useRoute()
const router = useRouter()
const incoming = inject('inspectionDraft', null)
const fromAnswer = route?.query?.from === 'answer'
const answer = fromAnswer && incoming?.value
if (fromAnswer && incoming) incoming.value = null
const draftSource = ref(answer || null)
const savedFromAnswer = ref(false)
const serviceTime = value => value ? new Date(value).toLocaleString('zh-CN', {hour12:false, timeZone:'Asia/Shanghai'}) : '未记录'
const alertQuery = computed(() => route?.query?.alert)
const hasAlertTarget = computed(() => alertQuery.value !== undefined)
const serviceDetail = computed(() => hasAlertTarget.value && alerts.value[0]?.runtime)
const analysisBusy = computed(() => analysisLoading.value || Boolean(hitl.value))
const alertDownloads = useChatArtifactDownload()
function alertScope(item) {
  const { filter, period } = item.evidence
  const analysis = item.evidence.comparison || item.evidence.trend ? '' : item.analysis || ''
  if (filter?.startsWith('实际筛选：') && analysis.includes(filter.replace(/。$/, ''))) return ''
  return filter?.startsWith('实际筛选：') ? filter : [period, filter].filter(Boolean).join(' · ')
}
function analyzeAlert(item) {
  if (analysisBusy.value) return
  const rule = rules.value.find(row => row.id === item.ruleId)
  const query = [
    item.evidence?.check_mode
      ? '请仅解释本次巡检的异常明细，按已记录的检查方式核实，勿用全表合计代替。' + item.analysis
      : item.evidence && !item.evidence.metric_definition
      ? `${item.evidence.dimension ? '按' + item.evidence.dimension : ''}汇总${item.evidence.metric}与记录数，分析以下阈值提醒；说明计算事实、需核对资料和处理建议，不生成图表或报告。`
      : '',
    !item.evidence
      ? '请核查以下异常提醒，说明需要补充核对的资料和建议处理步骤。历史提醒未记录原始数据，不推测具体计算或原因。'
      : '',
    item.evidence?.metric_definition
      ? `请解释已记录的观测结果，沿用原计算规则和结果，并列出核对资料和处理建议。观测值：${item.evidence.current} ${item.evidence.unit}；计算规则版本：${item.evidence.metric_definition.definition_version}；公式：${item.evidence.metric_definition.formula}`
      : '',
    `提醒编号：${item.id}；状态：${item.statusLabel}`,
    `提醒内容：${item.message}`,
    item.evidence?.period ? `本次检查的期间：${item.evidence.period}` : '',
    item.evidence?.filter ? `本次检查的筛选：${item.evidence.filter}` : '',
    item.analysis ? `已有分析：${item.analysis}` : '',
    item.createdAt ? `触发时间：${item.createdAt}` : '',
    `所属部门：${item.departmentText}`,
    rule ? `触发规则：${rule.name}；指标：${rule.metricText}；条件：${rule.opLabel} ${rule.thresholdText}` : '',
  ].filter(Boolean).join('\n\n')
  emit('ask', { query, filename: item.evidence?.filename || '', prepare: true, newTask: true,
    origin: { kind: 'alert', id: item.id, title: item.message, versionId: item.evidence?.version_id || '' } })
}

const alerts = ref([])
const alertsLoading = ref(true)
const alertsFailure = ref(null)
const alertHeading = ref(null)
let alertReadVersion = 0
const alertSize = 6
const alertNext = ref(null)
function describeRule(item) {
  return { id: item.id, label: item.name, category: item.enabled ? '已启用' : '已停用',
    detail: [item.metricText, item.opLabel, item.thresholdText, item.options.data_filename, item.options.owner_username, item.options.recipient, item.options.query, item.options.group_by, item.versionPolicyText].join(' ') }
}
function filtersFromRoute(query) {
  return {
    assignee: typeof query?.assignee === 'string' ? query.assignee.trim() : '',
    status: query?.unresolved === 'true' ? 'unresolved' : ['closed','acknowledged','open','review','handling','returned'].includes(query?.state) ? query.state : '',
    q: typeof query?.q === 'string' ? query.q.slice(0, 160) : '',
    offset: /^\d{1,8}$/.test(query?.offset) ? Number(query.offset) : 0,
    oldest: query?.oldest === 'true',
  }
}
function alertQueryParams(filters) {
  return {
    assignee: filters.assignee || undefined,
    unresolved: filters.status === 'unresolved' ? 'true' : undefined,
    state: filters.status && filters.status !== 'unresolved' ? filters.status : undefined,
    q: filters.q || undefined,
    oldest: filters.oldest ? 'true' : undefined,
    offset: filters.offset || undefined,
  }
}
const alertFilterDraft = ref(filtersFromRoute(route?.query))
const alertFilters = ref({ ...alertFilterDraft.value })
const alertListQuery = computed(() => alertQueryParams(alertFilters.value))
const alertFiltersActive = computed(() => !hasAlertTarget.value && Object.values(alertFilters.value).some(Boolean))
const alertStatusFilters = [
  { label: '全部状态', value: '' },
  { label: '仅未结', value: 'unresolved' },
  { label: '还没人处理', value: 'open' },
  { label: '已接手（含复核）', value: 'acknowledged' },
  { label: '处理中', value: 'handling' },
  { label: '待复核', value: 'review' },
  { label: '已退回', value: 'returned' },
  { label: '已关闭', value: 'closed' },
]
async function suggestAlerts(q, signal) {
  const params = { ...alertQueryParams(alertFilterDraft.value), q, offset: 0, limit: 6 }
  const data = await fetchAlertPage(params, signal)
  return data.alerts.map(mapAlertRow).map(item => ({ id: item.id, label: item.message,
    detail: ['编号 ' + item.id, item.statusLabel, item.createdAt, alertOwner(item)].filter(Boolean).join(' · ') }))
}
function showSuggestedAlert(item) {
  router.push({ name: 'insights', query: { ...alertQueryParams({ ...alertFilterDraft.value, offset: 0 }), alert: item.id } })
}

const rules = ref([])
const rulesHeading = ref(null)
const targetedRuleId = computed(() => typeof route?.query?.rule === 'string' ? route.query.rule : '')
const tabs = ['异常事项','巡检任务','执行记录','数据健康']
const section = ref(targetedRuleId.value || fromAnswer ? 1 : 0)
const modes = {row:'每笔', group:'按分组', total:'看合计'}
const recipients = ref([{label:'仅通知我',value:'self'},{label:'所有能查看此异常的人',value:''}])
const recipientsError = ref(false)
async function loadRecipients() {
  try {
    const data = await fetchRecipients()
    recipients.value = [...recipients.value.slice(0,2), ...data.items.map(value => ({value,label:value}))]
    recipientsError.value = false
  } catch { recipientsError.value = true }
}
const intervals = [{label:'仅手动检查',value:0},{label:'每 5 分钟',value:5},{label:'每小时',value:60},{label:'每天一次',value:1440}]
const frequency = item => intervals.find(i => i.value === (item.options.interval_minutes ?? 5))?.label
const grouped = computed(() => ['group','change'].includes(ruleForm.value.checkMode))
const feedback = ref('')
const switching = ref('')
const ruleListKey = ref(0)
const historyOpened = ref(false)
watch(section, index => { if (index >= 2) historyOpened.value = true })
const changeId = ref(0)
const advancedRule = ref(false)
const editor = ref(null)
const listStart = ref(null)
const checkLinks = ref([])
const lastCheck = ref(null)
function showEditor() {
  section.value = 1
  nextTick(() => {
    editor.value?.scrollIntoView({ block:'start' })
    const heading = editor.value?.querySelector('h4')
    if (draftSource.value) heading?.focus({preventScroll:true})
    else editor.value?.querySelector('input')?.focus({preventScroll:true})
  })
}
function setMode(mode) {
  ruleForm.value.checkMode = mode
  ruleForm.value.metricDefinitionId = ''
  ruleForm.value.comparePrevious = false
  ruleForm.value.compareYear = false
  ruleForm.value.weeklyTrend = false
  if (mode === 'row') ruleForm.value.groupBy = ''
  ruleErrors.value = {}
}
async function toggleRule(item) {
  if (switching.value || checking.value) return
  checkOutcome.value = checkFailure.value = null
  switching.value = item.id
  try {
    const data = await setRuleEnabled(item.id, !item.enabled)
    item.enabled = data.enabled
    changeId.value++
    feedback.value = item.name + (data.enabled ? ' 已启用' : ' 已暂停，已开始的检查可能仍会完成。')
  } catch { feedback.value = '无法确认任务状态，请重新加载后核对。' }
  finally { switching.value = '' }
}
function recordFields(record) {
  return Object.entries(record).map(([name,value]) => name + '　' + (value ?? '未填写')).join(' · ')
}
const describeMatch = row => ({id:row.index,label:row.text, category:'',detail:''})
const examples = evidence => evidence.records.map((r,index) => ({index, fields:r, text:recordFields(r)}))
const visibleRules = computed(() => targetedRuleId.value
  ? rules.value.filter(rule => String(rule.id) === targetedRuleId.value)
  : rules.value)
const rulesLoading = ref(true)
const rulesFailure = ref(null)

const checking = ref(false)
const checkOutcome = ref(null)
const checkFailure = ref(null)

const ruleForm = ref(answer ? {...answer.form} : emptyRuleForm())
const pendingTemplate = ref(null)
const hasRuleDraft = computed(() => {
  const defaults = emptyRuleForm()
  return !!draftSource.value || Object.entries(ruleForm.value).some(([key, value]) =>
    key in defaults ? value !== defaults[key] : !!value)
})
const sourceBlocked = computed(() => {
  const source = draftSource.value
  if (!source || dataFilesLoading.value || dataFilesFailure.value) return ''
  if (!selectedDataFile.value) return '原文件已不可用。请取消填写并重新选择有权查看的文件。'
  if (source.version && selectedDataFile.value.version_id !== source.version)
    return '文件已有新版本。请先核对新数据，原条件不会自动用于新版。'
  return ''
})
const canCopyRule = computed(() => !savingRule.value && !dataFilesLoading.value && !dataFilesFailure.value && canManage.value)
function copyRule(item, confirmed = false) {
  const source = fromRule(item)
  if (!source || !canCopyRule.value) return
  if (!confirmed && hasRuleDraft.value) {
    pendingTemplate.value = item
    return
  }
  resetRuleForm()
  draftSource.value = source
  ruleForm.value = { ...source.form }
  showEditor()
}
function cancelDraft() {
  if (savingRule.value) return
  const back = draftSource.value?.origin
  resetRuleForm()
  if (back) router.replace(back)
  else listStart.value?.scrollIntoView({block:'start'})
}
const ruleErrors = ref({})
const savingRule = ref(false)
const ruleSaveFailure = ref(null)
const dataFiles = ref([])
const dataFilesLoading = ref(false)
const dataFilesFailure = ref('')
const ruleVersionStale = ref(false)
const ruleVersionOptions = [
  { value: 'fixed', label: '固定当前版本' },
  { value: 'follow_latest', label: '跟随最新版' },
]

const dataFileOptions = computed(() => [
  ...(ruleForm.value.versionPolicy === 'follow_latest' && ruleForm.value.checkMode==='total' ? [{ value: '', label: '全部授权可见资料' }] : []),
  ...dataFiles.value.map(file => ({
  value: file.filename,
  label: `${file.filename} · ${datasetVersionLabel(file.version_id) || '版次未记录'}`,
}))])
const selectedDataFile = computed(() => dataFiles.value.find(file => file.filename === ruleForm.value.dataFilename) || null)
const columnNames = ref([])
const columnStatus = ref('')
const readingColumns = ref(false)
watch(() => [selectedDataFile.value?.filename,selectedDataFile.value?.version_id], async ([filename,version], prior, cleanup) => {
  columnNames.value = []
  readingColumns.value = false
  columnStatus.value = ''
  if (prior?.[0] && prior[0] !== filename && draftSource.value?.form.dataFilename !== filename) {
    ruleForm.value.metric = ''
    ruleForm.value.groupBy = ''
  }
  if (!filename || !version) return
  const controller = new AbortController()
  cleanup(() => controller.abort())
  readingColumns.value = true
  columnStatus.value = '正在读取所选文件的列名…'
  try {
    const {data} = await http.get('/data-files/' + encodeURIComponent(filename) + '/preview', {
      params:{version_id:version}, signal:controller.signal,
    })
    if (controller.signal.aborted) return
    if (data.version_id !== version || data.filename !== filename || !Array.isArray(data.columns)) throw Error()
    columnNames.value = data.columns.filter(v => typeof v === 'string')
    columnStatus.value = ''
  } catch {
    if (!controller.signal.aborted) columnStatus.value = '无法读取列名，可按文件表头填写。'
  } finally { if (!controller.signal.aborted) readingColumns.value = false }
})
function columnOptions(term, except) {
  const word = (term||'').trim().toLowerCase()
  return sortSuggestions(columnNames.value.filter(x => x!==except && x.toLowerCase().includes(word))
    .map(label => ({label,category:'表头'})),word)
}
const metricDefinitions = ref([])
const metricCatalogLoading = ref(false)
const metricCatalogFailed = ref(false)
let metricCatalogRequest = 0
const applicableRuleMetrics = computed(() => metricDefinitions.value.filter(metric =>
  metric.sharing !== 'authorized' && metric.execution?.supported === true && metric.binding_sha256 && metric.source_scope?.some(scope =>
    scope === selectedDataFile.value?.filename || scope === selectedDataFile.value?.dataset_id,
  ),
))
const selectedRuleMetric = computed(() => applicableRuleMetrics.value.find(
  metric => metric.provenance?.definition_id === ruleForm.value.metricDefinitionId,
))
const ruleMetricOptions = computed(() => [
  { value: '', label: '按数据列合计' },
  ...applicableRuleMetrics.value.map(metric => ({
    value: metric.provenance.definition_id,
    label: metric.metric_name + ' · 版本 ' + metric.definition_version,
  })),
])

async function loadRuleMetricCatalog() {
  const request = ++metricCatalogRequest
  ruleForm.value.metricDefinitionId = ''
  metricDefinitions.value = []
  metricCatalogFailed.value = false
  metricCatalogLoading.value = Boolean(ruleForm.value.dataFilename)
  if (!metricCatalogLoading.value) return
  try {
    const response = await http.get('/semantics/metrics')
    if (request !== metricCatalogRequest) return
    if (!Array.isArray(response.data?.metrics)) throw new Error('指标目录响应不完整')
    metricDefinitions.value = response.data.metrics
  } catch {
    if (request === metricCatalogRequest) metricCatalogFailed.value = true
  } finally {
    if (request === metricCatalogRequest) metricCatalogLoading.value = false
  }
}

watch(() => ruleForm.value.dataFilename, loadRuleMetricCatalog)
for (const field of ['metric','groupBy','query','dataFilename','threshold','name','maxAgeDays']) {
  watch(() => ruleForm.value[field], () => {
    if (ruleErrors.value[field]) delete ruleErrors.value[field]
  })
}

const pendingRuleId = ref('')
const deletingRuleId = ref('')
const ruleDeleteFailure = ref(null)

// 处置三动作（确认 / 关闭 / 指派）的编排态。写成「动作:编号」一枚在飞锁：
// 同一时刻只允许一笔写操作在路上，两下连点不会发出两条 POST。
const disposing = ref('')
// 关闭是终态，所以和删除规则一样按两下：第一次只把「确认关闭？」挪到这一行。
const pendingCloseId = ref('')
const closeNote = ref('')
// 转派草稿与报错按告警编号各记一格，别让上一行填的用户名串到下一行去。
const assignOpen = ref('')
const assignDrafts = ref({})
const assignErrors = ref({})
const assignCandidates = ref([])
const assignStatus = ref('')
let assignSequence = 0
// 回执与失败都挂在「哪一行」上：只画在当前处置过的那一条上。
const actionReceipt = ref(null)
const actionFailure = ref(null)

// 读取失败优先于「空」：拿不到列表说「没有告警」就是 R1(c) 要拆的那条缝。
const alertsFace = computed(() => {
  if (alertsLoading.value) return 'loading'
  if (alertsFailure.value) return alertsFailure.value.face
  return faceOf({ rowCount: alerts.value.length })
})

const rulesFace = computed(() => {
  if (rulesLoading.value) return 'loading'
  if (rulesFailure.value) return rulesFailure.value.face
  return faceOf({ rowCount: rules.value.length })
})

// 读台账、写规则、手动巡检与处置三动作过的是同一项权限：查看被 403 判掉，写操作也不该留成可点的按钮。
const denied = computed(() => alertsFace.value === 'denied')
const canManage = computed(() => !denied.value)
const alertFiltersBusy = computed(() => alertsLoading.value || disposing.value !== '')

function matchingNames(names, term) {
  const query = String(term || '').trim().toLowerCase()
  return sortSuggestions([...new Set(names)].filter(name => name && name.toLowerCase().includes(query))
    .map(label => ({ label })), query)
}
const responsibleNames = computed(() => matchingNames(
  alertsFace.value === 'list' ? alerts.value.map(alertOwner) : [], alertFilterDraft.value.assignee,
))
const matchingAssignees = computed(() => matchingNames(assignCandidates.value, assignDrafts.value[assignOpen.value]))

// 计数格在读取失败时给的是「没读到」而不是 0：0 只可能来自真拿到空数组。
function countText(face, rows) {
  if (face === 'loading') return '正在读取'
  if (face === 'denied') return '没有权限'
  if (face === 'unauthorized') return '未登录'
  if (face === 'error') return '没读到'
  return String(rows.length)
}

const summary = computed(() => [
  { label: hasAlertTarget.value ? '当前告警' : alertFiltersActive.value ? '符合条件' : '本页告警', value: countText(alertsFace.value, alerts.value) },
  { label: '已启用任务', value: countText(rulesFace.value, rules.value.filter(rule=>rule.enabled)) },
])

async function loadAlerts() {
  const version = ++alertReadVersion
  const alertId = alertQuery.value
  const focused = hasAlertTarget.value
  const failedTitle = focused ? '无法查看这条告警' : '告警列表没能读出来'
  evidenceId.value = null
  alertsLoading.value = true
  alertsFailure.value = null
  // 一次列表读取＝一块新账本：上一轮的待确认、草稿与回执都不再作数，留着只会指错行。
  pendingCloseId.value = ''
  closeNote.value = ''
  assignOpen.value = ''
  ++assignSequence
  assignCandidates.value = []
  assignStatus.value = ''
  assignDrafts.value = {}
  assignErrors.value = {}
  actionReceipt.value = null
  actionFailure.value = null
  try {
    if (focused && (typeof alertId !== 'string' || !/^[1-9]\d{0,18}$/.test(alertId))) {
      alertsFailure.value = {
        face: 'error', title: failedTitle,
        description: '链接里的告警编号无效，请从通知或异常记录重新打开。',
      }
      return
    }
    const row = focused ? await fetchAlert(alertId) : null
    const data = focused ? null : await fetchAlertPage({ ...alertListQuery.value, limit: alertSize })
    const rows = focused ? row && [row] : listRows(data, 'alerts')
    if (version !== alertReadVersion) return
    if (rows === null) {
      alertsFailure.value = shapeFailureView(failedTitle)
      return
    }
    alertNext.value = data?.next_offset ?? null
    alerts.value = rows.map(mapAlertRow)
  } catch (err) {
    if (version === alertReadVersion) {
      alertsFailure.value = readFailureView(err, {
        deniedTitle: '这个账号没有查看告警的权限',
        failedTitle,
      })
    }
  } finally {
    if (version === alertReadVersion) {
      alerts.value = alertsFailure.value ? [] : alerts.value
      alertsLoading.value = false
    }
  }
}

async function applyAlertFilters(offset = 0, oldest = alertFilterDraft.value.oldest) {
  if (typeof offset !== 'number') offset = 0
  const next = { ...alertFilterDraft.value, offset, oldest, q: alertFilterDraft.value.q.trim(), assignee: alertFilterDraft.value.assignee.trim() }
  if (router && route?.name === 'insights' && JSON.stringify(filtersFromRoute(route.query)) !== JSON.stringify(next)) {
    await router.replace({ query: { ...route.query, ...alertQueryParams(next) } })
    return
  }
  alertFilters.value = next
  await loadAlerts()
}

async function clearAlertFilters() {
  alertFilterDraft.value = filtersFromRoute({})
  await applyAlertFilters()
}

async function loadRules() {
  rulesLoading.value = true
  rulesFailure.value = null
  pendingRuleId.value = ''
  try {
    const rows = await fetchRules()
    if (rows === null) {
      rulesFailure.value = shapeFailureView('告警规则没能读出来')
      return
    }
    rules.value = rows.map(mapRuleRow).sort((a,b) => Number(b.id)-Number(a.id))
  } catch (err) {
    rulesFailure.value = readFailureView(err, {
      deniedTitle: '这个账号没有查看告警规则的权限',
      failedTitle: '告警规则没能读出来',
    })
  } finally {
    rules.value = rulesFailure.value ? [] : rules.value
    rulesLoading.value = false
  }
}

async function loadRuleDataFiles() {
  dataFilesLoading.value = true
  dataFilesFailure.value = ''
  try {
    const response = await http.get('/data-files')
    const files = response?.data?.files
    if (!Array.isArray(files)) throw new Error('数据文件列表结构不正确')
    dataFiles.value = files.filter(file => file && typeof file.filename === 'string' && file.filename.trim())
    ruleVersionStale.value = false
    if (!draftSource.value && !dataFiles.value.some(file => file.filename === ruleForm.value.dataFilename)) {
      ruleForm.value.dataFilename = ''
    }
  } catch (err) {
    if (!draftSource.value) ruleForm.value.dataFilename = ''
    dataFiles.value = []
    dataFilesFailure.value = '数据文件列表加载失败。请刷新列表后再选择；跟随最新版仍可留空检查授权可见资料。'
  } finally {
    dataFilesLoading.value = false
  }
}

function loadAll() {
  return Promise.all([loadAlerts(), loadRules()])
}

function resetRuleForm() {
  pendingTemplate.value = null
  draftSource.value = null
  advancedRule.value = false
  ruleForm.value = emptyRuleForm()
  ruleErrors.value = {}
  ruleSaveFailure.value = null
  ruleVersionStale.value = false
}

async function runManualCheck(ruleIds = null) {
  if (checking.value || !canManage.value) return
  lastCheck.value = Array.isArray(ruleIds) ? ruleIds : null
  checking.value = true
  checkFailure.value = null
  checkOutcome.value = null
  try {
    checkLinks.value = []
    feedback.value = ''
    const result = await runCheck(http, lastCheck.value)
    changeId.value++
    checkOutcome.value = checkOutcomeView(result)
    checkLinks.value = result.scan_scope?.results?.filter(item => item.alert_id && (item.matched || item.outcome === 'recovered')) || []
  } catch (err) {
    checkFailure.value = readFailureView(err, {
      deniedTitle: '这个账号没有手动巡检的权限',
      failedTitle: '巡检没有跑完',
    })
    return
  } finally {
    checking.value = false
  }
  // 巡检可能刚写入新记录，列表得跟着刷新，否则这一屏会停在上一轮的结果上。
  await loadAlerts()
}

async function addRule() {
  if (savingRule.value || readingColumns.value || dataFilesLoading.value || sourceBlocked.value || !canManage.value) return
  const verdict = validateRuleForm(ruleForm.value)
  ruleErrors.value = verdict.errors
  if (!selectedRuleMetric.value && columnNames.value.length && ruleForm.value.metric?.trim() && !columnNames.value.includes(ruleForm.value.metric.trim())) ruleErrors.value.metric = '所选文件没有这一列，请从建议中选择。'
  if (grouped.value && columnNames.value.length && !columnNames.value.includes(ruleForm.value.groupBy?.trim())) ruleErrors.value.groupBy = '请选择文件中的分组列。'
  if (grouped.value && ruleForm.value.groupBy?.trim() && ruleForm.value.groupBy.trim()===ruleForm.value.metric?.trim()) ruleErrors.value.groupBy = '分组和检查数值需要选择不同的列。'
  if (!verdict.ok || Object.keys(ruleErrors.value).length) {
    await nextTick()
    editor.value?.querySelector('[aria-invalid=true], .ui-field--invalid, .ui-select--invalid, .column-error')?.scrollIntoView({block:'center'})
    return
  }
  if (ruleForm.value.metricDefinitionId && !selectedRuleMetric.value) {
    ruleErrors.value.metric = '请重新选择可用的计算规则。'
    return
  }
  if (ruleForm.value.versionPolicy === 'fixed' && (ruleVersionStale.value || !selectedDataFile.value || !selectedDataFile.value.version_id)) {
    ruleErrors.value = { ...ruleErrors.value, dataFilename: '请刷新并选择一个可见且已记录版本号的数据文件' }
    return
  }
  savingRule.value = true
  ruleSaveFailure.value = null
  try {
    await createRule({
      ...ruleForm.value,
      expectedMetricSha256: selectedRuleMetric.value?.binding_sha256,
      ...(ruleForm.value.versionPolicy === 'fixed'
        ? { expectedVersionId: selectedDataFile.value.version_id }
        : {}),
    })
    changeId.value++
    ruleListKey.value++
    checkOutcome.value = checkFailure.value = null
    feedback.value = '已保存“' + ruleForm.value.name + '”，可在任务列表中执行检查。'
    if (draftSource.value?.origin) savedFromAnswer.value = true
    resetRuleForm()
    listStart.value?.scrollIntoView({block:'start'})
  } catch (err) {
    const problem = {
      inspection_column_missing:'所选文件没有这列，请核对表头和工作表。',
      inspection_column_conflict:'分组和检查数值需要选择不同的列。',
      inspection_file_unavailable:'暂时无法读取这个文件，请核对文件和工作表。',
    }[err.response?.data?.detail]
    if (problem) {
      ruleErrors.value.metric = problem
      await nextTick()
      editor.value?.querySelector('.column-error')?.scrollIntoView({block:'center'})
      return
    }
    if (err?.response?.status === 409 && err.response.data?.detail === 'metric_definition_changed') {
      ruleSaveFailure.value = {
        title: '计算规则已更新',
        description: '请重新选择计算规则，核对版本和公式后再保存。',
      }
      await loadRuleMetricCatalog()
      return
    }
    if (err?.response?.status === 409) {
      ruleVersionStale.value = true
      ruleSaveFailure.value = {
        face: 'error',
        title: '数据版本已变化',
        description: '选定资料的版本已更新。请刷新数据文件列表并重新核对当前版本后，再手动新增规则。此请求没有自动重试。',
        codeLabel: '',
        retryable: false,
      }
      return
    }
    ruleSaveFailure.value = readFailureView(err, {
      deniedTitle: '这个账号没有新增告警规则的权限',
      failedTitle: '规则没有保存成功',
    })
    return
  } finally {
    savingRule.value = false
  }
  await loadRules()
}

/** 第一步点击只把「待确认」挪到这一行，第二次点击才真的发 DELETE。 */
function askDeleteRule(rule) {
  const next = advanceRuleDelete(pendingRuleId.value, rule ? rule.id : '')
  if (next === 'arm') {
    pendingRuleId.value = rule.id
    return
  }
  if (next !== 'execute') {
    pendingRuleId.value = ''
    return
  }
  pendingRuleId.value = ''
  deleteRuleRow(rule)
}

async function deleteRuleRow(rule) {
  deletingRuleId.value = rule.id
  ruleDeleteFailure.value = null
  try {
    const receipt = await removeRule(rule.id)
    if (receipt === 'invalid') {
      ruleDeleteFailure.value = shapeFailureView('这条规则的编号不对，删除没有发出')
      return
    }
    if (receipt === 'not_found') {
      ruleDeleteFailure.value = shapeFailureView('这条规则已经不在了，列表已重新读取')
    }
  } catch (err) {
    ruleDeleteFailure.value = readFailureView(err, {
      deniedTitle: '这个账号没有删除告警规则的权限',
      failedTitle: '规则没有删除成功',
    })
    return
  } finally {
    deletingRuleId.value = ''
  }
  await loadRules()
}

function ruleDeleteLabel(rule) {
  if (deletingRuleId.value === rule.id) return '删除中'
  return pendingRuleId.value === rule.id ? '确认删除？' : '删除'
}

// ==================== 处置闭环：就地确认 / 关闭 / 指派 ====================

/** 这一行的这一枚动作正在飞：只锁这一格，不把整页按钮一起灰掉。 */
function disposalBusy(action, item) {
  return Boolean(item && item.id) && disposing.value === action + ':' + item.id
}

/**
 * 能不能点：编号可用、状态词认得、服务端那套跳转允许从这一格出发、账号没被判掉权限、
 * 且没有另一笔写在飞。判定本身仍然只在后端，这里只是不打一发注定被拒的 POST。
 */
function canDispose(action, item) {
  if (!item || !item.addressable || !item.statusKnown) return false
  if (item.runtime && ((action === 'close' && !item.recoveredAt)
    || (item.assignedTo && item.assignedTo !== localStorage.getItem(USER_KEY)))) return false
  if (item.actions.indexOf(action) < 0) return false
  return canManage.value && disposing.value === ''
}

function closeLabel(item) {
  if (disposalBusy('close', item)) return '关闭中'
  return Boolean(item && item.id) && pendingCloseId.value === item.id ? '确认处理完毕' : '处理完毕'
}

function cancelCloseAlert() {
  pendingCloseId.value = ''
  closeNote.value = ''
}

/** 第一次展开说明，确认后保存。 */
function askCloseAlert(item) {
  if (!canDispose('close', item)) return
  const next = advanceTwoStep(pendingCloseId.value, item ? item.id : '')
  if (next === 'arm') {
    pendingCloseId.value = item.id
    closeNote.value = ''
    return
  }
  if (next === 'execute') runDisposal(item, 'close')
}

/** 指派分两步：先点亮输入框，填完登录用户名再发。空着一个请求都不发。 */
async function openAssign(item) {
  if (!canDispose('assign', item)) return
  const sequence = ++assignSequence
  assignOpen.value = assignOpen.value === item.id ? '' : item.id
  assignErrors.value = { ...assignErrors.value, [item.id]: '' }
  assignCandidates.value = []
  if (!assignOpen.value) return
  assignStatus.value = '正在核对可指派人员…'
  try {
    const names = await fetchAlertAssignees(item.id)
    if (sequence !== assignSequence) return
    if (!Array.isArray(names)) throw new Error()
    assignCandidates.value = names.filter(name => typeof name === 'string')
    assignStatus.value = ''
  } catch {
    if (sequence === assignSequence) assignStatus.value = '暂时无法读取建议，可以直接输入完整账号。'
  }
}

function assigningTo(item) {
  return Boolean(item && item.id) && assignOpen.value === item.id
}

function setAssignDraft(item, value) {
  if (!item || !item.id) return
  assignErrors.value = { ...assignErrors.value, [item.id]: '' }
  assignDrafts.value = { ...assignDrafts.value, [item.id]: String(value === null || value === undefined ? '' : value) }
}

function confirmAssign(item) {
  if (!item || !item.id) return
  const error = assigneeError(assignDrafts.value[item.id])
  assignErrors.value = { ...assignErrors.value, [item.id]: error }
  if (error) return
  runDisposal(item, 'assign')
}

/** 处置之后：先让服务端交回的那一行上屏，再按 GET /alerts 重读一次，回执只写读回来的那一句。 */
async function runDisposal(item, action) {
  if (!item || !item.id) return
  // 最后一道闸：这一格根本出发不了这枚动作（状态词认不下、已经是终态、后端那一格只从别处出发），
  // 就不发这发注定被 409 拒掉的 POST。为什么点不动，屏上由 rowActionNote 那句话说给客户听。
  if (!Array.isArray(item.actions) || item.actions.indexOf(action) < 0) return
  const target = alertQuery.value
  const detail = action === 'assign' ? String(assignDrafts.value[item.id] || '').trim()
    : action === 'close' && pendingCloseId.value === item.id ? closeNote.value : ''
  disposing.value = action + ':' + item.id
  actionFailure.value = null
  actionReceipt.value = null
  let failure = null
  let serverRow = null
  let receipt = ''
  try {
    const verdict = await disposeAlert(item.id, action, detail)
    receipt = verdict.receipt
    serverRow = verdict.row
  } catch (err) {
    failure = { id: item.id, action, message: item.message, ...disposalFailureView(err, action) }
  }
  disposing.value = ''
  if (alertQuery.value !== target) return
  // 顺序要紧：loadAlerts() 一进去就把上一轮的回执与失败条擦了，所以必须先重读、再把这一发的话
  // 留在屏上。反过来写的后果是 404 / 409 点完像什么都没发生——那张脸被自己的重读顶掉了。
  if (failure) {
    // 404 与 409 说的是「屏上这一版已经不作数」：先重读，别拿旧的一格继续点。
    if (failure.reload || (hasAlertTarget.value && ['denied', 'unauthorized'].includes(failure.face))) await loadAlerts()
    if (alertQuery.value === target && (!hasAlertTarget.value || !alertsFailure.value)) actionFailure.value = failure
    return
  }
  if (receipt === 'invalid') {
    await loadAlerts()
    if (alertQuery.value === target) actionFailure.value = { id: item.id, action, message: item.message, ...INVALID_ID_FAILURE }
    return
  }
  if (serverRow) {
    const rows = alerts.value.slice()
    const at = rows.findIndex(row => row.id === serverRow.id)
    if (at >= 0) {
      rows[at] = serverRow
      alerts.value = rows
    }
  }
  await loadAlerts()
  if (alertQuery.value !== target) return
  if (alertsFailure.value) {
    // 写成了却读不回来：仍是降级那张脸，不宣布成功，也不说这一条没有了。
    actionReceipt.value = { id: item.id, message: hasAlertTarget.value ? '' : item.message, ...DISPOSED_BUT_UNREADABLE }
    return
  }
  const readBack = alerts.value.find(row => row.id === item.id) || serverRow
  actionReceipt.value = { id: item.id, message: readBack?.message || item.message, ...disposalOutcomeView(action, readBack) }
  if (action === 'assign') {
    assignDrafts.value = { ...assignDrafts.value, [item.id]: '' }
    assignOpen.value = ''
  }
}

/** 回执与失败条都得点名是哪一条：只说一句「操作成功」，等于把刚发生的事擦成一句废话。 */
function actionTargetText(record) {
  if (!record) return ''

  return record.message
}

/** 失败卡上的「再试一次」：只对还点得动的那一行、那一枚动作重发一次，不拿旧引用盲投。 */
function retryDisposal() {
  const record = actionFailure.value
  if (!record) return
  const item = alerts.value.find(row => row.id === record.id)
  actionFailure.value = null
  if (!item || !canDispose(record.action, item)) return
  if (record.action === 'close' && pendingCloseId.value !== item.id) {
    askCloseAlert(item)
    return
  }
  runDisposal(item, record.action)
}

const alertAmount = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 10 })
const alertDelta = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 10, signDisplay: 'exceptZero' })

function canCheckReceipts(e) {
  return e && !e.query && !e.check_mode && !e.metric_definition && e.version_id && e.filename
    && /^(订单金额|订单总额|合同金额|销售金额)(（元）|\(元\)|人民币元|CNY)$/i.test(e.metric)
    && e.period === '全部授权可见记录（未限定期间）' && e.filter === '未指定分类筛选'
}
function alertChangeText(evidence) {
  if (evidence.kind === 'project') {
    const task = evidence.project
    return [task.status, task.owner && '负责人 ' + task.owner, '影响验收 ' + (task.impact || '未注明'),
      task.dependency && '前置条件 ' + task.dependency].filter(Boolean).join(' · ')
  }
  if (!Number.isFinite(evidence?.current)) return ''
  const unit = evidence.unit && evidence.unit !== '单位未标注' ? ' ' + evidence.unit : ''
  const current = alertAmount.format(evidence.current) + unit
  if (evidence.check_mode) return '符合条件 ' + evidence.hit_count + (evidence.check_mode === 'row' ? ' 笔' : ' 组') + ' · ' + (evidence.op.startsWith('g') ? '最高 ' : '最低 ') + current
  const comparison = evidence.comparison
  const prior = comparison?.yearly ? '去年同期' : '上期'
  if (Number.isFinite(comparison?.delta) && Number.isFinite(comparison?.current)) {
    return `本期 ${current} · ${prior} ${alertAmount.format(comparison.current)}${unit} · 变化 ${alertDelta.format(comparison.delta)}${unit}`
  }
  if (comparison) return `本期 ${current} · ${prior}暂无可比数据`
  if (Number.isFinite(evidence.threshold)) return `当前值 ${current} · 阈值 ${alertAmount.format(evidence.threshold)}${unit}`
  return `当前值 ${current}`
}

function updateFinding(row) {
  if (String(row.id) !== alertQuery.value) return
  alerts.value = [mapAlertRow(row)]
}
function alertOwner(item) {
  if (item.followup) return item.followup.owner
  const assignee = item.ledger.find(line => line.key === 'assign')?.to
  return assignee && assignee !== '未记录' ? assignee : ''
}

function rowActionNote(item) {
  if (!item.addressable) return '暂时无法处理这条提醒，请重新加载。若仍无法处理，请联系管理员。'
  if (!item.statusKnown) return '暂时无法确认处理状态，请重新加载后查看。'
  return ''
}

function alertNextStep(item) {
  if (item.followup) return ''
  if (item.runtime && item.status !== 'closed') {
    if (item.assignedTo && item.assignedTo !== localStorage.getItem(USER_KEY)) return '已转给其他管理员处理。'
    return item.recoveredAt ? '服务已恢复，请复核并填写处理结果。' : '连续两次检查异常。下次检查确认恢复后，可以填写处理结果。'
  }
  const unavailable = rowActionNote(item)
  if (unavailable) return unavailable
  if (item.status === 'closed') {
    const closure = item.ledger.find(line => line.key === 'close')
    const who = closure?.who !== '未记录' ? closure?.who : ''
    const at = closure?.at !== '未记录' ? closure?.at : ''
    return [who && `关闭人 ${who}`, at && `关闭时间 ${at}`].filter(Boolean).join(' · ') || '处理已结束。'
  }
  if (item.status === 'acknowledged') return '核对相关明细后即可关闭。'
  return alertOwner(item) ? '请负责人确认并核对明细。' : '请确认提醒，或指派负责人核对明细。'
}

function focusAlertHeading() {
  if (hasAlertTarget.value) nextTick(() => alertHeading.value?.focus())
}

onMounted(() => {
  const loaded = Promise.all([loadAll(), loadRuleDataFiles()])
  if (answer) loaded.then(() => {
    if (draftSource.value?.origin && section.value === 1 && editor.value) showEditor()
  })
  loadRecipients()
  focusAlertHeading()
})
watch(targetedRuleId, id => {
  if (id) section.value = 1
  if (id) nextTick(() => rulesHeading.value?.focus())
}, { immediate: true })
watch(() => route?.query, (query, previous) => {
  if (route?.name !== 'insights') return
  const changedFilters = JSON.stringify(filtersFromRoute(query)) !== JSON.stringify(filtersFromRoute(previous))
  if (changedFilters) {
    alertFilterDraft.value = filtersFromRoute(query)
    alertFilters.value = { ...alertFilterDraft.value }
  }
  if (!changedFilters && !query?.alert && !previous?.alert) return
  loadAlerts()
  focusAlertHeading()
})

</script>

<template>
  <div class="panel-shell" data-testid="alerts-panel">
    <header v-if="!hasAlertTarget" class="panel-head inspection-head">
      <div>
        <h3>经营巡检</h3>
      </div>
      <RouterLink v-if="fromAnswer && !savingRule" :to="answer?.origin || {name:'chat'}" class="graph-entry-link">返回原对话</RouterLink>
      <div class="head-stats" v-if="section===0">
        <div v-for="item in summary" :key="item.label" class="mini-stat">
          <span>{{ item.label }}</span>
          <strong>{{ item.value }}</strong>
        </div>
      </div>
    </header>

    <p v-if="fromAnswer && !answer" class="foot-note" role="status">当前没有可用的分析草稿。请返回对话，从分析结果重新选择。</p>
    <nav v-if="!hasAlertTarget" class="inspection-tabs" aria-label="巡检页面">
      <UiButton variant="ghost" v-for="(tab,i) in tabs" :key="tab" :aria-pressed="section===i" @click="section=i">{{ tab }}</UiButton>
    </nav>
    <div v-if="!hasAlertTarget && section===1" class="section-head inspection-heading">
      <h4>当前巡检任务</h4><div class="actions">
      <UiButton size="sm" variant="secondary" :loading="checking" :disabled="checking || !canManage || !!switching" label="检查全部" data-testid="run-alert-check" @click="runManualCheck()" />
      <UiButton variant="primary" v-if="canManage" class="add-task" @click="showEditor"><template #icon><Plus :size="18"/></template>新建巡检</UiButton></div>
    </div>
    <InspectionHistory v-if="historyOpened" :key="changeId" v-show="!hasAlertTarget && section>=2" :rules="rules" :health="section===3" />
    <div v-show="section<2 || hasAlertTarget" class="panel-grid" :class="{focused:hasAlertTarget,inspections:!hasAlertTarget}">
      <section v-show="hasAlertTarget || section===0" class="panel-card" data-testid="alerts-card" :data-face="alertsFace">
        <div class="section-head">
          <h4 ref="alertHeading" tabindex="-1">{{ serviceDetail ? '系统问题详情' : hasAlertTarget && alerts[0]?.evidence?.kind==='project' ? '项目跟进详情' : hasAlertTarget ? '告警详情' : '异常记录' }}</h4>
          <RouterLink v-if="hasAlertTarget && route.query.from==='brief'" :to="{name:'overview',query:{brief:route.query.group || 'todo'}}" class="ui-button ui-button--ghost ui-button--sm">返回今日简报</RouterLink>
          <RouterLink v-else-if="hasAlertTarget && route.query.from==='todo'" :to="{name:'approval'}" class="ui-button ui-button--ghost ui-button--sm">返回待办事项</RouterLink>
          <RouterLink v-else-if="hasAlertTarget" :to="{ name: 'insights', query: alertListQuery }" @click="section=route.query.from==='checks' ? 1 : 0" class="ui-button ui-button--ghost ui-button--sm">
            {{ route?.query?.from==='checks' ? '返回巡检任务' : '返回异常记录' }}
          </RouterLink>
          <UiButton
            size="sm"
            variant="ghost"
            :loading="alertsLoading"
            label="重新加载"
            data-testid="reload-alerts"
            @click="loadAlerts"
          />
        </div>

        <HistorySearch v-if="!hasAlertTarget && !denied" v-model="alertFilterDraft.q" label="查找异常记录" placeholder="异常内容、文件名或负责人"
          :pending="alertFiltersBusy" :suggest="suggestAlerts" :applied="alertFilters.q" :context="JSON.stringify([alertFilterDraft.status, alertFilterDraft.assignee, alertFilterDraft.oldest])"
          @search="applyAlertFilters()" @select="showSuggestedAlert" />
        <form v-if="!hasAlertTarget && !denied" class="alert-filters" @submit.prevent="applyAlertFilters">
          <label class="assignee-search">负责人
            <UiSearchSuggestions v-model="alertFilterDraft.assignee" label="负责人" placeholder="输入登录用户名"
              show-when-empty :disabled="alertFiltersBusy" :items="responsibleNames"
              empty-hint="当前列表里没有匹配的负责人。也可输入完整账号筛选。"
              @select="alertFilterDraft.assignee = $event.label" @submit="applyAlertFilters" />
          </label>
          <UiSelect v-model="alertFilterDraft.status" label="处置状态" :options="alertStatusFilters"
            size="sm" :disabled="alertFiltersBusy" />
          <div class="alert-filter-actions">
            <UiButton type="submit" size="sm" label="筛选" :disabled="alertFiltersBusy" />
            <UiButton v-if="alertFiltersActive || alertFilterDraft.assignee || alertFilterDraft.status || alertFilterDraft.q"
              size="sm" variant="ghost" label="清除筛选" :disabled="alertFiltersBusy" @click="clearAlertFilters" />
          </div>
        </form>

        <HistoryPages v-if="!hasAlertTarget && !denied" label="异常记录翻页" :size="alertSize" :offset="alertFilters.offset"
          :next="alertNext" :busy="alertFiltersBusy" :oldest="alertFilters.oldest" @move="applyAlertFilters($event)" @sort="applyAlertFilters(0, $event)" />
        <UiLoadingState v-if="alertsFace === 'loading'" :label="hasAlertTarget ? '正在读取告警详情...' : '正在读取告警列表...'" dense />
        <UiErrorState
          v-else-if="alertsFailure"
          :title="alertsFailure.title"
          :description="alertsFailure.description"
          :code-label="alertsFailure.codeLabel"
          :retryable="alertsFailure.retryable"
          retry-text="重新加载"
          :busy="alertsLoading"
          dense
          @retry="loadAlerts"
        />
        <UiEmptyState
          v-else-if="alertsFace === 'empty'"
          :title="alertFiltersActive ? '没有符合筛选条件的告警' : ALERTS_EMPTY_TITLE"
          :description="alertFiltersActive ? '可调整负责人或处置状态，也可清除筛选。' : ALERTS_EMPTY_DESCRIPTION"
          dense
        />
        <div v-else class="record-list" data-testid="alert-rows">
          <article v-for="item in alerts" :key="item.id" class="record-item" :class="{ 'record-item--selected': hasAlertTarget }" :data-alert-id="item.id">
            <div class="record-body">
              <strong>{{ item.evidence?.check_mode ? item.message.split(' · ')[0] : item.message }}</strong>
              <div class="alert-summary" data-testid="alert-summary">
                <template v-if="item.runtime">
                  <p>{{ item.evidence.description }} · 首次异常 {{ serviceTime(item.evidence.since) }} · 最近检查 {{ serviceTime(item.evidence.observed_at) }}</p>
                  <p>{{ item.analysis }}</p>
                </template>
                <p v-else-if="item.evidence">{{ alertChangeText(item.evidence) }}</p>
                <p v-if="!item.followup || !hasAlertTarget" class="ledger-line" data-testid="alert-status-line">
                  <span class="chip" :data-status="item.statusKnown ? item.status : 'unknown'">{{ item.statusLabel }}</span>
                  <span v-if="item.status !== 'closed' || alertOwner(item)">{{item.evidence?.kind==='project' ? '跟进人' : '负责人'}} {{ alertOwner(item) || '待指派' }}</span>
                  <span class="ledger-dept">{{ item.runtime ? '系统管理' : item.departmentText }}</span>
                </p>
                <p v-if="alertNextStep(item)" class="alert-note">{{ alertNextStep(item) }}</p>
                <p v-if="item.closeNote && !item.followup" class="alert-close-note" data-testid="alert-close-note"><strong>关闭说明</strong> {{ item.closeNote }}</p>
                <p v-if="item.recoveredAt && !item.runtime" data-testid="alert-recovered">{{ serviceTime(item.recoveredAt) }} 恢复正常。</p>
              </div>
              <UiButton v-if="item.id && !item.runtime && item.evidence?.kind!=='project'" variant="secondary" size="sm" label="查看依据与影响" @click="evidenceId = item.id" />
              <OrderReconciliation v-if="hasAlertTarget && canCheckReceipts(item.evidence)"
                :key="item.id + item.evidence.version_id" :files="dataFiles" :finding="item.evidence" @refresh="loadRuleDataFiles" />
              <p v-if="item.followup && item.evidence.previous_finding_id" class="alert-note">再次发现异常，已单独记录。
                <RouterLink :to="{name:'insights',query:{...alertListQuery,alert:item.evidence.previous_finding_id}}">查看上次记录</RouterLink>
              </p>
              <InspectionFollowup v-if="item.followup && hasAlertTarget" :key="item.followup.revision" :item="item" @saved="updateFinding" @reload="loadAlerts" />
              <RelatedEvidence v-if="evidenceId && item.id === evidenceId" kind="alert"
                :id="String(item.id)" :title="item.message" @close="evidenceId = null">
                <section class="alert-context">
                  <h4>当时的情况</h4>
                  <p>{{ item.createdAt }} · {{ item.statusLabel }} · {{ alertOwner(item) || '待指派' }}</p>
                  <template v-if="item.evidence">
                    <p>{{ alertChangeText(item.evidence) }}</p>
                    <p v-if="item.evidence.filename">{{ item.evidence.filename }}　{{ datasetVersionLabel(item.evidence.version_id) }}</p>
                    <p v-if="item.evidence.rows != null">本次核对了 {{ item.evidence.rows }} 条数据。</p>
                    <p v-for="part in item.evidence.contributions" :key="part.label">{{ part.label }}　{{ part.value }}</p>
                  </template>
                  <p v-else>原记录没有保留计算明细。</p>
                  <p v-if="item.closeNote && !item.followup">关闭说明　{{ item.closeNote }}</p>
                  <p v-else-if="item.followup">{{item.statusLabel}} · {{item.followup.reviewer || item.followup.owner || '暂未指定负责人'}}</p>
                  <p v-else>{{ alertNextStep(item) }}</p>
                </section>
              </RelatedEvidence>
              <section v-if="item.evidence?.check_mode && hasAlertTarget" class="match-list" data-testid="inspection-matches">
                <strong>{{ item.evidence.hit_count ? '符合条件的记录' : '本次没有符合提醒条件的记录' }}</strong>
                <p>{{ item.evidence.filename }} · {{ datasetVersionLabel(item.evidence.version_id) }}</p>
                <p>{{ item.evidence.period }} · {{ item.evidence.metric }} {{ operatorLabel(item.evidence.op) }} {{ item.evidence.threshold }}</p>
                <p v-if="item.evidence.previous_period">与 {{item.evidence.previous_period}} 比较各组增减额</p>
                <p v-for="group in item.evidence.hit_groups" :key="group.label"><b>{{ group.label }}</b>　{{group.value}}
                  <template v-if="group.previous!=null">（上期 {{group.previous}} → 本期 {{group.current}}）</template></p>
                <p v-if="item.evidence.matched_rows>100">共有 {{item.evidence.matched_rows}} 条相关明细，以下展示前 100 条。</p>
                <RecordFinder v-if="item.evidence.records?.length" v-slot="{rows}" :items="examples(item.evidence)" :describe="describeMatch" label="查找异常明细" placeholder="订单号或分组名称">
                  <article v-for="row in rows" :key="row.index">
                    <div v-for="(value,key) in row.fields" :key="key" class="match-field">
                      <span>{{key}}</span><b :class="{hot:key===item.evidence.metric && item.evidence.check_mode==='row'}">{{value ?? '未填写'}}</b>
                    </div>
                  </article>
                </RecordFinder>
              </section>
              <RouterLink v-if="!item.followup && item.evidence?.check_mode && !hasAlertTarget" class="graph-entry-link" :to="{name:'insights',query:{...alertListQuery,alert:String(item.id)}}">查看异常明细</RouterLink>
              <div v-if="item.evidence?.kind === 'project'">
                <p>{{item.evidence.filename}} · {{datasetVersionLabel(item.evidence.version_id)}}</p>
                <ProjectRecordRows :filename="item.evidence.filename" :version="item.evidence.version_id" :project="item.evidence.project.project"/>
              </div>
              <details v-else-if="!item.runtime && (item.evidence || item.analysis)" data-testid="alert-evidence">
                <summary>计算依据与历次观察</summary>
                <p v-if="item.analysis && !item.evidence?.comparison && !item.evidence?.trend" class="record-analysis">{{ item.analysis.replace('筛选：实际筛选：','实际筛选：').replaceAll('（单位未标注）','') }}</p>
                <template v-if="item.evidence">
                  <p>{{ item.evidence.filename }} · {{ datasetVersionLabel(item.evidence.version_id) || '版次未记录' }}</p>
                  <p v-if="!item.evidence.comparison">版本策略：{{ item.evidence.versionPolicyText }}</p>
                  <p>{{ alertScope(item) }}　{{ item.evidence.unit === '单位未标注' ? '原表未单列单位' : item.evidence.unit }}</p>
                  <p v-if="item.evidence.metric_definition">
                    {{ item.evidence.metric_definition.metric_name }} · 计算规则版本 {{ item.evidence.metric_definition.definition_version }} · {{ item.evidence.metric_definition.formula }}
                  </p>
                  <p v-if="!item.evidence.check_mode">共 {{ item.evidence.rows }} 条，{{ item.evidence.metric }}{{item.evidence.metric_definition?'':'合计'}} {{ item.evidence.current }}。提醒条件为{{operatorLabel(item.evidence.op)}} {{ item.evidence.threshold }}。</p>
                  <details v-if="item.evidence.contributions?.length" class="composition">
                    <summary>查看本期构成（{{item.evidence.contributions.length}} 项）</summary>
                    <p>各项数值只反映本期构成，具体原因需要另行核实。</p>
                    <p v-for="part in item.evidence.contributions" :key="part.label">{{ part.label }}　{{ part.value }}</p>
                  </details>
                  <AlertPeriodComparison v-if="item.evidence.comparison || item.evidence.trend" :evidence="item.evidence" />
                  <template v-for="(observation, index) in item.observations" :key="index">
                    <p>{{ serviceTime(observation.observed_at) }} · {{ datasetVersionLabel(observation.version_id) || '版次未记录' }}<template v-if="observation.metric_definition"> · 计算规则版本 {{ observation.metric_definition.definition_version }}</template> · {{observation.check_mode ? '符合条件 '+observation.hit_count+(observation.check_mode==='row'?' 笔':' 组') : observation.current}} · {{ observation.breached ? '触发' : '恢复' }}<template v-if="observation.check_mode==='row'"> · {{['lt','lte'].includes(observation.op)?'最低':'最高'}} {{observation.current}}</template></p>
                    <details v-if="observation.comparison && index < item.observations.length - 1">
                      <summary>查看这次观察的两期明细</summary>
                      <AlertPeriodComparison :evidence="observation" />
                    </details>
                  </template>
                  <p v-if="item.evidence.calculation_run_id && !item.followup">计算记录 {{ item.evidence.calculation_run_id }}</p>
                </template>
              </details>
              <div v-if="item.artifacts.length" @click="alertDownloads.onClick($event, item.id)">
                <p v-for="artifact in item.artifacts" :key="artifact.artifact_id"><a :href="artifact.download_url">关联成果：{{ artifact.filename }}</a></p>
              </div>
              <p v-if="alertDownloads.error.value?.turn === item.id">成果暂时无法下载，请刷新或核对当前权限。</p>
              <details v-if="!item.followup" class="alert-ledger" data-testid="alert-ledger">
                <summary>处理记录</summary>
                <p v-if="item.ruleId" class="ledger-line">规则 #{{ item.ruleId }}</p>
                <p
                  v-for="line in item.ledger"
                  :key="line.key"
                  class="ledger-line"
                  :data-recorded="line.recorded ? 'yes' : 'no'"
                  data-testid="alert-ledger-line"
                >
                  <span class="ledger-label">{{ line.label }}</span>
                  <span class="ledger-who">{{ line.who }}</span>
                  <span v-if="line.to" class="ledger-to">派给 {{ line.to }}</span>
                  <span class="ledger-at">{{ line.at }}</span>
                </p>
              </details>
              <div class="alert-actions" data-testid="alert-actions">
                <template v-if="item.runtime">
                  <RouterLink class="ui-button ui-button--secondary ui-button--sm" :to="{name:'slo'}">查看系统运行概览</RouterLink>
                  <RouterLink v-if="hasAlertTarget" class="ui-button ui-button--ghost ui-button--sm" :to="{name:'approval'}">查看待办</RouterLink>
                </template>
                <RouterLink v-if="item.followup && !hasAlertTarget" :to="{name:'insights', query:{...alertListQuery, alert:item.id}}"
                  class="ui-button ui-button--primary ui-button--sm" data-testid="open-followup">{{item.status==='closed'?'查看处理记录':'查看与处理'}}</RouterLink>
                <UiButton v-if="!item.runtime && item.evidence?.kind!=='project'" size="sm" :variant="item.followup?'secondary':'primary'" label="继续分析这条异常" data-testid="alert-analyze"
                  :disabled="analysisBusy" @click="analyzeAlert(item)" />
                <UiButton
                  v-if="!item.followup && (!item.runtime || item.status === 'open')"
                  size="sm"
                  variant="secondary"
                  :disabled="!canDispose('ack', item)"
                  :loading="disposalBusy('ack', item)"
                  label="确认收到"
                  :title="ALERT_ACTION_NOTES.ack"
                  data-testid="alert-ack"
                  @click="runDisposal(item, 'ack')"
                />
                <UiButton
                  v-if="!item.followup && pendingCloseId !== item.id && (!item.runtime || item.status !== 'closed')"
                  size="sm"
                  variant="secondary"
                  :disabled="!canDispose('close', item)"
                  :loading="disposalBusy('close', item)"
                  :label="closeLabel(item)"
                  :title="ALERT_ACTION_NOTES.close"
                  data-testid="alert-close"
                  @click="askCloseAlert(item)"
                />
                <UiButton
                  v-if="!item.followup && (!item.runtime || item.status !== 'closed')"
                  size="sm"
                  variant="ghost"
                  :disabled="!canDispose('assign', item)"
                  :label="assigningTo(item) ? '收起指派' : '指派'"
                  :title="ALERT_ACTION_NOTES.assign"
                  data-testid="alert-assign"
                  @click="openAssign(item)"
                />
              </div>
              <div v-if="pendingCloseId === item.id" class="assign-form" data-testid="alert-close-form">
                <UiField v-model="closeNote" label="关闭说明（选填）" multiline :rows="2" :maxlength="300"
                  hint="记录核查结论或后续安排。" :disabled="disposalBusy('close', item)" />
                <div class="alert-actions">
                  <UiButton size="sm" variant="primary" :label="closeLabel(item)" data-testid="alert-close"
                    :disabled="!canDispose('close', item)" :loading="disposalBusy('close', item)"
                    @click="askCloseAlert(item)" />
                  <UiButton size="sm" variant="ghost" label="取消关闭" :disabled="disposalBusy('close', item)"
                    @click="cancelCloseAlert" />
                </div>
              </div>
              <p v-if="analysisBusy" class="alert-note">请先处理当前分析的待确认操作。</p>
              <UiButton v-if="rowActionNote(item)" size="sm" variant="ghost" label="重新加载"
                :loading="alertsLoading" @click="loadAlerts" />
              <div v-if="assigningTo(item)" class="assign-form" data-testid="assign-form">
                <label class="assignee-search">派给谁
                  <UiSearchSuggestions :model-value="assignDrafts[item.id] || ''" label="派给谁"
                    placeholder="选择或输入完整账号" show-when-empty :items="matchingAssignees"
                    :status="assignStatus" :disabled="disposing !== ''"
                    empty-hint="没有匹配的建议，可直接输入完整账号。"
                    @select="setAssignDraft(item, $event.label)"
                    @update:model-value="value => setAssignDraft(item, value)" />
                </label>
                <p class="alert-note">仅建议本人和参与过这条提醒、目前仍能处理的人。确认后才会指派。</p>
                <p v-if="assignErrors[item.id]" role="alert">{{ assignErrors[item.id] }}</p>
                <UiButton
                  size="sm"
                  variant="primary"
                  :loading="disposalBusy('assign', item)"
                  :disabled="disposing !== ''"
                  label="派给这个人"
                  data-testid="alert-assign-send"
                  @click="confirmAssign(item)"
                />
              </div>
            </div>
            <div class="record-meta">
              <span v-if="item.createdAt" class="chip">{{ item.createdAt }}</span>
            </div>
          </article>
        </div>

        <!--
          处置的回执与失败条挂在卡层而不是行内：404 / 409 / 写成却读不回来这三件事都会顺手重读列表，
          行内那一格可能已经不在了——回执跟着行一起消失，就等于把刚发生的事擦掉。
          条上点名是哪一条（编号 + 原文），员工读到的仍然是一行的事，不是一句无处着落的 toast。
        -->
        <div v-if="actionFailure" class="alert-action-error" data-testid="alert-action-failure">
          <UiErrorState
            :title="actionFailure.title"
            :description="actionFailure.description"
            :code-label="actionFailure.codeLabel"
            :retryable="actionFailure.retryable"
            retry-text="再试这一件"
            :busy="disposing !== ''"
            dense
            @retry="retryDisposal"
          />
          <p class="alert-note">{{ actionTargetText(actionFailure) }}</p>
        </div>
        <div v-else-if="actionReceipt" class="receipt" data-testid="alert-action-receipt" :data-kind="actionReceipt.kind">
          <strong>{{ serviceDetail && actionReceipt.kind === 'done' ? '处理结果已保存' : actionReceipt.title }}</strong>
          <p>{{ serviceDetail ? actionReceipt.detail.replace('这一行现在写的是：', '经办人　') : actionReceipt.detail }}</p>
          <p class="alert-note">{{ actionTargetText(actionReceipt) }}</p>
        </div>

      </section>

      <div v-show="!hasAlertTarget && section===1" class="side-stack" ref="listStart">
        <div class="task-list">
        <section v-if="feedback || checking || checkOutcome || checkFailure || denied" class="panel-card" data-testid="alerts-check-card">
          <div role="status" class="save-receipt" v-if="feedback">{{ feedback }}
            <RouterLink v-if="savedFromAnswer" :to="answer.origin">返回原对话</RouterLink>
          </div>
          <p role="status" v-if="checking">正在核对所选数据，请稍候…</p>
          <p v-if="denied" class="foot-note">当前账号没有巡检权限。</p>
          <UiErrorState
            v-if="checkFailure"
            :title="checkFailure.title"
            :description="checkFailure.description"
            :code-label="checkFailure.codeLabel"
            :retryable="checkFailure.retryable"
            retry-text="重新巡检"
            :busy="checking"
            dense
            @retry="runManualCheck(lastCheck)"
          />
          <div v-else-if="checkOutcome" class="receipt" data-testid="check-receipt" :data-kind="checkOutcome.kind">
            <strong>{{ checkOutcome.title }}</strong>
            <p>{{ checkOutcome.detail }}</p>
            <RouterLink v-for="item in checkLinks" :key="item.alert_id" :to="{name:'insights',query:{alert:String(item.alert_id),from:'checks'}}">{{item.outcome==='recovered'?'查看恢复记录':'查看异常明细'}} · {{ item.name }}</RouterLink>
          </div>
        </section>

        <section class="panel-card" data-testid="rules-card" :data-face="rulesFace">
          <div class="section-head">
            <h4 ref="rulesHeading" tabindex="-1">{{ targetedRuleId ? '巡检任务详情' : '巡检任务列表（'+visibleRules.length+'）' }}</h4>
            <RouterLink v-if="targetedRuleId" :to="{ name: 'insights' }" class="ui-button ui-button--ghost ui-button--sm">返回全部规则</RouterLink>
            <UiButton
              size="sm"
              variant="ghost"
              :loading="rulesLoading"
              label="重新加载"
              data-testid="reload-rules"
              @click="loadRules"
            />
          </div>

          <UiLoadingState v-if="rulesFace === 'loading'" label="正在读取告警规则..." dense />
          <UiErrorState
            v-else-if="rulesFailure"
            :title="rulesFailure.title"
            :description="rulesFailure.description"
            :code-label="rulesFailure.codeLabel"
            :retryable="rulesFailure.retryable"
            retry-text="重新加载"
            :busy="rulesLoading"
            dense
            @retry="loadRules"
          />
          <UiEmptyState
            v-else-if="!visibleRules.length"
            :title="targetedRuleId ? '这条告警规则不可用' : RULES_EMPTY_TITLE"
            :description="targetedRuleId ? '' : RULES_EMPTY_DESCRIPTION"
            dense
          />
          <RecordFinder v-else :key="ruleListKey" v-slot="{ rows }" :items="visibleRules" :describe="describeRule"
            chronological label="查找巡检任务" placeholder="任务、人员、日期或文件">
            <div class="record-list" data-testid="rule-rows">
              <article v-for="item in rows" :key="item.id" class="rule-item">
                <div class="record-body">
                  <strong><Layers :size="16" /> {{ item.name }}</strong>
                  <p class="rule-rule">{{ item.options.check_mode==='change' ? '分组增减额' : modes[item.options.check_mode || 'total'] }} · {{ item.metricText }} {{ item.opLabel }} {{ item.thresholdText }}</p>
                  <p class="rule-version">{{ item.options.data_filename || '全部可见文件' }} · {{ frequency(item) }}</p>
                  <p v-if="item.options.group_by" class="rule-version">按{{item.options.group_by}}分组</p>
                  <p v-if="item.options.query" class="rule-version">{{ item.options.query }}</p>
                  <p v-if="item.options.recipient" class="rule-version">通知 {{ item.options.recipient }}</p>
                  <p class="rule-version" data-testid="rule-version-policy">{{ item.versionPolicyText }}</p>
                  <p v-if="item.options.metric_reference" class="rule-version">计算规则版本 {{ item.options.metric_reference.definition_version }}</p>
                  <p v-if="item.options.weekly_trend" class="rule-version">查看每周变化</p>
                  <p v-if="item.options.compare_previous" class="rule-version">与{{item.options.compare_year?'去年同期':'上期'}}比较</p>
                  <div v-if="pendingTemplate?.id === item.id" class="draft-note" role="alert">
                    确定用这条任务的设置替换正在填写的内容吗？
                    <UiButton size="sm" variant="ghost" @click="pendingTemplate=null">保留原稿</UiButton>
                    <UiButton size="sm" :disabled="!canCopyRule" @click="copyRule(item,true)">替换草稿</UiButton>
                  </div>
                  <UiButton v-else-if="fromRule(item)" variant="ghost" size="sm" :disabled="!canCopyRule" @click="copyRule(item)">用作模板</UiButton>
                  <RouterLink v-if="item.id" class="graph-entry-link" :to="projectGraphLocation('rule', item.id, '', 'upstream')">追溯规则依据</RouterLink>
                </div>
                <div class="record-meta">
                  <span class="chip" :class="{enabled:item.enabled}">{{item.enabled ? '已启用' : '已停用'}}</span>
                  <UiButton size="sm" variant="ghost" :disabled="!!switching || checking || !canManage" :label="item.enabled ? '暂停' : '启用'" @click="toggleRule(item)" />
                  <UiButton size="sm" variant="secondary" label="检查" data-testid="check-rule"
                    :disabled="checking || !canManage || !item.enabled || !!switching" @click="runManualCheck([Number(item.id)]);listStart.scrollIntoView({block:'start'})" />
                  <UiButton
                    size="sm"
                    variant="ghost"
                    :disabled="deletingRuleId === item.id || !canManage"
                    :label="ruleDeleteLabel(item)"
                    data-testid="delete-rule"
                    @click="askDeleteRule(item)"
                  />
                </div>
              </article>
            </div>
          </RecordFinder>

          <UiErrorState
            v-if="ruleDeleteFailure"
            :title="ruleDeleteFailure.title"
            :description="ruleDeleteFailure.description"
            :code-label="ruleDeleteFailure.codeLabel"
            :retryable="ruleDeleteFailure.retryable"
            retry-text="重新加载规则"
            :busy="rulesLoading"
            dense
            @retry="loadRules"
          />

        </section>
        </div>
        <section class="panel-card" ref="editor">
          <h4 class="new-rule" tabindex="-1"><FilePlus2 :size="20"/>新建巡检</h4>
          <div v-if="draftSource" class="draft-note" :class="{blocked:sourceBlocked}" role="status">
            <strong>{{draftSource.title}}</strong>
            <span>{{sourceBlocked || draftSource.detail}}</span>
            <span v-if="!sourceBlocked">{{ draftSource.form.dataFilename }}</span>
            <UiButton v-if="sourceBlocked" variant="secondary" size="sm" @click="cancelDraft">{{draftSource.origin?'返回原对话':'取消填写'}}</UiButton>
          </div>
          <div class="rule-form" data-testid="rule-form" v-show="!sourceBlocked">
            <UiField class="task-name" v-model="ruleForm.name" label="任务名称" placeholder="例如，订单逾期检查" :error="ruleErrors.name" :disabled="!canManage || savingRule" />
            <UiSelect
              v-model="ruleForm.versionPolicy"
              label="数据版本策略"
              :options="ruleVersionOptions"
              :error="ruleErrors.versionPolicy"
              :disabled="!canManage || savingRule"
              data-testid="rule-version-policy-select"
            />
            <div class="rule-data-source">
              <div class="rule-data-source__head">
                <span>数据文件</span>
                <UiButton
                  size="sm"
                  variant="ghost"
                  label="刷新文件列表"
                  :loading="dataFilesLoading"
                  :disabled="savingRule || dataFilesLoading"
                  data-testid="refresh-rule-data-files"
                  @click="loadRuleDataFiles"
                />
              </div>
              <UiSelect searchable class="inspection-source"
                v-model="ruleForm.dataFilename"
                @change="draftSource=null"
                label="选择可见数据文件"
                :options="dataFileOptions"
                :placeholder="dataFilesLoading ? '正在读取数据文件…' : '选择数据文件'"
                :empty-text="dataFilesLoading ? '正在读取数据文件…' : '当前列表没有可见文件'"
                :error="ruleErrors.dataFilename"
                :disabled="!canManage || savingRule || dataFilesLoading || Boolean(dataFilesFailure)"
                data-testid="rule-data-file-select"
              />
              <p v-if="dataFilesFailure" class="rule-data-source__error" role="alert">{{ dataFilesFailure }}</p>
              <p v-else-if="!dataFilesLoading && dataFiles.length === 0" class="rule-data-source__hint">
                当前没有可选文件，请先在资料中心上传经营数据。
              </p>
              <p v-else-if="ruleForm.versionPolicy === 'follow_latest' && ruleForm.checkMode==='total'" class="rule-data-source__hint">
                可选一个文件限定范围，也可以留空检查全部授权资料。
              </p>
              <p v-if="ruleForm.versionPolicy === 'fixed' && selectedDataFile" class="rule-data-source__version" data-testid="selected-rule-version">
                当前绑定版本：{{ datasetVersionLabel(selectedDataFile.version_id) || '版次未记录' }}
              </p>
            </div>
            <div class="check-modes" role="group" aria-label="检查方式">
              <UiButton variant="ghost" v-for="(label,key) in modes" :key="key" :disabled="!canManage || savingRule" :aria-pressed="key===ruleForm.checkMode || (key==='group' && grouped)" @click="setMode(key)">{{label}}</UiButton>
            </div>
            <label v-if="grouped" class="rule-comparison-toggle"><input type="checkbox" :checked="ruleForm.checkMode==='change'" :disabled="savingRule || !canManage" @change="ruleForm.checkMode=$event.target.checked?'change':'group'" />比较各组增减额（本期减上期）</label>
            <UiField class="rule-query" v-model="ruleForm.query" label="期间与筛选" placeholder="例如 2026年12月，仅统计已支付" :error="ruleErrors.query" :disabled="!canManage || savingRule" />
            <label v-if="ruleForm.checkMode==='total' && selectedDataFile && !selectedRuleMetric" class="rule-comparison-toggle">
              <input v-model="ruleForm.weeklyTrend" type="checkbox" :disabled="savingRule || !canManage" />
              显示每周变化（仍按合计提醒）
            </label>
            <label v-if="ruleForm.checkMode==='total'" class="rule-comparison-toggle">
              <input v-model="ruleForm.comparePrevious" type="checkbox" :disabled="!canManage || savingRule" data-testid="rule-compare-previous" />
              比较两个期间
            </label>
            <div v-if="ruleForm.comparePrevious" class="check-modes" role="group" aria-label="比较期间">
              <UiButton variant="ghost" :aria-pressed="!ruleForm.compareYear" :disabled="savingRule || !canManage" @click="ruleForm.compareYear=false">上一个期间</UiButton>
              <UiButton variant="ghost" :aria-pressed="!!ruleForm.compareYear" :disabled="savingRule || !canManage" @click="ruleForm.compareYear=true">去年同期</UiButton>
            </div>
            <p v-if="ruleForm.comparePrevious" class="rule-data-source__hint">{{ruleForm.compareYear?'用相同条件比较去年的同一段日期。':'整月与前一个月比较，其他范围按相同天数或完整月数比较。'}}</p>
            <div v-if="ruleForm.checkMode!=='row'" class="column-picker">
              <span>{{grouped ? '分组列名' : '查看构成（可选）'}}</span>
              <UiSearchSuggestions v-model="ruleForm.groupBy" :label="grouped?'分组列名':'查看构成（可选）'" placeholder="例如，部门或产品" :items="columnOptions(ruleForm.groupBy,ruleForm.metric)"
                :show-when-empty="!!selectedDataFile" :status="columnStatus" :disabled="!canManage || savingRule" @select="ruleForm.groupBy=$event.label;ruleErrors.groupBy=''" />
              <small class="column-error" v-if="ruleErrors.groupBy" role="alert">{{ruleErrors.groupBy}}</small>
            </div>
            <UiSelect
              v-if="ruleForm.checkMode==='total' && selectedDataFile && applicableRuleMetrics.length"
              v-model="ruleForm.metricDefinitionId"
              label="指标计算方式"
              :options="ruleMetricOptions"
              :error="ruleErrors.metric"
              :disabled="!canManage || savingRule"
              data-testid="rule-metric-definition"
            />
            <p v-if="ruleForm.checkMode==='total' && metricCatalogLoading" class="rule-data-source__hint" role="status">正在读取计算规则…</p>
            <p v-if="ruleForm.checkMode==='total' && metricCatalogFailed" class="rule-data-source__hint" role="status">计算规则暂时无法读取。仍可按数据列配置告警。</p>
            <p v-if="selectedRuleMetric" class="rule-data-source__hint">{{ selectedRuleMetric.formula }} · 单位 {{ selectedRuleMetric.unit }}</p>
            <div v-if="!selectedRuleMetric" class="column-picker">
              <span>指标列名</span>
              <UiSearchSuggestions v-model="ruleForm.metric" label="指标列名" placeholder="输入列名或从表头选择" :items="columnOptions(ruleForm.metric,ruleForm.groupBy)"
                :show-when-empty="!!selectedDataFile" :status="columnStatus" :disabled="!canManage || savingRule" @select="ruleForm.metric=$event.label;ruleErrors.metric=''" />
              <small class="column-error" v-if="ruleErrors.metric" role="alert">{{ruleErrors.metric}}</small>
              <small v-else>{{ruleForm.checkMode==='row' ? '每条记录单独比较，例如逾期天数' : grouped ? '各组分别计算，选择能相加的数值列' : '按整列合计判断'}}</small>
            </div>
            <UiSelect
              v-model="ruleForm.op"
              label="比较方式"
              :options="RULE_OPERATORS"
              :error="ruleErrors.op"
              :disabled="!canManage || savingRule"
            />
            <UiField
              v-model="ruleForm.threshold"
              type="number"
              label="提醒数值"
              placeholder="可填小数"
              :error="ruleErrors.threshold"
              :disabled="!canManage || savingRule"
            />
            <UiSelect v-model="ruleForm.recipient" searchable label="站内提醒接收人" :options="recipients" :disabled="savingRule || !canManage" />
            <p v-if="recipientsError" role="alert">其他接收人暂时无法读取。<UiButton variant="ghost" size="sm" @click="loadRecipients">重新读取</UiButton></p>
            <details class="expiry" :open="advancedRule || Boolean(ruleErrors.maxAgeDays)" @toggle="advancedRule=$event.target.open">
              <summary>检查文件是否过期{{ruleForm.maxAgeDays ? ' · 超过 '+ruleForm.maxAgeDays+' 天' : '（可选）'}}</summary>
              <UiField v-model="ruleForm.maxAgeDays" type="number" label="版本超过多少天提醒更新（可选）" placeholder="留空不限，超期将暂停本次判断" :error="ruleErrors.maxAgeDays" :disabled="savingRule || !canManage" />
            </details>
            <UiSelect class="rule-frequency" v-model="ruleForm.interval" label="检查频率" :options="intervals" :disabled="savingRule || !canManage" />
            <div class="actions">
              <UiButton
                variant="primary"
                :loading="savingRule"
                :disabled="savingRule || readingColumns || dataFilesLoading || !canManage || (ruleForm.versionPolicy === 'fixed' && ruleVersionStale)"
                :label="readingColumns ? '正在核对表头…' : draftSource ? '确认并启用' : '保存巡检'"
                data-testid="create-rule"
                @click="addRule"
              />
              <UiButton variant="ghost" label="取消填写" :disabled="savingRule || !canManage"
                data-testid="cancel-rule-draft" @click="cancelDraft" />
            </div>
            <UiErrorState
              v-if="ruleSaveFailure"
              :title="ruleSaveFailure.title"
              :description="ruleSaveFailure.description"
              :code-label="ruleSaveFailure.codeLabel"
              :retryable="ruleSaveFailure.retryable"
              retry-text="再试一次"
              :busy="savingRule"
              dense
              @retry="addRule"
            />
          </div>
        </section>
      </div>
    </div>
  </div>
</template>

<style scoped>
.alert-context h4 { margin:0; font-size:16px }
.alert-context p { font-size:14px; margin:8px 0; line-height:1.6 }
.graph-entry-link { display: inline-block; margin: 4px 0; color: inherit; font-weight: 650; text-decoration: underline; }
.head-stats {
  display: grid;
  grid-template-columns: repeat(2, minmax(90px, 1fr));
  gap: var(--s-2);
}

.mini-stat {
  display: grid;
  gap: var(--s-1);
  padding: var(--s-3);
}

.mini-stat span {
  color: var(--muted);
  font-size: 10px;
}

.mini-stat strong {
  color: var(--cyan);
  font-family: var(--font-mono);
  font-size: 20px;
}

.panel-grid.focused { grid-template-columns: minmax(0, 1fr); width:min(100%, 930px); margin-inline:auto; }
.panel-grid.focused .record-body { font-size:15px; line-height:1.65; }
.panel-grid.focused .record-body > strong { font-size:18px; }
.panel-grid.focused .record-item { position:relative; }
.panel-grid.focused .record-body { flex:1; }
@media(min-width:760px) {
  .panel-grid.focused .record-meta { position:absolute; right:12px; top:12px; }
  .panel-grid.focused .record-body > strong { display:block; padding-right:138px; }
}
.panel-grid.focused .alert-actions { margin-top:12px; }
.panel-grid {
  display: grid;
  grid-template-columns: 1.15fr .85fr;
  gap: var(--s-4);
  align-items: start;
}

.side-stack {
  display: grid;
  gap: var(--s-4);
}

.record-list,
.rule-form {
  display: grid;
  gap: var(--s-2);
  min-width: 0;
}

.record-item,
.rule-item {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--s-3);
  padding: var(--s-3);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
}

.record-body {
  min-width: 0;
}

.record-body strong {
  color: var(--text);
  font-size: var(--t-sm);
  font-weight: 600;
}

.record-analysis,
.rule-rule,
.rule-version {
  display: block;
  margin: var(--s-1) 0 0;
  color: var(--muted);
  font-size: var(--t-xs);
  line-height: 1.6;
  overflow-wrap: anywhere;
}

.rule-data-source {
  display: grid;
  gap: var(--s-1);
  min-width: 0;
}

.rule-data-source__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: var(--s-2);
  color: var(--muted);
  font-size: var(--t-xs);
}

.rule-data-source__hint,
.rule-data-source__version,
.rule-data-source__error {
  margin: 0;
  font-size: var(--t-xs);
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.rule-data-source__hint,
.rule-data-source__version {
  color: var(--muted);
}

.rule-data-source__error {
  color: var(--danger);
}

.rule-form :deep(.ui-select),
.rule-form :deep(.ui-select__trigger),
.rule-form :deep(.ui-select__value) {
  min-width: 0;
  max-width: 100%;
}

.rule-form :deep(.ui-select__value) {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.rule-form :deep(.ui-select__option) {
  overflow-wrap: anywhere;
}

.rule-comparison-toggle {
  display: flex;
  gap: .5rem;
  align-items: center;
}

.rule-comparison-toggle input {
  flex: none;
  width: 1rem;
  height: 1rem;
  min-height: 0;
}

.record-analysis {
  display: -webkit-box;
  overflow: hidden;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
}

.record-meta {
  display: flex;
  flex-shrink: 0;
  align-items: center;
  gap: var(--s-2);
}

.alert-summary {
  display: grid;
  gap: var(--s-1);
  margin-block: var(--s-2);
  font-size: var(--t-sm);
  overflow-wrap: anywhere;
}

.alert-summary p {
  margin: 0;
}

.alert-close-note {
  white-space: pre-wrap;
}

.alert-ledger {
  margin-top: var(--s-2);
}

.alert-ledger > .ledger-line {
  margin-top: var(--s-1);
}

.ledger-line {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: var(--s-2);
  margin: 0;
  color: var(--muted);
  font-size: var(--t-xs);
}

.ledger-label,
.ledger-dept {
  color: var(--ink-faint);
}

.ledger-who,
.ledger-at {
  font-family: var(--font-mono);
}

.ledger-line[data-recorded='no'] .ledger-who,
.ledger-line[data-recorded='no'] .ledger-at {
  color: var(--ink-faint);
}

.chip[data-status='open'] {
  color: var(--cyan);
}

.chip[data-status='acknowledged'] {
  color: var(--amber);
}

.chip[data-status='closed'],
.chip[data-status='unknown'] {
  color: var(--ink-faint);
}

.alert-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--s-2);
  margin-top: var(--s-2);
}

.alert-filters {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 10rem), 1fr));
  align-items: start;
  gap: var(--s-2);
  margin-bottom: var(--s-3);
}

.alert-filter-actions {
  display: flex;
  margin-top: 22px;
  flex-wrap: wrap;
  gap: var(--s-2);
}

.assign-form {
  display: grid;
  min-width: 0;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--s-2);
  margin-top: var(--s-2);
}

.assignee-search { display: grid; gap: 5px; min-width: 0; font-size: var(--t-sm); }
.assign-form :deep(.ui-button) { min-height: 44px; }
@media (max-width: 700px) {
  .alert-filters { grid-template-columns: minmax(0, 1fr); }
  .alert-filter-actions { margin-top: 0; }
}

.alert-action-error {
  margin-top: var(--s-2);
}

.receipt[data-kind='degraded'] {
  border-left-color: var(--amber);
}

.lead-note,
.foot-note {
  margin: var(--s-2) 0 0;
  color: var(--muted);
  font-size: var(--t-xs);
  line-height: 1.6;
}

.foot-note {
  color: var(--ink-faint);
}

.receipt {
  margin-top: var(--s-3);
  padding: var(--s-3);
  border: 1px solid var(--line);
  border-left: 3px solid var(--cyan);
  border-radius: var(--radius-sm);
}

.receipt strong {
  color: var(--text);
  font-size: var(--t-sm);
}

.receipt p {
  margin: var(--s-1) 0 0;
  color: var(--muted);
  font-size: var(--t-xs);
  line-height: 1.6;
}

.actions {
  display: flex;
  align-items: center;
  gap: var(--s-3);
  margin-top: var(--s-2);
}

@media (max-width: 760px) {
  .panel-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .panel-card,
  .side-stack {
    min-width: 0;
  }

  .record-item {
    flex-direction: column;
  }

  .rule-item {
    flex-wrap: wrap;
    min-width: 0;
  }

  .record-body {
    width: 100%;
    overflow-wrap: anywhere;
  }

  .record-meta {
    flex-wrap: wrap;
    min-width: 0;
  }
}
.panel-grid.inspections {grid-template-columns:minmax(0,1fr)}
.inspection-tabs,.check-modes {display:flex;gap:5px;padding:4px;background:var(--surface-3);border-radius:12px;width:fit-content;max-width:100%}
.inspection-tabs button,.check-modes button,.add-task {display:flex;align-items:center;justify-content:center;gap:6px;font:inherit;font-weight:600;color:var(--ink-soft);background:transparent;border:1px solid transparent;border-radius:9px;min-height:42px;padding:8px 23px;cursor:pointer}
.inspection-tabs button[aria-pressed=true],.check-modes button[aria-pressed=true] {background:white;color:var(--accent-hover);border-color:var(--line-strong);box-shadow:var(--shadow-1)}
.inspection-heading h4,.new-rule {font-size:18px;margin:0}
.add-task {background:var(--accent);color:white;padding:8px 16px}
.side-stack {grid-template-columns:minmax(0,1fr) minmax(0,1fr);align-items:start}
.task-list {display:grid;gap:14px;min-width:0}
.new-rule,.rule-item strong {display:flex;align-items:center;gap:9px}
.new-rule {border-bottom:1px solid var(--line);padding-bottom:16px}
.new-rule + .draft-note {margin:12px 0}
.draft-note {display:grid;gap:5px;padding:12px 14px;color:var(--ink);line-height:1.6;background:var(--surface-3);border:1px solid var(--line-strong);border-radius:10px;font-size:14px;overflow-wrap:anywhere}
.composition summary {color:var(--accent-hover);cursor:pointer;padding-block:6px}
.draft-note.blocked {background:color-mix(in srgb, var(--warning) 8%, var(--surface-1));color:var(--warning);border-color:color-mix(in srgb, var(--warning) 26%, var(--surface-1))}
.save-receipt a,.inspection-head a {display:inline-block;color:var(--accent-hover);font-size:14px;font-weight:600;padding:6px}
.new-rule svg,.rule-item svg {color:var(--accent);flex:none}
.check-modes {width:100%}
.check-modes button {flex:1;padding:6px}
.rule-item {padding:16px;border:0;border-bottom:1px solid var(--line);border-radius:0;flex-wrap:wrap;overflow-wrap:anywhere}
.rule-item:focus-within,.rule-item:hover {border-radius:10px;background:var(--surface-3);box-shadow:inset 3px 0 var(--accent)}
.rule-item .record-meta {display:flex;flex-direction:row;flex-wrap:wrap;align-items:center;gap:6px}
.rule-item .enabled,.save-receipt {background:color-mix(in srgb, var(--success) 8%, var(--surface-1));color:var(--success)}
.save-receipt,.match-list {padding:12px;border-radius:10px;overflow-wrap:anywhere}
.rule-item .graph-entry-link {color:var(--accent-hover);font-size:13px;text-decoration:none}
.match-list {background:var(--surface-0);margin:12px 0}
.match-list article {background:white;border:1px solid var(--line);padding:12px;margin-top:10px;line-height:1.9;border-radius:8px}
.rule-form {gap:14px}
.rule-form :deep(.ui-button--primary) {flex:1}
.receipt a {display:block;color:var(--accent-hover);margin-top:10px}
@media(max-width:1050px) {
  .side-stack {grid-template-columns:minmax(0,1fr)}
  .inspection-tabs {width:100%;gap:1px}
  .inspection-tabs button {font-size:14px;flex:1;padding:8px 0}
  .inspection-heading h4 {font-size:16px}
  .rule-item {padding:14px 4px}
  .rule-item .record-meta {gap:2px}
}
@media(max-width:380px) {.inspection-tabs button {font-size:12px}}
.panel-head.inspection-head {border:none;background:transparent;padding:0;box-shadow:none;min-height:0}
.inspection-head h3 {margin:0}
.inspection-heading {margin-bottom:0;gap:4px}
.inspection-heading .actions {display:flex;align-items:center;gap:8px}
.match-field {display:grid;grid-template-columns: minmax(70px, 38%) 1fr;gap:10px;font-size:14px}
.match-field span {color:var(--ink-soft)}
.match-field .hot {color:var(--danger)}
.receipt[data-kind=hit] {background:color-mix(in srgb, var(--danger) 8%, var(--surface-1));border-color:color-mix(in srgb, var(--danger) 26%, var(--surface-1));color:var(--danger)}
.receipt[data-kind=clear] {background:color-mix(in srgb, var(--success) 8%, var(--surface-1));border-color:color-mix(in srgb, var(--success) 26%, var(--surface-1));color:var(--success)}
.receipt[data-kind=unknown] {background:color-mix(in srgb, var(--warning) 8%, var(--surface-1));border-color:color-mix(in srgb, var(--warning) 26%, var(--surface-1));color:var(--warning)}
.rule-form .actions {display:flex}
@media(max-width:600px) {
 .inspection-heading h4 {font-size:15px}
 .inspection-heading .add-task {font-size:14px;min-height:36px;padding:6px 9px}
 .inspection-heading .actions {gap:4px}
 .match-list {padding:10px}
 .match-list article {padding:9px}
 .rule-item .record-meta {max-width:100%;flex-shrink:1}
}
.rule-form {grid-template-columns:repeat(2,minmax(0,1fr));gap:10px 14px}
.rule-form > * {grid-column:span 2}
.rule-form > .ui-field,.rule-form > .ui-select {grid-column:span 1}
.rule-form > .rule-query,.rule-form > .ui-field:has(.ui-field__hint) {grid-column:span 2}
.rule-form .expiry {grid-column:span 2;order:1}
.rule-form .expiry summary {cursor:pointer;color:var(--ink);padding:5px 0}
.rule-form .actions,.rule-form :deep(.ui-error-state) {order:2}
.rule-form .inspection-source :deep(.ui-select__label) {position:absolute;clip-path:inset(50%);width:1px;height:1px;overflow:hidden}
.rule-form .rule-data-source__head {font-size:14px}
.rule-form :deep(.ui-field input),.rule-form :deep(.ui-select__trigger) {min-height:40px;height:40px}
.rule-form .actions {background:white;padding:10px 0}
.task-list .rule-item {display:grid;grid-template-columns:minmax(0,1fr) auto;gap:8px}
.task-list .rule-item strong{font-size:15px}
.task-list .rule-item .record-meta {max-width:152px;justify-content:flex-end}
@media(max-width:680px) {
 .rule-form {display:flex;flex-direction:column;gap:12px}
 .task-list .rule-item {grid-template-columns:minmax(0,1fr)}
 .task-list .rule-item .record-meta {max-width:100%;justify-content:start}
 .rule-form .actions {position:static}
}
.column-picker {display:grid;gap:6px;font-size:14px;min-width:0;color:var(--ink-soft)}
.column-picker small {font-size:13px;overflow-wrap:anywhere}
.column-error {color:var(--danger)}
</style>
