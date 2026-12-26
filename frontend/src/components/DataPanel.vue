<script setup>
import LedgerPanel from './integrations/LedgerPanel.vue'
import { CloudUpload, LoaderCircle } from 'lucide-vue-next'
import { metricWording } from '../lib/metricWording'
import { computed, onMounted, onUnmounted, ref, shallowRef, watch } from 'vue'
import { projectGraphLocation } from '../lib/project-graph'
import { useRoute } from 'vue-router'
import { ANALYSIS_TEMPLATES } from '../lib/analysis-templates'
import { FILE_CLASSIFICATION_LEVELS, fileAccessLabel, fileClassificationLevel, filterFileClassification } from '../lib/file-access'
import FileDirectoryControls from './ui/FileDirectoryControls.vue'
import { useFileDirectory } from '../composables/useFileDirectory'
import UiSearchSuggestions from './ui/UiSearchSuggestions.vue'
import { sortSuggestions } from '../composables/useSearchSuggestions'
import { errorDetail, http, isPermissionDenied } from '../lib/http'
import { errorCodeOf } from '../lib/errcodes'
import { UiButton, UiEmptyState, UiErrorState, UiLoadingState, UiSelect } from './ui'
import DocumentPreviewModal from './DocumentPreviewModal.vue'
// R191：「全表 N 行中，当前账号可见的 M 行」这句话与它自己的判据只有一枚出处（同文件导出），
// 面板这一格与弹窗那一格逐字同源 —— 两处各写一套，迟早漂成两句互相打架的真话。
import { rowScopeVisibleNote } from './DocumentPreviewModal.vue'
import { projectGraphVersionLabel } from '../lib/project-graph'
import { usePageReturn } from '../composables/usePageReturn'
// 产物列表（W2-2 挂载）与两步删除状态机共用一份实现：两处删除入口的确认行为不许各写一遍
import ArtifactList, { advanceDelete, deleteButtonLabel, deleteErrorView, isPendingDelete } from './ArtifactList.vue'
import DatasetDepartmentMapping from './DatasetDepartmentMapping.vue'
import DatasetEvidencePreview from './DatasetEvidencePreview.vue'
import DatasetVersionPanel from './DatasetVersionPanel.vue'
import GrossMarginPanel from './GrossMarginPanel.vue'
import OrderReconciliation from './OrderReconciliation.vue'

/**
 * R186 · 行级判定的三张脸。后端（R180）已经把结论写进两枚成功体字段 ——
 * preview.row_scope（app/api/v1/data.py:132 起那一段构形、app/api/v1/data.py:319 挂上）与 GET /data-files 的
 * restricted（app/api/v1/data.py:240-249）。这一枚面板只做一件事：把后端已经做出的判定
 * 说出去，一个字都不替它猜。
 *
 * 三张脸必须互不相同，且都不是「不存在」（R163 归的 B 类病就死在最后半句上）：
 *   ① 真没有      code === '' 且 rows_in === 0 —— 归 R170 那套 empty 画像口径，这里一个字
 *                 都不插，插了就是把一张真空表说成权限问题；
 *   ② 有但看不见   code === 'row_scope_denied' —— 用后端 message 原句，键缺席时才用兜底句，
 *                 两句都说得出「行存在」这件事；
 *   ②b 一行未剩   code === 'no_visible_rows' —— 后端故意不给 message（部门维度一行没藏过时，
 *                 猜因由就是把没裁过的维度说成权限，R64/R62 裁过）。这一支不许出现「权限 /
 *                 可见范围 / 部门」任何一枚词，也不许复用 ② 的那句话；
 *   ③ 只裁一部分   rows_in > rows_visible > 0 —— 正常答案加一行交代：明说全表 N 行、可见 M 行，
 *                 不许让 M 冒充这张表的总行数。
 *
 * R191 补的那一格：③ 的那句话本文件不再自己拼，读 rowScopeVisibleNote()；同一份后端计数
 * 从这里喂给弹窗的预览行（:row-scope），两张脸从此逐字同源。
 */
const ROW_SCOPE_DENIED = 'row_scope_denied'
const NO_VISIBLE_ROWS = 'no_visible_rows'
/**
 * 兜底句只在后端没挂 message 键时开口（契约允许缺席：data.py:166-167 是 if message 才写）。
 * 它必须与后端原句同义：说得出「行存在」，并把下一步指回部门归属核对 —— 因为 code 本身就
 * 是后端对「部门维度真的藏了行」的认定（app/agents/tools.py:955-970 那一份唯一判据源）。
 */
const ROW_SCOPE_DENIED_FALLBACK =
  '这些记录不在你的可见范围内。请联系管理员核对你和这些记录分别属于哪个部门。'
/** 同上：restricted.message 按契约恒在（data.py:244-247），这一句只在缺席时兜底，且不点名文件。 */
const RESTRICTED_FILES_FALLBACK =
  '有数据文件存在，但不在当前账号的可见范围内，所以没有出现在上面的列表里；如需访问，请联系管理员核对你的部门归属与文件的部门标注。'

/** 计数只认非负整数：后端给 int，界面上不许出现 NaN、负数或小数冒充行数。 */
function rowCount(value) {
  const count = Number(value)
  return Number.isFinite(count) && count > 0 ? Math.trunc(count) : 0
}

const profile = ref(null)
const route = useRoute()
const requestedFilename = computed(() => typeof route?.query?.filename === 'string' ? route.query.filename : '')
const requestedVersion = computed(() => typeof route?.query?.version === 'string' ? route.query.version : '')
const versionLinked = computed(() => Object.hasOwn(route?.query || {}, 'version'))
const requestedFileMissing = ref(false)
const dataFile = ref('')
const previewVersionId = shallowRef('')
const previewVersionLabel = computed(() => projectGraphVersionLabel({kind: 'dataset', version: previewVersionId.value}))
const downloadNotice = ref('')
const checkingAccess = ref(false)
let filesRequestId = 0
const previewDatasetId = shallowRef('')
const metricDefinitions = ref([])
const metricDefinitionsLoading = shallowRef(false)
const metricDefinitionsError = shallowRef('')
const selectedMetricDefinitionId = shallowRef('')
let previewRequestId = 0
let metricRequestId = 0
let previewRequestController = null
let metricRequestController = null
const tableColumns = ref([])
const tableRows = ref([])
const tableTruncated = ref(false)
const tableMergeNotice = shallowRef('')
const previewOpen = ref(false)
const previewLoading = ref(false)
const previewError = ref('')
const previewDenied = ref(false)
const uploading = ref(false)
const uploadError = ref('')
const uncertainFile = ref('')
async function verifyUpload() {
  listClassification.value = ''
  await loadDataFiles()
  if (!filesError.value) {
    uploadError.value = dataFiles.value.some(item => item.filename === uncertainFile.value)
      ? '列表中有同名文件，请打开并核对最新版本和数据内容。'
      : '列表中暂时没有这份文件。如果仍在处理，请稍后再次刷新。'
  }
}
const dataFiles = ref([])
const props = defineProps({ userRole: { type: String, default: 'staff' } })
const uploadLevelsByRole = { staff: [1], manager: [1, 2], admin: [1, 2, 3], auditor: [] }
const allowedUploadLevels = computed(() => uploadLevelsByRole[props.userRole] || [])
const canUpload = computed(() => allowedUploadLevels.value.length > 0)
const uploadClassification = ref('1')
watch(allowedUploadLevels, levels => {
  if (!levels.includes(Number(uploadClassification.value))) uploadClassification.value = String(levels[0] || 1)
})
const listClassification = ref('')
const filteredDataFiles = computed(() => filterFileClassification(dataFiles.value, listClassification.value))
const fileQuery = ref('')
const { results: fileResults, rows: pageFiles, page: filePage, pages: filePages, order: fileOrder, reset: resetFiles, reveal: revealFile } =
  useFileDirectory(filteredDataFiles, fileQuery, listClassification)
