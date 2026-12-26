<script>
import { generatedReportSuffix } from '../lib/artifactNames'
/**
 * ArtifactList —— 分析产物列表（W2-1：接上后端已交付但界面用不到的两条契约）
 *
 * 看板 §4O.2 记着的两条悬空：R2 的 GET /api/v1/artifacts 分页列表在前端 0 消费者；
 * R8 的 DELETE /api/v1/artifacts/{id} 与 DELETE /data-files/{filename} 没有任何删除入口
 * —— 误生成的图表与误传的数据在界面上删不掉，存量清理只能走脚本。这个组件接上列表与
 * 产物侧删除，数据文件侧的删除入口在 DataPanel.vue。
 *
 * 三条判据写在代码里，不靠 review 记忆：
 *   ① 四态各有唯一出口，顺序即语义：进行 -> 失败 -> 空 -> 列表。判据集中在 listFace() 一个
 *      纯函数里，模板只认它的返回值。「无权限」与「空列表」是两张脸而不是两张同样的人：
 *      403 走 UiErrorState 且 retryable=false（权限不是重试能试出来的），200 空数组走
 *      UiEmptyState。空列表是 200 响应、走不到 catch，所以两条路径天然不会互相冒充。
 *   ② 产物字节只从带 Bearer 的通道取：lib/artifacts.js 的 fetchArtifactBlob（全站唯一的
 *      axios 实例挂 Authorization）。content_url / download_url 一律不进 <img :src>、
 *      <a :href> 或 window.open —— 那些请求不带 Authorization，会把 401/403 伪装成
 *      「图坏了」（ChartViewer.vue:8-10 同一条判据）。界面上出现过的地址只有 blob: 地址。
 *   ④ 来源那一格（R509）两张脸不并成一格：后端登记过就报出那一轮/那一笔请求，没登记就明说
 *      「没有登记它是哪一次产生的」。这一格只读列表行的 session_id / request_id 两枚可空列
 *      （migrations/0017），不借创建时间、owner 或访问者身份猜一个来源。
 *   ③ 删除是两步内联确认，不用 window.confirm：第一次点击把按钮变成「确认删除？」，第二次
 *      点击才发 DELETE。状态机是 advanceDelete() 这个纯函数，点另一行只会把待确认挪到那一行
 *      （返回 arm 而不是 execute），所以一次错位点击不可能删掉没点过的行。DataPanel 的数据
 *      文件删除共用同一个状态机，两处行为不会各写一遍再各自漂移。
 *
 * 文案纪律（B-5 ②）：给人看的句子只说人话 + 下一步，后端码名走 lib/errcodes.js 的独立通道，
 * 不进正文。artifact_type 的原始值只进 data-artifact-type 属性供排查与 e2e 取数，屏上显示的
 * 是 artifactTypeLabel() 的中文；未知类型宁可说「分析产物」也不回显后端原串。
 *
 * 视觉：只借 theme.css 的既有类（.section-head / .chip）与 var(--*) 令牌，零裸色值；
 * 按钮一律用 UiButton 原语，不手搓第二套控件。
 */
export default { name: 'ArtifactList' }

/** 一页取多少条。后端 MAX_LIST_LIMIT=100（app/api/v1/artifacts.py），20 够一屏，超出走「读取更多」。 */
export const ARTIFACT_PAGE_SIZE = 20

const TYPE_LABELS = {
  chart: '图表',
  report: '报告',
  document: '文档',
  export: '导出数据',
  table: '数据表',
}

/** 产物类型 -> 中文。未知值给通用说法，绝不把后端原串画上屏。 */
export function artifactTypeLabel(value) {
  const key = typeof value === 'string' ? value.trim().toLowerCase() : ''
  return TYPE_LABELS[key] || '分析成果'
}

/** 时间点按浏览器本地显示，未标时区的旧记录与业务日期保留原值。 */
export function formatArtifactTime(value, includeSeconds = false) {
  const raw = typeof value === 'string' ? value.trim() : ''
  if (!raw) return ''
  const parts = /^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})(:\d{2})?/.exec(raw)
  if (!parts) return raw.replace('T', ' ')
  if (/(?:Z|[+-]\d{2}:?\d{2})$/i.test(raw)) {
    const date = new Date(raw.replace(' ', 'T'))
    if (Number.isFinite(date.getTime())) {
      const pad = n => String(n).padStart(2, '0')
      const day = [date.getFullYear(), pad(date.getMonth() + 1), pad(date.getDate())].join('-')
      const clock = [date.getHours(), date.getMinutes()]
      if (includeSeconds && parts[3]) clock.push(date.getSeconds())
      return day + ' ' + clock.map(pad).join(':')
    }
  }
  return parts[1] + ' ' + parts[2] + (includeSeconds && parts[3] || '')
}

/** 过期时间只在后端真给了的时候说，且只给到日：时刻级的过期提醒没有可操作的余地。 */
export function artifactExpiryText(value) {
  const stamp = formatArtifactTime(value)
  return stamp ? '有效期至 ' + stamp.slice(0, 10) : ''
}