const selectionInResults = computed(() => pageFiles.value.some(row => row.filename === dataFile.value))
const directory = ref(null)
watch([filePage, fileOrder, fileQuery, listClassification], () => {
  if (directory.value) directory.value.scrollTop = 0
})
const tableChoices = computed(() => fileQuery.value.trim() && !filesError.value && !filesLoading.value
  ? sortSuggestions(fileResults.value.map(file => ({
    label: file.filename, category: file.extension === '.csv' ? 'CSV' : '表格',
    detail: [file.size_label, formatModifiedAt(file.modified_at), fileAccessLabel(file)].filter(Boolean).join(' · '),
  })), fileQuery.value) : [])

function previewChoice({ label }) {
  if (!revealFile(label)) return
  dataFile.value = label
  openDataFile()
}
const selectedDataFile = computed(() => dataFiles.value.find(file => file.filename === dataFile.value) || null)
const mappingFilename = shallowRef('')
const canMapSelectedFile = computed(() => props.userRole === 'admin'
  && /\.(csv|xlsx)$/i.test(selectedDataFile.value?.filename || ''))

const filesLoading = ref(false)
const filesError = ref('')
// 行级判定的两份原始载荷：预览那一屏的 row_scope 与列表那一屏的 restricted，各自随请求重置。
const rowScope = ref(null)
const restrictedFiles = ref(null)
// 无权限 / 坏了 / 空列表是三张脸（R1c），文件列表与预览各自判一次。
const filesDenied = ref(false)
const selectingFile = ref(false)
// 删除所选数据文件（W2-3）：只对当前选中的那一个发 DELETE，两步内联确认，不用 window.confirm
const pendingFileDelete = ref('')
watch([fileQuery, dataFile, listClassification, filePage, fileOrder], () => { pendingFileDelete.value = '' })
const deletingFile = ref(false)
const fileDeleteError = ref('')
const fileDeleteDenied = ref(false)

const hasDateColumn = computed(() => (profile.value?.columns || []).some(column =>
  /datetime|date/i.test(column.dtype || '')
  || /日期|时间|月份|年月|期间|季度|年度|^(?:年|月)$|(?:^|_)(?:date|time|period|month|year)(?:$|_)/i.test(column.name || '')))
const quickActions = computed(() => !profile.value || selectingFile.value ? []
  : ANALYSIS_TEMPLATES.filter(action => action.id !== 'trend' || hasDateColumn.value))
const applicableMetrics = computed(() => metricDefinitions.value.filter(metric => {
  if (metric?.execution?.supported !== true) return false
  const scopes = Array.isArray(metric.source_scope) ? metric.source_scope : []
  return scopes.includes(dataFile.value) || (previewDatasetId.value && scopes.includes(previewDatasetId.value))
}))
const ORDINARY_ANALYSIS = 'ordinary-analysis'
const selectedMetric = computed(() => applicableMetrics.value.find(metric =>
  metric?.provenance?.definition_id === selectedMetricDefinitionId.value
) || null)

const emit = defineEmits(['ask'])

async function uploadExcel(e) {
  const file = e.target.files?.[0]
  if (!file) return

  const form = new FormData()
  form.append('file', file)
  form.append('classification', uploadClassification.value)

  uploading.value = true
  uploadError.value = ''
  uncertainFile.value = ''
  try {
    const res = await http.post('/upload-excel', form)
    listClassification.value = ''
    clearMetricSelection()
    applyDataPreview(res.data)
    void loadMetricDefinitions()
    await loadDataFiles(file.name)
  } catch (err) {
    if (!err?.response || err.response.status >= 500) {
      uncertainFile.value = file.name
      uploadError.value = '未收到上传结果，请先核对文件列表和版本，避免重复上传。'
    } else uploadError.value = errorDetail(err, '数据上传失败')
  } finally {
    uploading.value = false
    e.target.value = ''
  }
}

function applyDataPreview(data) {
  dataFile.value = data.filename || ''
  previewVersionId.value = typeof data.version_id === 'string' ? data.version_id : ''
  previewDatasetId.value = typeof data.dataset_id === 'string' ? data.dataset_id : ''
  profile.value = data.profile || null
  tableColumns.value = data.columns || []
  tableRows.value = data.rows || []
  tableTruncated.value = Boolean(data.truncated)
  tableMergeNotice.value = typeof data.merge_notice === 'string' ? data.merge_notice : ''
  rowScope.value = data.row_scope || null
}

function clearMetricSelection() {
  metricRequestId += 1
  metricRequestController?.abort()
  metricRequestController = null
  metricDefinitions.value = []
  metricDefinitionsLoading.value = false
  metricDefinitionsError.value = ''
  selectedMetricDefinitionId.value = ''
}

async function loadMetricDefinitions() {
  if (!previewVersionId.value) return
  metricRequestController?.abort()
  const controller = new AbortController()
  metricRequestController = controller
  const requestId = ++metricRequestId
  metricDefinitionsLoading.value = true
  metricDefinitionsError.value = ''
  try {
    const response = await http.get('/semantics/metrics', { signal: controller.signal })
    if (controller.signal.aborted || requestId !== metricRequestId) return
    metricDefinitions.value = Array.isArray(response.data?.metrics) ? response.data.metrics : []
    const requested = route?.query?.metric
    if (route?.query?.filename === dataFile.value && applicableMetrics.value.some(metric => metric.provenance?.definition_id === requested)) {
      selectedMetricDefinitionId.value = requested
    }
  } catch (error) {
    if (!controller.signal.aborted && requestId === metricRequestId) {
      metricDefinitionsError.value = errorDetail(error, '计算规则读取失败')
    }
  } finally {
    if (requestId === metricRequestId) metricDefinitionsLoading.value = false
  }
}

async function loadDataFiles(preferredFilename = '') {
  const request = ++filesRequestId
  filesLoading.value = true
  filesError.value = ''
  // 上一轮那句「有 N 个看不见」不属于这一轮：重载先清，失败也清，不许留成陈话。
  restrictedFiles.value = null
  try {
    const res = await http.get('/data-files', { params: { _ts: Date.now() } })
    if (request !== filesRequestId) return
    dataFiles.value = res.data.files || []
    restrictedFiles.value = res.data.restricted || null
    const currentExists = filteredDataFiles.value.some(file => file.filename === dataFile.value)
    const preferredExists = dataFiles.value.some(file => file.filename === preferredFilename)
    requestedFileMissing.value = Boolean(preferredFilename) && !preferredExists
    if (requestedFileMissing.value || (dataFile.value && !dataFiles.value.some(file => file.filename === dataFile.value))) {
      closeDataPreview()
      clearTableState()
      if (!preferredExists) {
        requestedFileMissing.value = true
        return
      }
    }
    const nextFilename = preferredExists
      ? preferredFilename
      : currentExists
        ? dataFile.value
        : filteredDataFiles.value[0]?.filename
    if (preferredExists && !checkingAccess.value) revealFile(preferredFilename)
    if (nextFilename && (nextFilename !== dataFile.value || !profile.value || checkingAccess.value)) {
      // Once the directory is available it can be searched while the first preview loads.
      // A later selection cancels the original preview in selectDataFile.
      filesLoading.value = false
      await selectDataFile(nextFilename)
    }
  } catch (err) {
        if (request !== filesRequestId) return
        closeDataPreview()
        clearTableState()
        dataFiles.value = []
        restrictedFiles.value = null
        filesDenied.value = isPermissionDenied(err)
        filesError.value = filesDenied.value
          ? '当前账号没有查看数据文件列表的权限，请联系管理员开通。'
          : errorDetail(err, '数据文件列表加载失败')
  } finally {
    if (request === filesRequestId) {
      filesLoading.value = false
      checkingAccess.value = false
    }
  }
}

// Rebuilding the preview unmounts the version panel. Only restore its receipt
// for the exact version returned by this upload, never for another selection.
const versionReceipt = shallowRef(null)
watch(dataFile, () => { versionReceipt.value = null }, { flush: 'sync' })
async function reloadUpdatedDataFile(filename, receipt) {
  if (filename !== dataFile.value) return
  versionReceipt.value = receipt
  await loadDataFiles(filename)
  if (filename === dataFile.value && selectedDataFile.value) await selectDataFile(filename)
}

async function selectDataFile(filename) {
  downloadNotice.value = ''
  previewRequestController?.abort()
  const controller = new AbortController()
  previewRequestController = controller
  const requestId = ++previewRequestId
  requestedFileMissing.value = false
  dataFile.value = filename
  previewVersionId.value = ''
  previewDatasetId.value = ''
  clearMetricSelection()
  selectingFile.value = true
  previewError.value = ''
  previewDenied.value = false
  // 换文件或预览失败后，旧表格和分析入口都不能冒充当前文件的预览。
  profile.value = null
  tableColumns.value = []
  tableRows.value = []
  tableMergeNotice.value = ''
  tableTruncated.value = false
  rowScope.value = null
  try {
    const res = await http.get(
      `/data-files/${encodeURIComponent(filename)}/preview`,
      { params: { _ts: Date.now() }, signal: controller.signal }
    )
    if (requestId !== previewRequestId || dataFile.value !== filename) return
    applyDataPreview(res.data)
    void loadMetricDefinitions()
  } catch (err) {
    if (requestId !== previewRequestId) return
    previewDenied.value = isPermissionDenied(err)
    previewError.value = previewDenied.value
      ? '这份数据文件不属于你的可见范围，当前账号打不开它。'
      : errorCodeOf(err) === 'task_timeout'
        ? '读取这张表超时了。已保留你的选择，点「重试」重新打开预览。'
        : errorDetail(err, '数据文件预览失败')
  } finally {
    if (requestId === previewRequestId) selectingFile.value = false
  }
}

async function openDataFile() {
  if (!dataFile.value) return
  previewOpen.value = true
  previewLoading.value = true
  try {
    await selectDataFile(dataFile.value)
  } catch (err) {
        previewError.value = errorDetail(err, '数据预览失败')
  } finally {
    previewLoading.value = false
  }
}

async function downloadDataFile() {
  const filename = dataFile.value
  const version = previewVersionId.value
  if (!filename || !version || checkingAccess.value) return
  const current = () => filename === dataFile.value && version === previewVersionId.value
  downloadNotice.value = ''
  try {
    const res = await http.get(
      `/data-files/${encodeURIComponent(filename)}/file`,
      { responseType: 'blob', params: { inline: false, expected_version_id: version, _ts: Date.now() } }
    )
    if (!current()) return
    const url = URL.createObjectURL(res.data)
    const link = document.createElement('a')
    link.href = url
    link.download = filename
    link.click()
    setTimeout(() => URL.revokeObjectURL(url), 60000)
  } catch (err) {
    if (!current()) return
    const status = err?.response?.status
    downloadNotice.value = status === 409
      ? '文件版本已变化，请重新打开并核对后再下载。'
      : status === 403 && previewScope.value
        ? '你只能查看部分数据，不能下载包含其他部门数据的原表。'
        : [403, 404].includes(status)
          ? '文件已移除或当前账号不能下载，请刷新列表核对。'
          : errorDetail(err, '下载没有完成，请稍后重试。')
  }
}

/**
 * 删完不留残影（W2-3）：后端 R8 把数据文件与它自己的登记行一起 tombstone，
 * 界面这边要同步清掉画像、表头与行，否则「已删除的文件」还在屏幕上带着完整预览，
 * 下一次点开会让人以为它还在。dataFile 清空后 loadDataFiles 会自己挑剩下第一个补位。
 */
function clearTableState() {
  downloadNotice.value = ''
  previewRequestController?.abort()
  previewRequestId += 1
  selectingFile.value = false
  previewVersionId.value = ''
  previewDatasetId.value = ''
  clearMetricSelection()
  profile.value = null
  tableColumns.value = []
  tableRows.value = []
  tableMergeNotice.value = ''
  tableTruncated.value = false
  rowScope.value = null
  dataFile.value = ''
  pendingFileDelete.value = ''
}

watch(listClassification, () => {
  if (filteredDataFiles.value.some(file => file.filename === dataFile.value)) return
  clearTableState()
  if (filteredDataFiles.value.length) selectDataFile(filteredDataFiles.value[0].filename)
})

// R191：那句话（含它自己的判据）的唯一出处，输入就是后端那枚 row_scope 原样对象。
const rowScopeNote = computed(() => rowScopeVisibleNote(rowScope.value))