/**
 * 「这一条是哪一次产生的」那一格的两张脸（R509）。
 *
 * 两枚键在后端是**可空列**（migrations/0017），没登记就整格缺席，所以这里只有两种可能：
 *   登记过 -> 说得出是哪一次问答 / 哪一笔请求，报的是行里那两枚原值；
 *   没登记 -> 明说「没有登记」，不画「—」、不画 0、不画空串，也不借创建时间或 owner 猜一轮。
 * 两张脸必须由 face 分开，模板按 face 分支渲染，谁都不许顶替谁。
 */
export const LINEAGE_UNRECORDED_TEXT = '没有记录来源'

export function lineageView(source) {
  const row = source && typeof source === 'object' ? source : {}
  const session = typeof row.sessionId === 'string' ? row.sessionId.trim() : ''
  const request = typeof row.requestId === 'string' ? row.requestId.trim() : ''
  if (!session && !request) {
    return { face: 'unrecorded', text: LINEAGE_UNRECORDED_TEXT, title: LINEAGE_UNRECORDED_TEXT }
  }
  const parts = []
  if (session) parts.push('问答 ' + session)
  if (request) parts.push('请求 ' + request)
  const text = '来自 ' + parts.join(' · ')
  return { face: 'lineage', text, title: text }
}

/** 后端行 -> 视图模型。snake_case 字段名只在这一个函数里出现，模板里全是视图字段。 */
export function mapArtifactRow(row) {
  const source = row && typeof row === 'object' ? row : {}
  const filename = String(source.filename || '未命名成果')
  const typeRaw = String(source.artifact_type || '')
  const generatedReportName = typeRaw === 'report' && generatedReportSuffix.test(filename)
  const businessPeriods = Array.isArray(source.business_periods) ? source.business_periods : []
  const sections = businessPeriods.filter(p => p.section)
  const combined = sections.length === 2 && sections[0].source === sections[1].source
  const generatedChart = typeRaw === 'chart' && /^[a-f0-9]{10,64}(?:-[a-z0-9_]{8})?\.(?:png|jpg|webp|svg)$/i.test(filename)
  const compactVersion = /:v([1-9]\d*)$/i.exec(source.source_version_id || '')
  const chartTitle = String(source.title || '分析图表')
  const chartDate = businessPeriods.length === 1
    ? [businessPeriods[0].start, businessPeriods[0].end].filter((value, i, all) => value && all.indexOf(value) === i).join(' 至 ')
    : ''
  const view = {
    sourceFile: String(source.source_filename || ''),
    observedPeriod: String(source.observed_period || ''),
    artifactId: String(source.artifact_id || ''),
    filename,
    title: generatedChart ? (chartDate ? chartTitle + ' · ' + chartDate : chartTitle) : generatedReportName ? filename.replace(generatedReportSuffix, '') : filename,
    businessPeriod: (combined ? [sections[0]] : businessPeriods).map(p =>
      (p.section && !combined && p.section !== '汇总与明细' ? p.section + ' ' : '') + (p.start === p.end ? p.start : p.start + ' 至 ' + p.end)).join('、'),
    typeRaw,
    typeLabel: artifactTypeLabel(source.artifact_type),
    contentUrl: String(source.content_url || ''),
    downloadUrl: String(source.download_url || ''),
    createdAt: formatArtifactTime(source.created_at, generatedReportName),
    expiryText: artifactExpiryText(source.expires_at),
    sessionId: String(source.session_id || '').split(':')[0],
    requestId: String(source.request_id || ''),
    version: sections.length > 1 && !combined ? '各部分的期间和版本请查看下方来源' : compactVersion ? (source.source_version_label?.startsWith('历史成果') ? '历史成果 · ' : '') + '生成时使用第 ' + compactVersion[1] + ' 版数据' : '',
    sourceVersionLabel: sections.length ? (combined ? sections[0].source : sections.map(p => p.section + ' · ' + p.source).join('，')) : String(source.source_version_label || ''),
    sourceArtifactIds: Array.isArray(source.source_artifact_ids) ? source.source_artifact_ids : [],
    sourceAlertId: source.source_alert_id || null,
  }
  return {
    ...view,
    lineage: sections.length ? { face: 'lineage', text: '来自报告定制', title: '来自报告定制' } : lineageView(view),
  }
}

/** 四态判定：进行 -> 失败 -> 空 -> 列表。失败必须先于「空」被否掉，否则读不到列表会被说成没有产物。 */
export function listFace(state) {
  if (state.loading) return 'loading'
  if (state.errorText) return 'error'
  if (!Number(state.rowCount)) return 'empty'
  return 'list'
}

/** 列表失败态的三件套：无权限与「坏了」各一句人话，只有后者配重试。 */
export function listErrorView(state) {
  const denied = Boolean(state.denied)
  return {
    title: denied ? '没有权限查看分析成果' : '成果列表加载失败',
    description: denied
      ? '当前账号没有查看分析成果的权限，请联系管理员开通。'
      : state.detail || '分析成果列表加载失败，请稍后重试。',
    retryable: !denied,
  }
}

/**
 * 取内容失败态：没权限与坏了分开，坏了才允许再取一次（fetchArtifactBlob 已把错误归成人话）。
 * retryable 只有两个来源：调用方明确说「再试也没用」（这一行根本没有取字节的地址、
 * 或 lib/artifacts.js 的分类器判定不可重试）。没有人说不能重试时默认允许。
 */
export function openErrorView(state) {
  const denied = Boolean(state.denied)
  return {
    title: denied ? '没有权限打开这份成果' : '这份成果没能打开',
    description: denied
      ? '当前账号没有查看这份内容的权限，请联系管理员开通。'
      : state.detail || '文件加载失败，请稍后重试。',
    retryable: !denied && state.retryable !== false,
  }
}

/**
 * 删除失败态。retryable 恒为 false，这不是偷懒而是保留判据：失败卡上放一个直接重发 DELETE 的
 * 按钮，等于把两步确认压成一步。用户再点一次「删除」会重新走 arm -> execute。
 */
export function deleteErrorView(state) {
  const subject = state.subject || '这份成果'
  const denied = Boolean(state.denied)
  return {
    title: denied ? '没有权限删除' + subject : subject + '没能删除',
    description: denied
      ? '当前账号没有删除它的权限，请联系管理员开通。'
      : state.detail || '删除没有完成，请稍后再试。',
    retryable: false,
  }
}

/**
 * 两步内联确认状态机（DataPanel 的数据文件删除共用这一个实现）。
 * idle = 没有可删目标；arm = 第一次点击，只把按钮改成确认文案；execute = 同一目标第二次点击。
 * 换目标只会返回 arm，永远不会因为「上一行点过一次」就把这一行顺手删掉。
 */
export function advanceDelete(pendingId, targetId) {
  const target = typeof targetId === 'string' ? targetId : ''
  if (!target) return 'idle'
  return pendingId === target ? 'execute' : 'arm'
}

/** 这一行是不是「等待确认」的那一行。 */
export function isPendingDelete(pendingId, itemId) {
  return Boolean(itemId) && pendingId === itemId
}

/** 删除按钮的三档文案：常态 / 待确认 / 删除中。 */
export function deleteButtonLabel(state) {
  if (state.busy) return '删除中…'
  return state.pending ? '确认删除？' : (state.label || '删除')
}

/**
 * 取字节的地址：content_url 优先，后端没给才退到 download_url。
 * 两个地址都只能从 fetchArtifactBlob 走（带 Bearer），任何情况下不进 <img :src> 或 <a :href>。
 */
export function openTargetUrl(row) {
  const source = row && typeof row === 'object' ? row : {}
  return String(source.contentUrl || source.downloadUrl || '')
}

/** 取回来的字节是不是可以就地显示的图片。 */
export function isOpenableImage(mediaType) {
  return String(mediaType || '').toLowerCase().startsWith('image/')
}

/** 打开按钮的三档文案：常态 / 正在取字节 / 已展开（再点收起）。 */
export function openButtonLabel(state) {
  if (state.busy) return '打开中…'
  return state.previewing ? '收起' : '打开'
}
</script>

<script setup>
import { useWorkspaceAccess } from '../composables/useWorkspaceAccess'
const access = useWorkspaceAccess()
import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import RelatedEvidence from './project-graph/RelatedEvidence.vue'
import ReportTemplates from './ReportTemplates.vue'
import SourceChart from './SourceChart.vue'
const evidenceId = ref('')
const PdfPages = defineAsyncComponent(() => import('./PdfPages.vue'))
import { errorDetail, http, isPermissionDenied } from '../lib/http'
import { downloadArtifactFile, fetchArtifactBlob } from '../lib/artifacts'
import UiSearchSuggestions from './ui/UiSearchSuggestions.vue'
import { sortSuggestions, useSearchSuggestions } from '../composables/useSearchSuggestions'
import { UiButton, UiEmptyState, UiErrorState, UiLoadingState } from './ui'

const router = useRouter()
const targetedArtifactId = computed(() => {
  const route = router?.currentRoute.value
  return route?.name === 'artifacts' && typeof route.query?.artifact === 'string' ? route.query.artifact : ''
})
const rows = ref([])
const total = ref(0)
const offset = ref(0)
const hasMore = ref(false)
const loading = ref(false)
const loadingMore = ref(false)
const loadError = ref('')
const loadDenied = ref(false)
// R291：详情区（UiErrorState 的 raw-error）要的是错误对象本身，不是任何加工后的句子。
// 这一格存列表那一发 catch 到的原物；它来自 http.js 的 GET /artifacts，不经 lib/artifacts.js。
const loadErrorSource = ref(null)
const moreError = ref('')
const search = ref('')
const periodFrom = ref('')
const periodTo = ref('')
const filters = ref({})
const filterError = ref('')
const filtering = computed(() => Object.keys(filters.value).length > 0)
const { active, items, status, more } = useSearchSuggestions(search, [periodFrom, periodTo], async (q, signal) => {
  if (periodFrom.value && periodTo.value && periodFrom.value > periodTo.value) {
    return { status: '结束日期须在开始日期当天或之后。' }
  }
  const { data } = await http.get('/artifacts', {
    params: { search: q, period_from: periodFrom.value || undefined, period_to: periodTo.value || undefined,
      limit: 20, offset: 0, _ts: Date.now() },
    signal, timeout: 12000,
  })
  const options = data.artifacts.map(mapArtifactRow).map(row => ({
    category: row.typeLabel, label: row.title,
    detail: [row.createdAt, !row.title.includes(row.businessPeriod) && row.businessPeriod].filter(Boolean).join(' · '), row,
  }))
  return { items: sortSuggestions(options, q), more: data.has_more || options.length > 5 }
})