/**
 * 预览那一屏的行级状态。判定形状在这里定，句子一律读后端那一层给的 code / message / 计数，
 * 而 ③ 那一支连句子本身都读 rowScopeNote（R191：与弹窗共用同一枚出处）。
 */
const previewScope = computed(() => {
  const scope = rowScope.value
  if (!scope) return null
  const rowsIn = rowCount(scope.rows_in)
  const rowsVisible = rowCount(scope.rows_visible)
  const code = String(scope.code || '')
  if (code === ROW_SCOPE_DENIED) {
    return {
      face: 'denied',
      rowsIn,
      rowsVisible,
      message: scope.reason_code === 'authorization_unavailable'
        ? '当前账号没有部门归属，请联系管理员设置所属部门。'
        : ROW_SCOPE_DENIED_FALLBACK,
    }
  }
  if (code === NO_VISIBLE_ROWS) {
    return {
      face: 'no-visible',
      rowsIn,
      rowsVisible,
      message: '请核对所选文件，或联系文件负责人。',
    }
  }
  if (rowScopeNote.value) {
    // 判据也只有一枚出处：那句话开口了才算「只裁掉一部分」，本层不再自己比一次这两个数。
    return { face: 'partial', rowsIn, rowsVisible, message: '' }
  }
  // 判据 1①：真空表（code==='' 且 rows_in===0）与全部可见都落在这里 —— 这一格不归本层说。
  return null
})

/**
 * 「一行都没显示出来」的两张脸（② / ②b）。retryable 一律不给：行级可见范围是账号的确定
 * 属性，同一个请求重发筛出来的还是那批行 —— 与 lib/errcodes.js 给这两枚码判 retryable:false
 * 的三条依据同源，这里不另立口径。两句标题也各自分开，且都不说「不存在」。
 */
const previewScopeNotice = computed(() => {
  const scope = previewScope.value
  if (!scope) return null
  if (scope.face === 'denied') {
    return { title: '这张表有数据，但你暂时无法查看', description: scope.message }
  }
  if (scope.face === 'no-visible') {
    return { title: '暂时没有可显示的记录', description: scope.message }
  }
  return null
})

/**
 * 画像卡统计行后面那半句：把「这张表多大」和「你看到多少」分成两个数说（判据 1③）。
 * 没有 row_scope 的载荷（上传回包、旧响应）逐字回到 R170 的口径，一个字节都不改。
 */
const profileStatsSuffix = computed(() => {
  const scope = previewScope.value
  if (!scope) return profile.value?.empty ? ' · 空表，尚无数据行' : ''
  if (scope.face === 'partial') {
    return rowScopeNote.value ? ` · ${rowScopeNote.value}` : ''
  }
  return ' · 当前显示 0 行'
})

/**
 * 列表那一屏的 restricted：说「有 N 个存在但你看不见」，不点名文件 —— 点名一件无权访问的
 * 资源本身就是泄露，后端那份 message 里也没有名字，界面这边一枚都不补。
 */
const restrictedNotice = computed(() => {
  const restricted = restrictedFiles.value
  const count = rowCount(restricted?.count)
  if (!count) return null
  return {
    count,
    title: `还有 ${count} 个数据文件没有列在这里`,
    description: String(restricted?.message || '') || RESTRICTED_FILES_FALLBACK,
  }
})

/**
 * 预览弹窗的 error 通道：那枚组件不在本单写域里，改不了它自己的形状，但它空着那一支内置
 * 的话是「暂无数据」—— 正是要消灭的那句假话。所以「一行都没显示」的两张脸借这枚已有的
 * 字符串 prop 说真句子；真失败（previewError）优先，弹窗不许把「坏了」说成「被拒绝」。
 */
const previewModalError = computed(() => previewError.value || previewScopeNotice.value?.description || '')

const fileDeleteView = computed(() => deleteErrorView({
  denied: fileDeleteDenied.value,
  detail: fileDeleteError.value,
  subject: '这个数据文件',
}))

async function removeDataFile(filename) {
  if (!filename || deletingFile.value) return
  deletingFile.value = true
  fileDeleteError.value = ''
  fileDeleteDenied.value = false
  try {
    await http.delete('/data-files/' + encodeURIComponent(filename))
    clearTableState()
    await loadDataFiles()
  } catch (err) {
    // 别人的数据集删不掉是「没权限」，不是「删完了」：两张脸分开，且不给重试按钮（两步确认不许被压缩）。
    fileDeleteDenied.value = isPermissionDenied(err)
    fileDeleteError.value = errorDetail(err, '数据文件没能删除')
  } finally {
    deletingFile.value = false
  }
}

function requestFileDelete() {
  if (!dataFile.value || deletingFile.value) return
  const step = advanceDelete(pendingFileDelete.value, dataFile.value)
  if (step === 'arm') {
    pendingFileDelete.value = dataFile.value
    fileDeleteError.value = ''
    fileDeleteDenied.value = false
    return
  }
  if (step !== 'execute') return
  pendingFileDelete.value = ''
  removeDataFile(dataFile.value)
}

function cancelFileDelete() {
  pendingFileDelete.value = ''
}

function closeDataPreview() {
  previewOpen.value = false
  previewError.value = ''
}

function askQuestion(q) {
  if (!dataFile.value) return
  emit('ask', {
    query: q,
    filename: dataFile.value,
    expectedDataVersionId: previewVersionId.value,
    ...(selectedMetric.value ? {
      metricDefinitionId: selectedMetric.value.provenance.definition_id,
      metricBindingSha256: selectedMetric.value.binding_sha256 || '',
      metricLabel: `${selectedMetric.value.metric_name} · ${selectedMetric.value.formula || ''} · 版本 ${selectedMetric.value.definition_version || '未标版本'}`,
    } : selectedMetricDefinitionId.value === ORDINARY_ANALYSIS ? { metricDefinitionId: '' } : {}),
    prepare: true,
  })
}

function typeIcon(dtype) {
  if (!dtype) return '❓'
  if (dtype.includes('int') || dtype.includes('float')) return '🔢'
  // R182：pandas 3 起字符串列的 dtype 是 str / string，只认 object 会让真机数据的文本列挑中 📦。
  if (dtype === 'str' || dtype === 'string' || dtype.includes('object')) return '📝'
  if (dtype.includes('datetime')) return '📅'
  return '📦'
}

function columnType(dtype) {
  if (/datetime|date/i.test(dtype)) return '日期'
  if (/int|float|double|decimal/i.test(dtype)) return '数字'
  if (/str|object/i.test(dtype)) return '文本'
  if (/bool/i.test(dtype)) return '是或否'
  if (/category/i.test(dtype)) return '类别'
  return '其他'
}

function missingClass(pct) {
  if (pct === 0) return 'ok'
  if (pct < 10) return 'warn'
  return 'bad'
}