const pendingDelete = ref('')
const deletingId = ref('')
const openingId = ref('')
const previewId = ref('')
const previewUrl = ref('')
const previewPdf = ref(false)
const previewItem = ref(null)
const pdfDialog = ref(null)
let previewOrigin = null
let downloadToken = 0
let downloadController
const downloadingId = ref('')
const downloadError = ref('')
const actionError = ref(null)
// R291：同上，与 actionError 同生同灭。发不发 GET 失败、还是压根没有错误对象（无地址那一发），
// 这一格就留 null —— 没有原文就不长详情区，前端不替后端编一句话。
const actionErrorSource = ref(null)

let activeHandle = null
let openToken = 0

const face = computed(() => listFace({
  loading: loading.value,
  errorText: loadError.value,
  rowCount: rows.value.length,
}))
const listView = computed(() => listErrorView({ denied: loadDenied.value, detail: loadError.value }))
const actionView = computed(() => actionError.value || {})

function findRow(artifactId) {
  return rows.value.find(row => row.artifactId === artifactId)
    || (previewItem.value?.artifactId === artifactId ? previewItem.value : null)
}

/** blob: 地址只有一个，换一条产物或卸载时先释放上一个，不给演示留一地内存。 */
function releasePreview() {
  downloadController?.abort()
  downloadController = undefined
  ++downloadToken
  downloadingId.value = ''
  pdfDialog.value?.close()
  const origin = previewOrigin
  previewOrigin = null
  if (origin) nextTick(() => origin.isConnected && origin.focus({ preventScroll: true }))
  if (activeHandle) activeHandle.revoke()
  activeHandle = null
  previewId.value = ''
  previewItem.value = null
  previewUrl.value = ''
  previewPdf.value = false
  downloadError.value = ''
}

function dropList() {
  evidenceId.value = ''
  rows.value = []
  total.value = 0
  offset.value = 0
  hasMore.value = false
  pendingDelete.value = ''
}

async function loadArtifacts(options) {
  const append = Boolean(options && options.append)
  if (append ? loadingMore.value || loading.value : loading.value) return
  if (append) { loadingMore.value = true; moreError.value = '' } else { loading.value = true; loadError.value = ''; loadDenied.value = false; loadErrorSource.value = null }
  const requestOffset = append ? offset.value : 0
  try {
    // _ts 沿用 DataPanel 读列表的防缓存写法；后端多余查询参数不校验，不影响 limit/offset 判定。
    const res = await http.get('/artifacts', {
      params: { limit: ARTIFACT_PAGE_SIZE, offset: requestOffset, _ts: Date.now(), ...filters.value, artifact_id: targetedArtifactId.value || undefined },
    })
    const page = Array.isArray(res.data.artifacts) ? res.data.artifacts : []
    const mapped = page.map(mapArtifactRow)
    const returned = Number(res.data.returned ?? mapped.length)
    rows.value = append ? rows.value.concat(mapped) : mapped
    total.value = Number(res.data.total ?? mapped.length)
    hasMore.value = Boolean(res.data.has_more)
    offset.value = requestOffset + returned
  } catch (err) {
    const denied = isPermissionDenied(err)
    const detail = errorDetail(err, append ? '无法加载更多成果' : '分析成果列表加载失败')
    if (append) {
      moreError.value = detail
    } else {
      dropList()
      loadDenied.value = denied
      loadError.value = detail
      loadErrorSource.value = err
    }
  } finally {
    if (append) loadingMore.value = false
    else loading.value = false
  }
}

function reload() {
  ++openToken
  openingId.value = ''
  releasePreview()
  loadError.value = ''
  loadDenied.value = false
  loadErrorSource.value = null
  moreError.value = ''
  actionError.value = null
  actionErrorSource.value = null
  loadArtifacts()
}

function applyFilters() {
  if (loading.value || loadingMore.value) return
  filterError.value = ''
  if (periodFrom.value && periodTo.value && periodFrom.value > periodTo.value) {
    filterError.value = '结束日期须在开始日期当天或之后。'
    return
  }
  filters.value = {
    ...(search.value.trim() ? { search: search.value.trim() } : {}),
    ...(periodFrom.value ? { period_from: periodFrom.value } : {}),
    ...(periodTo.value ? { period_to: periodTo.value } : {}),
  }
  reload()
}

function clearFilters() {
  search.value = ''
  periodFrom.value = ''
  periodTo.value = ''
  applyFilters()
}

// 挂载即取第一发：这枚组件自己取数，谁都不许替它按刷新（DataPanel 读文件列表同一写法）。
onMounted(reload)

function noteAction(view, kind, artifactId, source) {
  actionErrorSource.value = source || null
  actionError.value = {
    title: view.title,
    description: view.description,
    retryable: view.retryable,
    kind,
    artifactId,
  }
}

/** 非图片产物（报告、导出表）取回来后交给浏览器另存：地址是 blob:，不是产物地址。 */
function saveBlob(handle, item) {
  const link = document.createElement('a')
  link.href = handle.objectUrl
  link.download = item.filename || 'artifact'
  link.click()
}

async function downloadArtifact(item) {
  if (!item || downloadingId.value) return
  const token = ++downloadToken
  downloadingId.value = item.artifactId
  downloadError.value = ''
  try {
    downloadController = new AbortController()
    await downloadArtifactFile(item.artifactId, { signal: downloadController.signal })
  } catch (err) {
    if (token === downloadToken) downloadError.value = errorDetail(err, '文件没能下载，请重试。')
  } finally {
    if (token === downloadToken) downloadingId.value = ''
  }
}

async function openArtifact(item) {
  if (!item) return
  if (previewId.value === item.artifactId) { releasePreview(); return }
  if (openingId.value) return
  const target = openTargetUrl(item)
  if (!target) {
    noteAction(openErrorView({ denied: false, retryable: false, detail: '暂时无法打开这份文件，请刷新成果列表。' }), 'open', item.artifactId)
    return
  }
  const token = ++openToken
  const trigger = globalThis.document?.activeElement
  openingId.value = item.artifactId
  actionError.value = null
  actionErrorSource.value = null
  try {
    const handle = await fetchArtifactBlob(target)
    if (token !== openToken) { handle.revoke(); return }
    releasePreview()
    activeHandle = handle
    previewItem.value = item
    if (isOpenableImage(handle.mediaType)) {
      previewOrigin = trigger
      previewId.value = item.artifactId
      previewUrl.value = handle.objectUrl
    } else if (handle.mediaType === 'application/pdf' || item.filename?.toLowerCase().endsWith('.pdf')) {
      previewId.value = item.artifactId
      previewUrl.value = handle.objectUrl
      previewOrigin = trigger
      previewPdf.value = true
    } else {
      saveBlob(handle, item)
    }
  } catch (err) {
    if (token !== openToken || err.code === 'aborted') return
    // retryable 吃 fetchArtifactBlob 带回来的分类结果：404「内容已被移除」再配一个重试按钮，
    // 只会把同一句失败读第二遍（lib/artifacts.js:55 已把 retryable 挂在 error 上）。
    noteAction(
      openErrorView({ denied: isPermissionDenied(err), detail: err.message || '', retryable: err.retryable }),
      'open',
      item.artifactId,
      // 这一枚 err 就是 lib/artifacts.js 重建并 attachRawText 过的那一发的真身（R291 的病因现场）
      err,
    )
  } finally {
    if (token === openToken) {
      openingId.value = ''
      await nextTick()
      if (token === openToken && previewId.value && !pdfDialog.value?.open) pdfDialog.value?.showModal()
    }
  }
}

function retryAction() {
  const note = actionError.value
  if (!note || note.kind !== 'open') return
  openArtifact(findRow(note.artifactId))
}

async function removeArtifact(item) {
  if (!item || deletingId.value) return
  deletingId.value = item.artifactId
  actionError.value = null
  actionErrorSource.value = null
  try {
    await http.delete('/artifacts/' + encodeURIComponent(item.artifactId))
    if (previewId.value === item.artifactId) releasePreview()
    rows.value = rows.value.filter(row => row.artifactId !== item.artifactId)
    total.value = Math.max(0, total.value - 1)
    // 后端 newest-first（R2 的排序判据）：删掉一行会让后面每行的下标前移一位，
    // 不把 offset 也退一格，下一页会整行漏掉一条。
    offset.value = Math.max(0, offset.value - 1)
  } catch (err) {
    noteAction(deleteErrorView({ denied: isPermissionDenied(err), detail: errorDetail(err, '') }), 'delete', item.artifactId, err)
  } finally {
    deletingId.value = ''
  }
}

function requestDelete(item) {
  if (!item || deletingId.value || loading.value || loadingMore.value) return
  const step = advanceDelete(pendingDelete.value, item.artifactId)
  if (step === 'arm') { pendingDelete.value = item.artifactId; actionError.value = null; actionErrorSource.value = null; return }
  if (step !== 'execute') return
  pendingDelete.value = ''
  removeArtifact(item)
}

function cancelDelete() {
  pendingDelete.value = ''
}

onBeforeUnmount(() => {
  openToken += 1
  releasePreview()
})

defineExpose({ loadArtifacts, reload })
</script>