function formatModifiedAt(value) {
  return value ? value.replace('T', ' ').replace(/([+-]\d{2}:\d{2})$/, '') : ''
}

function loadRequestedFiles(filename, pinned) {
  if (!pinned) loadDataFiles(filename)
}

function recheckDataAccess() {
  if (versionLinked.value || document.hidden || checkingAccess.value || props.userRole === 'admin') return
  checkingAccess.value = true
  void loadDataFiles(dataFile.value || requestedFilename.value)
}

onMounted(() => loadRequestedFiles(requestedFilename.value, versionLinked.value))
usePageReturn(recheckDataAccess)
watch([requestedFilename, versionLinked], ([filename, pinned]) => loadRequestedFiles(filename, pinned))
onUnmounted(() => {
  filesRequestId++
  previewRequestController?.abort()
  metricRequestController?.abort()
})
</script>

<template>
  <div class="data-panel" data-testid="data-panel">
    <DatasetEvidencePreview
      v-if="versionLinked"
      :filename="requestedFilename"
      :version="requestedVersion"
    />
    <template v-else>
    <LedgerPanel/>
    <p v-if="requestedFileMissing" class="data-next-step" role="status">原文件已不存在或当前账号无法查看。请从列表选择文件。</p>
    <!-- 上传区 -->
    <div v-if="canUpload" class="upload-section">
      <label class="upload-btn" :class="{ loading: uploading }">
        <LoaderCircle v-if="uploading" :size="18" aria-hidden="true" />
        <CloudUpload v-else :size="18" aria-hidden="true" />
        {{ uploading ? '正在处理表格…' : '上传数据' }}
        <input data-testid="data-upload-input" type="file" class="upload-file" accept=".xlsx,.csv"
               @change="uploadExcel" :disabled="uploading" />
      </label>
      <p class="upload-hint">支持 .xlsx 和 .csv。旧版 .xls 请先另存为 .xlsx。</p>
      <label for="data-upload-classification">上传数据密级</label>
      <select id="data-upload-classification" v-model="uploadClassification" data-testid="data-upload-classification" :disabled="uploading">
        <option v-for="level in allowedUploadLevels" :key="level" :value="String(level)">密级 {{ level }} 级{{ level === 1 ? '（默认）' : '' }}</option>
      </select>
      <p class="upload-hint">所选密级只对本次上传有效，默认是 1 级。</p>
      <UiErrorState
        v-if="uploadError"
        :title="uncertainFile ? '上传结果待核对 · ' + uncertainFile : '数据上传失败'"
        :description="uploadError"
        :busy="filesLoading"
        :retryable="Boolean(uncertainFile)"
        retry-text="刷新文件列表"
        @retry="verifyUpload"
        dense
      />
    </div>
    <p v-else class="upload-hint">当前角色不能上传数据文件。</p>

    <section class="data-files-section">
      <div class="section-heading">
        <span>数据文件</span>
        <span class="file-count" data-testid="data-file-count">{{ filesLoading || filesError ? '—' : `${fileResults.length} / ${dataFiles.length}` }}</span>
        <OrderReconciliation v-if="canUpload && dataFiles.length && !filesError" :files="dataFiles" @refresh="loadDataFiles(dataFile)" />
      </div>
      <label for="data-list-classification">按密级筛选</label>
      <select id="data-list-classification" v-model="listClassification" data-testid="data-list-classification">
        <option value="">全部密级</option>
        <option v-for="level in FILE_CLASSIFICATION_LEVELS" :key="level" :value="String(level)">密级 {{ level }} 级</option>
        <option v-if="dataFiles.some(row => fileClassificationLevel(row) === 4)" value="4">历史资料 · 4 级</option>
        <option value="unknown">未登记密级</option>
      </select>
      <UiSearchSuggestions v-model="fileQuery" label="搜索数据文件" placeholder="搜索数据文件、部门或日期"
        :items="tableChoices" :status="filesLoading ? '正在读取文件…' : filesError ? '暂时无法读取文件，请重试。' : ''"
        @select="previewChoice" @submit="tableChoices.length === 1 && previewChoice(tableChoices[0])" />
      <FileDirectoryControls v-if="!filesError && dataFiles.length" v-model:page="filePage" v-model:order="fileOrder"
        :pages="filePages" label="数据文件" :active="!!(fileQuery || listClassification)" @reset="resetFiles" />

      <UiLoadingState v-if="filesLoading" label="正在读取数据文件..." dense />
      <UiErrorState
        v-else-if="filesError"
        title="暂时无法显示文件列表"
        :description="filesError"
        :retryable="!filesDenied"
        retry-text="重新加载"
        :busy="filesLoading"
        dense
        @retry="loadDataFiles"
      />
      <template v-else-if="!dataFiles.length">
        <!-- 「一枚都没有」与「有 N 枚被权限藏起来」是两张脸（判据 1④）：同一屏既说「暂无数据
             文件」又说「还有 N 个看不见」是一句话自相矛盾。所以空态只在 restricted 缺席时才开口，
             被藏起来的那些由下面那一块单独说，两块不共用一句文案。 -->
        <UiEmptyState
          v-if="!restrictedNotice"
          title="暂无数据文件"
          description="上传 Excel 或 CSV 开始分析。"
          dense
        />
      </template>

      <UiEmptyState v-else-if="!filteredDataFiles.length" title="没有符合当前密级筛选的数据文件" dense />
      <UiEmptyState v-else-if="!fileResults.length" title="没有符合当前条件的数据文件" dense />
      <div v-else ref="directory" class="data-file-list">
        <UiButton
          v-for="file in pageFiles"
          :key="file.filename"
          type="button"
          variant="secondary"
          size="sm"
          :class="['data-file-item', { active: file.filename === dataFile, loading: selectingFile && file.filename === dataFile }]"
          data-testid="data-file-item"
          @click="selectDataFile(file.filename)"
        >
          <span class="data-file-icon">{{ file.extension === '.csv' ? 'CSV' : 'XLS' }}</span>
          <span class="data-file-main">
            <span class="data-file-name">{{ file.filename }}</span>
            <span class="data-file-meta">{{ file.size_label }} · {{ formatModifiedAt(file.modified_at) }}</span>
            <span class="data-file-meta" data-testid="data-file-access">{{ fileAccessLabel(file) }}</span>
          </span>
        </UiButton>
      </div>

      <div v-if="canMapSelectedFile && selectionInResults" class="data-file-actions department-settings">
        <span>已选 {{ dataFile }}</span>
        <UiButton label="设置数据所属部门" data-testid="open-department-mapping"
          @click="mappingFilename = dataFile" />
      </div>

      <p v-if="restrictedNotice" class="upload-hint" data-testid="data-files-restricted">
        这里仅列出你有权查看的数据文件。如需其他文件，请联系管理员核对部门和查看权限。
      </p>
    </section>

    <template v-if="selectionInResults && !checkingAccess">
    <p v-if="downloadNotice && !previewOpen" class="data-next-step" role="status" data-testid="table-download-notice">{{ downloadNotice }}</p>

    <UiErrorState
      v-if="previewError && !previewOpen"
      title="无法打开表格预览"
      :description="previewError"
      :retryable="!previewDenied"
      retry-text="重试"
      :busy="selectingFile"
      dense
      @retry="selectDataFile(dataFile)"
    />

    <!-- R186 判据 1②/1②b：文件打开了、行级却一行都没显示 —— 这既不是「空表」也不是「没这个
         文件」，是两张互不相同的脸，句子各归后端的那个 code，这里不合并、不串味。 -->
    <UiErrorState
      v-if="previewScopeNotice"
      :title="previewScopeNotice.title"
      :description="previewScopeNotice.description"
      :retryable="false"
      :data-testid="`row-scope-${previewScope.face}`"
      dense
    />

    <!-- 数据画像 -->
    <!-- R170：这张卡只认结构完整的画像。后端把「什么都没解析出来」装进信封回过来时 profile.error 在，
         卡就不许出现 —— 把一条错误渲染成一次统计，正是 R169 扫出来的崩溃现场。 -->
    <div v-if="profile && !profile.error" class="profile-card">
      <div class="profile-header">
        <div class="profile-heading">
          <span class="profile-title">已选表格 · {{ dataFile }} <span v-if="previewVersionLabel">· {{ previewVersionLabel }}</span></span>
          <span class="profile-stats">
            {{ profile.rows }} 行 × {{ profile.column_count || profile.columns?.length || 0 }} 列{{ profileStatsSuffix }}
          </span>
        </div>
        <div class="data-file-actions">
          <UiButton type="button" class="data-action-btn" label="打开" data-testid="data-file-open" @click="openDataFile" />
          <p v-if="rowScope?.limited" class="data-next-step" data-testid="limited-download">你只能查看部分记录，不能下载完整原表。</p>
          <UiButton v-else type="button" class="data-action-btn" label="下载" data-testid="data-file-download" :disabled="!previewVersionId" @click="downloadDataFile" />
          <UiButton
            v-if="props.userRole === 'admin'"
            type="button"
            variant="danger"
            class="data-action-btn data-action-btn--danger"
            :disabled="deletingFile"
            :label="deleteButtonLabel({ pending: isPendingDelete(pendingFileDelete, dataFile), busy: deletingFile, label: '删除所选数据文件' })"
            data-testid="data-file-delete"
            @click="requestFileDelete"
          />
          <UiButton
            v-if="isPendingDelete(pendingFileDelete, dataFile)"
            variant="ghost"
            size="sm"
            label="取消"
            data-testid="data-file-delete-cancel"
            @click="cancelFileDelete"
          />
        </div>
      </div>

      <DatasetVersionPanel
        v-if="canUpload"
        :target="selectedDataFile"
        :receipt="versionReceipt?.version === previewVersionId ? versionReceipt : null"
        @clear-receipt="versionReceipt = null"
        :disabled="selectingFile || filesLoading || uploading || deletingFile"
        @completed="reloadUpdatedDataFile"
        @refresh="loadDataFiles"
      />
      <UiErrorState
        v-if="fileDeleteError"
        :title="fileDeleteView.title"
        :description="fileDeleteView.description"
        :retryable="false"
        data-testid="data-file-delete-error"
        dense
      />

      <!-- 列信息 -->
      <div class="col-list">
        <div v-for="col in profile.columns" :key="col.name" class="col-item">
          <div class="col-head">
            <span class="col-icon">{{ typeIcon(col.dtype) }}</span>
            <span class="col-name">{{ col.name }}</span>
            <span class="col-type">{{ columnType(col.dtype) }}</span>
            <span v-if="col.missing_pct > 0" :class="['col-missing', missingClass(col.missing_pct)]">
              {{ col.missing }} 处空白
            </span>
          </div>
          <div v-if="col.min !== undefined" class="col-stats">
            最小 {{ col.min }} · 最大 {{ col.max }} · 平均 {{ col.mean }}
          </div>
          <div v-else-if="col.unique_values !== undefined" class="col-stats">
            {{ col.unique_values }} 种不同的内容
          </div>
        </div>
      </div>
    </div>

    <!-- 快捷提问 -->
    <div v-if="canUpload && dataFile" class="data-next-step">
      <p>将 <strong>{{ dataFile }}</strong> 带入智能助手。</p>
      <p v-if="selectingFile || !previewVersionId" class="analysis-template-note" role="status">
        {{ selectingFile ? '正在加载资料预览，请稍候。' : '请先打开表格预览，再开始分析。' }}
      </p>
      <UiButton variant="primary" data-testid="data-prepare-analysis"
        :disabled="selectingFile || !previewVersionId"
        @click="askQuestion('请分析这份经营数据：')"
      >分析这份数据 <span aria-hidden="true">→</span></UiButton>
    </div>
    <div v-if="canUpload" class="quick-actions" data-testid="data-quick-actions">
      <h4>选择分析模板</h4>
      <p class="analysis-template-note">选择模板后，可编辑问题再发送。</p>
      <UiSelect searchable label="计算规则（可选）" v-model="selectedMetricDefinitionId" data-testid="data-metric-select"
        :disabled="!previewVersionId || selectingFile || metricDefinitionsLoading || !applicableMetrics.length"
        :options="[{ value: '', label: '自动选择计算规则' }, { value: ORDINARY_ANALYSIS, label: '按问题直接计算' },
          ...applicableMetrics.map(metric => ({ value: metric.provenance?.definition_id,
            label: metric.metric_name + ' · 版本 ' + (metric.definition_version || '未标版本') + (metric.sharing === 'authorized' ? ' · 共享' : '') }))]" />
      <p class="analysis-template-note">计算规则规定用哪些数据、按什么条件和公式计算。</p>
      <div v-if="selectedMetric" class="metric-definition" data-testid="selected-metric-definition">
        <strong>{{ selectedMetric.metric_name }}</strong>
        <span>{{ selectedMetric.definition }}</span>
        <span>公式：{{ metricWording(selectedMetric.formula) || '未登记' }} · 版本：{{ selectedMetric.definition_version || '未标版本' }} · 单位：{{ selectedMetric.unit || '未登记' }}</span>
        <span>核对依据：{{ selectedMetric.provenance?.verified_document || '未登记文档' }} / {{ selectedMetric.provenance?.verified_section || '未登记章节' }}</span>
        <RouterLink v-if="selectedMetric.provenance?.definition_id"
          :to="projectGraphLocation('metric', selectedMetric.provenance.definition_id, selectedMetric.definition_version, 'downstream', 'list')"
          class="metric-impact-link">看哪些报告和提醒在用</RouterLink>
      </div>
      <p v-else-if="metricDefinitionsLoading" class="analysis-template-note" role="status">正在读取计算规则…</p>
      <div v-else-if="metricDefinitionsError" class="metric-error" role="status">
        <span>{{ metricDefinitionsError }}；仍可直接提问。</span>
        <UiButton variant="ghost" size="sm" label="重新加载计算规则" data-testid="metric-retry" @click="loadMetricDefinitions" />
      </div>
      <p v-else-if="previewVersionId && !applicableMetrics.length" class="analysis-template-note" data-testid="no-applicable-metrics">暂无适用的计算规则，可以按问题直接计算。</p>
      <p v-else-if="!previewVersionId" class="analysis-template-note">预览文件后可查看适用的计算规则。</p>
      <p v-if="profile && !selectingFile && !hasDateColumn" class="analysis-template-note">未识别到日期或月份，无法分析趋势。</p>
      <UiButton
        v-for="act in quickActions"
        :key="act.label"
        class="quick-chip"
        :label="act.label"
        :title="act.description"
        :data-testid="`analysis-template-${act.id}`"
        :disabled="!dataFile || selectingFile || !previewVersionId"
        @click="askQuestion(act.query)"
      />
    </div>

    </template>
    <p v-else-if="fileResults.length" class="upload-hint">请选择上面的数据文件查看内容。</p>

    <GrossMarginPanel v-if="canUpload && dataFiles.length && !filesError" :files="dataFiles"
      :check-on-return="props.userRole === 'admin'" @refresh="!filesLoading && !selectingFile && loadDataFiles()" />

    <ArtifactList />

    <DatasetDepartmentMapping v-if="props.userRole === 'admin'" :filename="mappingFilename"
      @close="mappingFilename = ''" @saved="reloadUpdatedDataFile" />

    <DocumentPreviewModal
      :open="previewOpen"
      :filename="dataFile"
      kind="table"
      :table-version-label="previewVersionLabel"
      :columns="tableColumns"
      :rows="tableRows"
      :loading="previewLoading || checkingAccess"
      :truncated="tableTruncated"
      :table-notice="[downloadNotice, tableMergeNotice].filter(Boolean).join(' ')"
      :error="previewModalError"
      :row-scope="rowScope"
      @close="closeDataPreview"
      @download="downloadDataFile"
    />
    </template>
  </div>