<template>
  <section class="artifact-section" data-testid="artifact-list">
    <div class="section-head">
      <h4>分析成果</h4>
      <div class="artifact-tools">
        <span v-if="total" class="chip">{{ total }} 项</span>
        <UiButton
          variant="ghost"
          size="sm"
          :label="loading ? '正在读取…' : '刷新'"
          :loading="loading"
          data-testid="artifact-reload"
          @click="reload"
        />
        <ReportTemplates v-if="access.canAnalyze && router?.currentRoute?.value?.name === 'artifacts' && !targetedArtifactId"
          :initial-template="typeof router.currentRoute.value.query.template === 'string' ? router.currentRoute.value.query.template : ''"
          @generated="reload" />
      </div>
    </div>

    <RouterLink v-if="targetedArtifactId" class="artifact-graph-link" :to="{ name: 'artifacts' }">返回全部成果</RouterLink>
    <form v-else class="artifact-filters" @submit.prevent="applyFilters">
      <div class="artifact-search">成果名称
        <UiSearchSuggestions v-model="search" :maxlength="120" label="成果名称" placeholder="如销售周报"
          :items="items" :status="status" :more-available="more"
          @toggle="active = $event" @select="openArtifact($event.row)" @submit="applyFilters" />
      </div>
      <label>开始日期<input v-model="periodFrom" type="date" /></label>
      <label>结束日期<input v-model="periodTo" type="date" /></label>
      <div class="artifact-filter-actions">
        <UiButton variant="secondary" size="sm" type="submit" label="查找成果" :disabled="loading || loadingMore" />
        <UiButton v-if="search || periodFrom || periodTo || filtering" variant="ghost"
          size="sm" label="清除筛选" :disabled="loading || loadingMore" @click="clearFilters" />
      </div>
      <p v-if="filterError" role="alert" class="artifact-filter-error">{{ filterError }}</p>
    </form>

    <UiLoadingState v-if="face === 'loading'" label="正在读取分析成果..." dense />
    <UiErrorState
      v-else-if="face === 'error'"
      :title="listView.title"
      :description="listView.description"
      :raw-error="loadErrorSource"
      :retryable="listView.retryable"
      retry-text="重新加载"
      :busy="loading"
      data-testid="artifact-list-error"
      dense
      @retry="reload"
    />
    <UiEmptyState
      v-else-if="face === 'empty'"
      :title="targetedArtifactId ? '此成果不可用' : filtering ? '没有符合条件的成果' : '暂无分析成果'"
      :action-label="!targetedArtifactId && !filtering && access.canAnalyze && router?.currentRoute?.value?.name === 'artifacts' ? '选择数据生成报告' : ''"
      @action="router.push({ name: 'feed', query: { tab: 'data' } })"
      :description="targetedArtifactId ? '请返回成果列表。' : filtering ? '可调整名称或业务期间，也可清除筛选。' : '在智能助手中生成图表或报告。'"
      dense
    />

    <template v-else>
      <div class="artifact-list" data-testid="artifact-items">
        <div
          v-for="item in rows"
          :key="item.artifactId"
          :data-artifact-type="item.typeRaw"
          :class="['artifact-item', { 'artifact-item--pending': isPendingDelete(pendingDelete, item.artifactId), 'artifact-item--preview': previewId === item.artifactId }]"
          data-testid="artifact-item"
        >
          <span class="artifact-type">{{ item.typeLabel }}</span>
          <div class="artifact-main">
            <span class="artifact-name" :title="item.title">{{ item.title }}</span>
            <span v-if="item.sourceFile" class="artifact-meta">来源表　{{ item.sourceFile }}</span>
            <span v-if="item.observedPeriod && !item.businessPeriod" class="artifact-meta">记录日期　{{ item.observedPeriod }}</span>
            <span v-if="item.businessPeriod && !item.title.includes(item.businessPeriod)" class="artifact-business-period">
              业务期间 {{ item.businessPeriod }}
            </span>
            <span class="artifact-meta">
              <template v-if="item.createdAt">生成于 {{ item.createdAt }}</template>
              <template v-if="item.expiryText">· {{ item.expiryText }}</template>
            </span>
            <span v-if="item.version" class="artifact-meta">{{ item.version }}</span>
            <RouterLink v-if="access.canManageAlerts && item.sourceAlertId" :to="{ path: '/insights', query: { alert: item.sourceAlertId } }" class="artifact-source">返回异常提醒 #{{ item.sourceAlertId }}</RouterLink>
            <details class="artifact-mobile-provenance" data-testid="artifact-mobile-provenance">
              <summary>来源与版本</summary>
              <p v-if="item.sourceFile">{{ item.sourceFile }} · {{ item.version || '未登记版本' }}</p>
              <details><summary>技术详情</summary>
              <p v-if="item.title !== item.filename">文件名 {{ item.filename }}</p>
              <span class="artifact-source"
                :class="'artifact-source--' + item.lineage.face"
                :title="item.lineage.title" data-testid="artifact-lineage">{{ item.lineage.text }}</span>
              <p v-if="item.sourceVersionLabel">{{ item.sourceVersionLabel }}</p>
              <p v-if="item.sourceArtifactIds.length" data-testid="artifact-predecessors">关联 {{ item.sourceArtifactIds.length }} 份先前成果或图表 · 编号 {{ item.sourceArtifactIds.join('、') }}</p>
              </details>
            </details>
          </div>
          <span class="artifact-actions">
            <UiButton v-if="item.typeRaw === 'report' && item.artifactId" variant="secondary" size="sm"
              label="查看计算依据" @click="evidenceId = item.artifactId" />
            <RelatedEvidence v-if="evidenceId && item.artifactId === evidenceId" kind="report"
              :id="evidenceId" :title="item.title" @close="evidenceId = ''" />
            <UiButton v-if="item.sessionId" variant="secondary" size="sm" data-testid="artifact-return-analysis"
              @click="router?.push({ name: 'chat', query: { session: item.sessionId } })"
            >回到原对话</UiButton>
            <UiButton
              variant="secondary"
              size="sm"
              :label="openButtonLabel({ busy: openingId === item.artifactId, previewing: previewId === item.artifactId })"
              :loading="openingId === item.artifactId"
              data-testid="artifact-open"
              @click="openArtifact(item)"
            />
            <UiButton
              v-if="access.canDelete"
              variant="danger"
              size="sm"
              :label="deleteButtonLabel({ pending: isPendingDelete(pendingDelete, item.artifactId), busy: deletingId === item.artifactId, label: '删除' })"
              :loading="deletingId === item.artifactId"
              data-testid="artifact-delete"
              @click="requestDelete(item)"
            />
            <UiButton
              v-if="isPendingDelete(pendingDelete, item.artifactId)"
              variant="ghost"
              size="sm"
              label="取消"
              data-testid="artifact-delete-cancel"
              @click="cancelDelete"
            />
          </span>
        </div>
      </div>

      <div v-if="hasMore" class="artifact-more">
        <UiButton
          variant="ghost"
          size="sm"
          :label="loadingMore ? '正在读取…' : '读取更多'"
          :loading="loadingMore"
          data-testid="artifact-more"
          @click="loadArtifacts({ append: true })"
        />
      </div>
      <p v-if="moreError" class="artifact-more-error" role="alert" data-testid="artifact-more-error">{{ moreError }}</p>
    </template>
      <Teleport to="body">
        <dialog v-if="previewId" ref="pdfDialog" class="artifact-pdf-overlay" :data-testid="previewPdf ? 'artifact-pdf-preview' : 'artifact-image-preview'"
          :aria-label="findRow(previewId)?.title || '成果预览'" @cancel.prevent="releasePreview" @click.self="releasePreview">
          <section class="artifact-pdf-dialog">
            <header>
              <strong>{{ findRow(previewId)?.title }}</strong>
              <UiButton variant="secondary" size="sm" :loading="downloadingId === previewId" @click="downloadArtifact(findRow(previewId))">下载</UiButton>
              <UiButton variant="ghost" size="sm" @click="releasePreview">关闭</UiButton>
            </header>
            <p v-if="downloadError" class="artifact-download-error" role="alert">{{ downloadError }}</p>
            <PdfPages v-if="previewPdf" :src="previewUrl" :artifact-id="previewId" />
            <figure v-else class="artifact-preview" data-testid="artifact-preview">
              <SourceChart large :src="previewUrl" :artifact-id="previewId" :caption="findRow(previewId)?.title || '成果内容'" />
              <figcaption>{{ findRow(previewId)?.title }}</figcaption>
            </figure>
          </section>
        </dialog>
      </Teleport>

      <UiErrorState
        v-if="actionError"
        :title="actionView.title"
        :description="actionView.description"
        :raw-error="actionErrorSource"
        :retryable="actionView.retryable"
        retry-text="再试一次"
        :busy="Boolean(openingId)"
        data-testid="artifact-action-error"
        dense
        @retry="retryAction"
      />

  </section>
</template>

<style scoped>
.artifact-section {
  min-width: 0;
  padding: var(--s-4) 0 var(--s-1);
  border-bottom: 1px solid var(--border-1);
}

.artifact-filters {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  gap: 8px;
  padding-bottom: 12px;
}
.artifact-search { flex: 1 1 260px; min-width: 0; display: grid; gap: 4px; font-size: 13px; }
.artifact-filters label {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 13px;
  min-width: 0;
}
.artifact-filters input {
  min-width: 0;
  max-width: 100%;
  border: 1px solid var(--border-1);
  border-radius: var(--r-sm);
  background: var(--surface-1);
  color: inherit;
  font: inherit;
  padding: 6px 8px;
}
.artifact-filters input { min-height: 44px; box-sizing: border-box; }
.artifact-filter-actions { display: flex; gap: 4px; align-self: flex-start; margin-top: 20px; }
.artifact-filter-actions .ui-button { min-height: 44px; }
.artifact-filter-error { flex-basis: 100%; margin: 0; }
.artifact-business-period { font-size: 13px; overflow-wrap: anywhere; }
.artifact-tools {
  display: flex;
  align-items: center;
  gap: var(--s-2);
}

.artifact-list {
  display: flex;
  flex-direction: column;
  gap: var(--s-2);
}