</template>

<style scoped>
.data-panel {
  padding: 0 18px 18px;
  overflow-y: auto;
}
.data-files-section > .search-suggestions { margin-top: 10px; }
@media (max-width: 760px) {
  .data-panel .profile-header { display: grid; gap: 10px; }
  .data-panel .profile-heading { display: grid; gap: 4px; }
  .data-panel .profile-title { overflow-wrap: anywhere; }
  .data-panel .data-file-actions .ui-button { min-height: 44px; }
}

.data-panel::-webkit-scrollbar {
  width: 4px;
}
.data-panel::-webkit-scrollbar-thumb {
  border-radius: 4px;
}

.metric-label { display: block; margin-top: 10px; font-size: 12px; font-weight: 600; color: var(--legacy-ink-strong); }
.metric-select { display: block; width: 100%; min-width: 0; margin-top: 5px; padding: 8px; border: 1px solid var(--legacy-fill-cool); border-radius: 7px; background: var(--legacy-paper); color: var(--legacy-ink-strong); }
.metric-definition { display: grid; gap: 4px; min-width: 0; margin-top: 8px; padding: 9px; border-radius: 7px; background: var(--legacy-emerald-pale); overflow-wrap: anywhere; font-size: 12px; }
.metric-impact-link { width: fit-content; color: inherit; font-weight: 650; text-decoration: underline; }
.metric-error { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 6px; margin-top: 6px; color: var(--legacy-ink-soft); font-size: 12px; }