.artifact-item {
  display: flex;
  align-items: center;
  gap: var(--s-3);
  padding: var(--s-2) var(--s-3);
  border: 1px solid var(--border-1);
  border-radius: var(--r-sm);
  background: var(--surface-2);
  transition: border-color var(--motion-fast);
}

.artifact-item--pending {
  border-color: var(--danger);
}

.artifact-item--preview {
  border-color: var(--accent);
}

.artifact-type {
  flex: 0 0 auto;
  min-width: var(--s-7);
  padding: var(--s-1);
  border-radius: var(--r-sm);
  background: var(--surface-3);
  color: var(--text-2);
  font-size: var(--t-xs);
  text-align: center;
}

.artifact-main {
  display: flex;
  flex: 1;
  min-width: 0;
  flex-direction: column;
  gap: var(--s-1);
}

.artifact-name {
  color: var(--text-1);
  font-size: var(--t-sm);
  font-weight: 600;
  overflow-wrap: anywhere;
}

.artifact-meta {
  color: var(--text-3);
  font-size: var(--t-xs);
}

/* 来源那一格：两张脸共用一个尺寸，只靠字重与层次区分，不新增任何色值。 */
.artifact-source {
  color: var(--text-3);
  font-size: var(--t-xs);
}

.artifact-source--lineage {
  color: var(--text-2);
  font-weight: 600;
}

.artifact-source--unrecorded {
  font-style: italic;
}

.artifact-mobile-provenance { color: var(--text-2); font-size: var(--t-xs); overflow-wrap: anywhere; }
.artifact-mobile-provenance summary { color: var(--accent); cursor: pointer; line-height: 2; }
.artifact-mobile-provenance p { margin: 0 0 var(--s-1); }

.artifact-graph-link { color: inherit; font-weight: 650; text-decoration: underline; align-self: center; }
.artifact-actions {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: var(--s-1);
}

/* 预览只绑 blob: 地址；限高是为了不让一张长图把整块面板顶走。 */
.artifact-preview {
  width: 100%;
  display: grid; gap: 8px; place-items: center; margin: auto; padding: 12px; overflow: auto; min-height: 0;
  max-width: 100%; box-sizing: border-box;
}

.artifact-preview img {
  display: block;
  max-width: 100%;
  max-height: 72dvh;
  border: 1px solid var(--border-1);
  border-radius: var(--r-sm);
}

.artifact-preview figcaption {
  overflow-wrap: anywhere;
  margin-top: var(--s-1);
  color: var(--text-3);
  font-size: var(--t-xs);
}

.artifact-more {
  margin-top: var(--s-2);
  text-align: center;
}

.artifact-more-error {
  margin: var(--s-2) 0 0;
  color: var(--danger);
  font-size: var(--t-xs);
}

.artifact-pdf-overlay[open] { position: fixed; margin: 0; width: 100%; height: 100dvh; max-width: none; max-height: none; border: 0; color: inherit; box-sizing: border-box; z-index: 110; inset: 0; display: grid; place-items: center; padding: 12px; background: var(--overlay-scrim); }
.artifact-pdf-dialog { display: flex; flex-direction: column; width: min(900px, 100%); height: calc(100vh - 24px); height: calc(100dvh - 24px); min-height: 0; overflow: hidden; border-radius: 10px; background: var(--surface-1); }
.artifact-pdf-dialog header { display: flex; align-items: center; gap: 8px; padding: 10px 12px; border-bottom: 1px solid var(--border-1); }
.artifact-pdf-dialog header strong { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.artifact-pdf-dialog header .ui-button { min-height: 44px; }
.artifact-download-error { margin: 0; padding: 8px 12px; color: var(--danger); }
.artifact-pdf-dialog .pdf-pages { flex: 1; min-height: 0; }

@media (max-width: 900px) {
  .artifact-filters { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .artifact-search, .artifact-filter-actions, .artifact-filter-error { grid-column: 1 / -1; }
  .artifact-filter-actions { margin-top: 0; flex-wrap: wrap; }
  .artifact-filters input { width: 100%; }
  .artifact-item { flex-wrap: wrap; align-items: flex-start; }
  .artifact-main { flex-basis: calc(100% - 64px); overflow-wrap: anywhere; }
  .artifact-mobile-provenance { display: block; color: var(--text-2); font-size: var(--t-xs); }
  .artifact-mobile-provenance summary { display: flex; align-items: center; min-height: 44px; cursor: pointer; color: var(--accent); }
  .artifact-mobile-provenance p { margin: 0 0 var(--s-1); overflow-wrap: anywhere; }
  .artifact-actions { flex-basis: 100%; flex-wrap: wrap; }
  .artifact-actions .ui-button { min-height: 44px; }
}
@media (max-width: 355px) {
  .artifact-filters { grid-template-columns: minmax(0, 1fr); }
}
</style>