/* 上传 */
.upload-section {
  text-align: center;
  padding: 18px 0 14px;
  border-bottom: 1px solid color-mix(in srgb, var(--legacy-void) 5%, transparent);
}

.upload-file { position: absolute; width: 1px; height: 1px; clip-path: inset(50%); }
.upload-btn:focus-within { outline: 2px solid var(--accent); outline-offset: 3px; }
.upload-btn {
  position: relative;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  min-height: 44px;
  padding: 10px 22px;
  border-radius: 8px;
  cursor: pointer;
  font-size: 14px;
  font-weight: 500;
  transition: all 0.2s;
}

.upload-btn:hover {
  transform: translateY(-1px);
  box-shadow: 0 4px 12px color-mix(in srgb, var(--legacy-emerald) 30%, transparent);
}

.upload-btn.loading {
  cursor: not-allowed;
  transform: none;
  box-shadow: none;
}

.upload-hint {
  margin-top: 8px;
  font-size: 12px;
  color: var(--legacy-ink-soft);
}

.data-files-section {
  padding: 16px 0 2px;
  border-bottom: 1px solid color-mix(in srgb, var(--legacy-void) 5%, transparent);
}

.section-heading {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 7px;
  margin-bottom: 9px;
  color: var(--legacy-ink-strong);
  font-size: 13px;
  font-weight: 600;
}

.file-count {
  min-width: 18px;
  padding: 1px 6px;
  border-radius: 99px;
  background: color-mix(in srgb, var(--legacy-emerald) 12%, transparent);
  color: var(--legacy-emerald-deeper);
  font-size: 11px;
  text-align: center;
}

.data-file-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
  max-height: clamp(280px, 39dvh, 420px);
  overflow-y: auto;
  padding-right: 2px;
}

.data-file-item {
  display: flex;
  flex: 0 0 auto;
  height: auto;
  /* 接了 UiButton 之后它是原语的根节点：原语默认居中，这一行是文件条目，得拉回左起。 */
  justify-content: flex-start;
  width: 100%;
  align-items: center;
  gap: 9px;
  padding: 9px 10px;
  border: 1px solid var(--legacy-fill-cool);
  border-radius: 8px;
  background: var(--legacy-paper);
  color: var(--legacy-ink-strong);
  cursor: pointer;
  font: inherit;
  text-align: left;
  transition: border-color 0.15s, background 0.15s, transform 0.15s;
}

/* 原语会把默认插槽包进一层 label 容器：这一行的排布在那一层之上，接管成同一套 flex。 */
.data-file-item :deep(.ui-button__label) {
  display: flex;
  width: 100%;
  align-items: center;
  gap: 9px;
}

.data-file-item:hover {
  border-color: var(--legacy-emerald-300);
  background: var(--legacy-emerald-pale);
  transform: translateX(2px);
}

.data-file-item.active {
  border-color: var(--legacy-emerald);
  background: linear-gradient(135deg, var(--legacy-emerald-mist), var(--legacy-emerald-pale));
  box-shadow: 0 2px 8px color-mix(in srgb, var(--legacy-emerald) 10%, transparent);
}

.data-file-item.loading {
  opacity: 0.65;
}

.data-file-icon {
  flex: 0 0 auto;
  min-width: 30px;
  padding: 4px 3px;
  border-radius: 5px;
  background: var(--legacy-emerald-100);
  color: var(--legacy-emerald-deeper);
  font-size: 9px;
  font-weight: 700;
  letter-spacing: 0.4px;
  text-align: center;
}

.data-file-main {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  gap: 3px;
}

.data-file-name {
  overflow-wrap: anywhere;
  color: var(--legacy-ink-graphite);
  font-size: 14px;
  font-weight: 600;
  white-space: normal;
}

.data-file-meta {
  color: var(--legacy-ink-mute);
  font-size: 12px;
  white-space: normal;
  overflow-wrap: anywhere;
}

/* 数据画像 */
.profile-card {
  margin-top: 16px;
  background: color-mix(in srgb, var(--legacy-paper) 80%, transparent);
  border-radius: 10px;
  border: 1px solid color-mix(in srgb, var(--legacy-void) 4%, transparent);
  overflow: hidden;
}

.department-settings {
  justify-content: space-between;
  padding: 12px 0;
  align-items: center;
  font-size: 14px;
  color: var(--ink-soft);
  overflow-wrap: anywhere;
}
.data-files-section .department-settings { align-items: center; gap: 10px; }
.profile-header {
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  padding: 12px 14px;
  background: color-mix(in srgb, var(--legacy-emerald) 6%, transparent);
  border-bottom: 1px solid color-mix(in srgb, var(--legacy-void) 4%, transparent);
}

.profile-heading {
  min-width: 0;
  display: flex;
  align-items: baseline;
  gap: 8px;
}

.profile-title {
  overflow-wrap: anywhere;
  font-size: 15px;
  font-weight: 600;
}

.profile-stats {
  flex: none;
  font-size: 13px;
  color: var(--legacy-ink-soft);
}

.data-file-actions {
  display: flex;
  min-width: 0;
  flex-wrap: wrap;
  align-items: flex-start;
  gap: 6px;
  flex-shrink: 1;
}

.data-action-btn {
  padding: 4px 9px;
  border: 1px solid var(--legacy-line-mute);
  border-radius: 5px;
  color: var(--legacy-ink-graphite-deep);
  cursor: pointer;
  font: inherit;
  font-size: 11px;
}

.col-list {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 280px), 1fr));
  padding: 8px 0;
}

.col-item {
  padding: 10px 14px;
  border-bottom: 1px solid var(--legacy-fill-plain);
}

.col-item { min-width: 0; }

.col-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin-bottom: 4px;
}

.col-icon {
  font-size: 13px;
}

.col-name {
  overflow-wrap: anywhere;
  font-size: 14px;
  font-weight: 500;
  color: var(--legacy-ink-strong);
}

.col-type {
  font-size: 11px;
  color: var(--legacy-ink-soft);
  background: var(--legacy-fill);
  padding: 1px 6px;
  border-radius: 4px;
}

.col-missing {
  margin-left: auto;
  font-size: 11px;
  padding: 1px 6px;
  border-radius: 4px;
}

.col-missing.warn { color: var(--legacy-ep-orange); }

.col-stats {
  font-size: 13px;
  overflow-wrap: anywhere;
  color: var(--legacy-ink-soft);
}

/* 快捷操作 */
.quick-actions {
  margin-top: 20px;
}

.quick-actions h4 {
  font-size: 13px;
  font-weight: 600;
  color: var(--legacy-ink-strong);
  margin-bottom: 10px;
}

.quick-chip {
  display: block;
  width: 100%;
  text-align: left;
  padding: 10px 14px;
  margin-bottom: 6px;
  background: var(--legacy-paper);
  border: 1px solid var(--legacy-line-hair);
  border-radius: 8px;
  cursor: pointer;
  font-size: 13px;
  font-family: inherit;
  color: var(--legacy-ink-strong);
  transition: all 0.15s;
}

.quick-chip:hover {
  border-color: var(--legacy-ep-primary);
  color: var(--legacy-ep-primary);
  background: color-mix(in srgb, var(--legacy-ep-primary) 3%, transparent);
  transform: translateX(3px);
}

.data-panel {
  color: var(--text);
  padding: 0 18px 18px;
}

.data-panel::-webkit-scrollbar-thumb {
  background: color-mix(in srgb, var(--legacy-steel) 25%, transparent);
}

.upload-section,
.data-files-section {
  border-bottom-color: var(--line);
}

.upload-btn {
  background: linear-gradient(135deg, var(--cyan), var(--legacy-aqua));
  color: var(--legacy-night);
  box-shadow: 0 10px 24px color-mix(in srgb, var(--legacy-aqua-bright) 14%, transparent);
}

.upload-btn.loading {
  background: color-mix(in srgb, var(--legacy-aqua-bright) 25%, transparent);
  color: var(--ink-soft);
}

.upload-hint,
.data-file-meta,
.col-type,
.col-stats {
  color: var(--muted);
}

.section-heading,
.quick-actions h4,
.col-name {
  color: var(--text);
}

.file-count,
.col-type {
  background: color-mix(in srgb, var(--legacy-aqua-bright) 10%, transparent);
  color: var(--cyan);
}

.data-file-item,
.profile-card,
.col-item,
.quick-chip {
  background: color-mix(in srgb, var(--legacy-paper) 3.5%, transparent);
  border-color: var(--line);
}

.data-file-item:hover,
.data-file-item.active,
.quick-chip:hover {
  border-color: color-mix(in srgb, var(--legacy-aqua-bright) 42%, transparent);
  background: color-mix(in srgb, var(--legacy-aqua-bright) 8%, transparent);
  color: var(--cyan);
}

.data-file-name,
.profile-title,
.profile-stats {
  color: var(--text);
}

.data-action-btn {
  border-color: var(--line-strong);
  background: color-mix(in srgb, var(--legacy-paper) 4%, transparent);
  color: var(--ink-soft);
}

.data-action-btn:hover {
  border-color: var(--blue);
  color: var(--legacy-periwinkle-pale);
}

/* 删除入口（W2-3）：只借 --danger 一个语义色，不给它加底色渐变（视觉文档 §5.3 彩色预算） */
.data-action-btn--danger {
  border-color: var(--border-2);
  color: var(--danger);
}

.data-action-btn--danger:hover {
  border-color: var(--danger);
}

.col-missing.ok {
  color: var(--green);
  background: color-mix(in srgb, var(--green) 10%, transparent);
}

.col-missing.warn {
  color: var(--amber);
  background: color-mix(in srgb, var(--amber) 10%, transparent);
}

.col-missing.bad {
  color: var(--legacy-coral);
  background: color-mix(in srgb, var(--red) 10%, transparent);
}
</style>
