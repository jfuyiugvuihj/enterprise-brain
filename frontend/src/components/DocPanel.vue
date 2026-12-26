<script>
/**
 * R288 · G01 —— 「这一篇到底能不能被问到」那张脸的唯一算法，放在模块作用域，
 * 好让用例直接对判据本身打反证，不必隔着模板猜。
 *
 * 读数只有一个来源：GET /documents/catalog 的每一行（app/documents/catalog.py 的
 * public_document_row 随每行发出 parse_status 与 index_status），本屏不新增端点，
 * 也不接半截 —— 拿不到的状态一律画「读不到」。
 *
 * 三条判据写在这里：
 *   1 只有 index_status 为 indexed 才可以说「已可检索」。parse_status 为 ready 只说明
 *      解析那一步成了，不等于检索得到：两枚字段在后端是正交的（index_policy.py 的注释
 *      明写「解析成功但按策略不入索引」没有第五个 parse_status 可写）。
 *      拿 ready 冒充 indexed 就是本仓最看重的那类假话。
 *   2 后端把「没记过」和认不出的值一并归成 pending（catalog.py 的 _normalise_parse_status），
 *      所以 pending 分不出「正在解析」与「这台机器从没记过这一列」，不许画成「解析中」；
 *      只有 parsing 才是后端明说的在途值。
 *   3 「解析中」还有第二条诚实来源：本屏自己那发上传请求还挂着 —— 这是界面亲眼看见的
 *      在途，不是猜的。inflight 由调用方显式传进来，纯函数不读全局状态。
 */
export default { name: 'DocPanel' }

const INDEX_STATUS_EXCLUDED = 'excluded'
const INDEX_STATUS_INDEXED = 'indexed'

/** 后端给的字面量归一：非字符串、大小写、首尾空白都在此收口，其余一律当没读到。 */
function statusWord(value) {
  return typeof value === 'string' ? value.trim().toLowerCase() : ''
}

/** 屏上那几个字只出自这张表；excluded 不在表里，它走 R49 那张「未索引」的脸。 */
export const RETRIEVAL_FACE_LABEL = {
  parsing: '正在读取',
  retrievable: '可用于问答',
  parsed: '已读取内容',
  failed: '读取失败',
  stalled: '仍在等待结果',
  unreadable: '状态未知',
}

/**
 * 一行的检索状态。参数全部显式传入，所以「谁在途」「谁这次没读到」都由调用方负责：
 *   inflight   本屏还挂着上传请求的文件名（界面自己知道的在途，优先级最高）
 *   unreadable 这一格这次取数没成功时点名的文件名（只点刚上传那几条，不牵连同屏其它行）
 *   stalledNames 盯过一整轮窗口仍没落定的文件名：界面不替后端猜，改说「还没等到结果」
 */
export function retrievalFace(row, inflight, unreadable, stalledNames) {
  const source = row && typeof row === 'object' ? row : {}
  const name = typeof source.filename === 'string' ? source.filename : ''
  const waiting = Array.isArray(inflight) ? inflight : []
  const missed = Array.isArray(unreadable) ? unreadable : []
  const expired = Array.isArray(stalledNames) ? stalledNames : []
  if (name && waiting.includes(name)) return 'parsing'
  if (name && missed.includes(name)) return 'unreadable'
  const index = statusWord(source.index_status)
  const parse = statusWord(source.parse_status)
  // excluded 排第一：那一行本来就有「未索引」+ 原因两句话（R49 判据②），本格再摆一张就成三句。
  // 空正文正是这一档最常见的组合：chat.py:3879 给它的读数是 parse_status=failed + excluded。
  if (index === INDEX_STATUS_EXCLUDED) return 'excluded'
  // 最新一版解析失败：这一行的最后一句话必须是失败，不许被上一版留下的 indexed 盖成成功。
  if (parse === 'failed') return 'failed'
  if (index === INDEX_STATUS_INDEXED) return 'retrievable'
  if (parse === 'parsing') return 'parsing'
  if (parse === 'ready') return 'parsed'
  // 后端只给 pending 时，界面分不出「还在解析」与「这一列从没记过」，也就不许装成分得出来：
  // 盯过一整轮窗口的报「还没等到结果」，没盯过的报「读不到」。两张脸都不说「已可检索」。
  return name && expired.includes(name) ? 'stalled' : 'unreadable'
}

/** excluded 返回空串：那一行已经有「未索引」加原因两句话，本格不再重复画一张脸。 */
export function retrievalFaceLabel(face) {
  return RETRIEVAL_FACE_LABEL[face] || ''
}

/**
 * 还没落定的两张脸：解析中与读不到都值得再读一次；其余就是终态。
 * stalled 刻意不在其内 —— 它是「窗口数满，这一屏不再自己猜」的收口，
 * 下一步由人点「再读一次」重新开窗，不由界面在后台无限续期。
 */
export function isUnsettledFace(face) {
  return face === 'parsing' || face === 'unreadable'
}

/** 轮询窗口的两个上限写死在模块里：次数与间隔，不靠调用方每次现编。 */
export const UPLOAD_POLL_MAX_TICKS = 6
export const UPLOAD_POLL_INTERVAL_MS = 1500

/**
 * 有限轮询的停止判据（纯函数）：窗口里一个名字都没有就停；数满上限次数就停；
 * 全部落定就停。返回 true 才许再发下一发取数。
 */
export function shouldReadUploadAgain(faces, ticksDone, maxTicks) {
  const limit = Number.isFinite(maxTicks) ? maxTicks : UPLOAD_POLL_MAX_TICKS
  const done = Number.isFinite(ticksDone) ? ticksDone : 0
  const list = Array.isArray(faces) ? faces : []
  if (done >= limit) return false
  if (!list.length) return false
  return list.some(face => isUnsettledFace(face))
}

// ==================== 上传密级（R313 格一） ====================
/**
 * 默认值就是后端那一句 classification: int = Form(1)（app/api/v1/chat.py:4506）里的 1。
 * 这一枚数字是「用户不动选择框」的唯一出口：表单带着 1 发出去，FastAPI 收到的分类与今天
 * （前端压根不发这一枚字段、由 Form 默认补上 1）逐字相同 —— 落库行、检索判定都不变，零行为变化。
 * 要挪这个默认只能连着后端那句一起挪：只改这里等于把默认悄悄换了位。
 */
export const DEFAULT_UPLOAD_CLASSIFICATION = 1

/**
 * 可选档位只放**今天真有人读得到**的那几档：1/2/3。出处是 app/common/rbac.py:31 的
 * ROLE_CLEARANCE = {staff:1, manager:2, admin:3, auditor:3} —— 检索按「主语 clearance >= 文档密级」判可见，
 * 所以上面这三档每一档都至少有一类账号看得见。
 * 后端词表里还有第 4 档（policy.py:25 core），但今天没有任何角色的 clearance 够得着它：把它放上
 * 下拉，等于让员工一键把自己的资料对全公司【含管理员】锁死，只剩 owner 通道能取回，而且界面上
 * 没有任何一句话会告诉他这件事。放不放 4 档属密级口径，是业主的闸门（H13/U5），不是界面该替客户定的。
 * 本屏也不给档位起名字 —— 3 级在后端同时对应 confidential 与 secret 两枚字面量，替客户挑一个名字
 * 就是造假。下拉每一档显示的仍是 lib/provenance.js 的 classificationLabel 那一句「密级 N 级」，全站只有那一份措辞。
 */
export const UPLOAD_CLASSIFICATION_LEVELS = Object.freeze([1, 2, 3])

/**
 * 表单值归一：只有名单里的整数才发得出去。空串、NaN、越界、被人手改过的 DOM value 一律退回默认档，
 * 免得把垃圾值写进 classification 那枚 NOT NULL 列 —— 后端不做白名单校验（它按 principal 判可见性），
 * 界面这边不能跟着不设防。
 */
export function normalizeClassification(value) {
  const level = Number(value)
  return UPLOAD_CLASSIFICATION_LEVELS.includes(level)
    ? level
    : DEFAULT_UPLOAD_CLASSIFICATION
}

// ==================== 行内真值（R313 格三） ====================
// 三句话读的全是 app/documents/catalog.py::public_document_row 随【每一行】发出的既有字段
// （owner_id / size_bytes / parse_status），本格不为任何人多开一次请求，也不要求后端加字段。
// 取不到就是取不到：那一格说「读不到」，不拿 0 B、不拿「无主」顶替。

/** 没有可信读数时的说法。与上面 retrievalFace 的「读不到」同词，不在这里另立第二套。 */
export const TRUTH_UNREADABLE_SUFFIX = '读不到'

/**
 * 归属人。后端把无主行记成 None（catalog.py 的 _is_unowned：None 或纯空白），legacy 行就是这个形状。
 * 键【缺席】是另一件事：那是老部署只回一串文件名时本屏自己造的 { filename } 行，服务端压根没答过
 * 归属，所以它不许被画成「无主」—— 那是一句关于数据的断言，而这一屏在那里没有断言的资格。
 */
export function ownerTruth(row) {
  const source = row && typeof row === 'object' ? row : {}
  if (!Object.prototype.hasOwnProperty.call(source, 'owner_id')) return '上传者' + TRUTH_UNREADABLE_SUFFIX
  const raw = source.owner_id
  const text = raw === null || raw === undefined ? '' : String(raw).trim()
  return text ? `上传者 ${text}` : '上传者无主'
}

/**
 * 「这一格有没有读数」只判一次。null / undefined / 空串 / 布尔 / 对象都不算数 —— 这里必须点名
 * 一条 JavaScript 的坑：Number(null) 与 Number('') 都是 0，直接 Number() 一下就把「后端没给出大小」
 * 画成了「0 B」，那是一句关于文件大小的假话（catalog.py::_resolved_size 返回的正是 int 或 None）。
 */
export function sizeNumber(value) {
  if (value === null || value === undefined || value === '') return null
  if (typeof value === 'boolean' || typeof value === 'object') return null
  const size = Number(value)
  return Number.isFinite(size) && size >= 0 ? Math.trunc(size) : null
}

/** 字节数成人话：分档尺子与 app/api/v1/data.py::_format_data_file_size 同一把（B / KB / MB，一位小数）。 */
export function documentSizeLabel(bytes) {
  const size = sizeNumber(bytes)
  if (size === null) return ''
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${(size / (1024 * 1024)).toFixed(1)} MB`
}

export function sizeTruth(row) {
  const source = row && typeof row === 'object' ? row : {}
  const label = documentSizeLabel(source.size_bytes)
  return label ? `大小 ${label}` : '大小' + TRUTH_UNREADABLE_SUFFIX
}

/**
 * 这一版解析到哪一步。后端只有四个合法值（catalog.py 的 PARSE_STATUSES，migrations/0006 的 CHECK），
 * 而 _normalise_parse_status 把「没记过」与认不出的值一并归成 pending —— 所以 pending 与键缺席都画
 * 「读不到」：这一屏分不出「正在解析」与「这台机器从没记过这一列」，也就不许装成分得出来。
 * 这条口径承接上面判据 2 已成的结论，不是本单新立的。
 */
export const VERSION_STAGE_LABEL = {
  ready: '内容已读取',
  parsing: '正在读取本版内容',
  failed: '本版内容读取失败',
}

export function stageTruth(row) {
  const source = row && typeof row === 'object' ? row : {}
  return VERSION_STAGE_LABEL[statusWord(source.parse_status)] || '本版 ' + TRUTH_UNREADABLE_SUFFIX
}

// ==================== 这一次上传的 PDF 提取读数（R338） ====================
/**
 * 员工视角：屏上那句「上传完成」可能是真话，但不完整 —— 一份 12 页是扫描页、OCR 那一档没跑成的
 * PDF 传完之后，那 12 页的内容永远搜不到。这句话后端今天已经说出来了（app/api/v1/chat.py:4412
 * _pdf_extraction_cell，契约 docs/api/contract-v1.md:2342），界面整格丢掉。本格把它搬上屏。
 *
 * 上传卡仅显示本次回执。预览单独读取所选版本保留的页数与来源，不用上传卡缓存或额外请求。
 *
 * 三条最容易失手的口径：
 *   ① null ⇒ 整格不画（非 PDF / .docx / .txt 走这一支）。把 null 画成「0 页扫描」是把「没读过」
 *     伪装成「读过」：chat.py:4424 为同一理由禁止后端发 {}，界面这边同判。{} 后端不会发，真发来
 *     了也不当 null 兜 —— 那一格该说的是「读不到」，同样不是「0 页」。
 *   ② R298 的两档不合并：「引擎不可用」与「引擎在、这几页没跑成」在回执里是两枚不同的句头
 *     （ocr.ENGINE_UNAVAILABLE_NOTE 与 loader.DEGRADATION_NOTE_PREFIX）。界面只把 degradation_note
 *     原文搬上屏，一字不改口，也不重写成「OCR 未启用」那种把两档捏成一档的话。
 *   ③ source_counts 一枚桶一句话：blank 与 ocr-empty 各说各的（chat.py:4421 明写不合并、不引申）。
 */

/**
 * 页码一次最多列这么多枚 —— 判据④要的截断规则是一枚写死的常量，不是渲染时现场编。
 * 超出的一律收成「另有 N 页未列出」，N 只从【这份列表自己没画下的条数】来：总数另有读数
 * （scanned_pages / page_count 那两枚），界面既不拿列表长度冒充总数，也不拿截断后的清单谎报还剩几页。
 */
export const PDF_PAGE_LIST_CAP = 12

/** 后端在线上传出的五枚桶名（app/rag/loader.py:73-77）：界面不重排成新词表，更不合并任何一枚。 */
export const PDF_PAGE_SOURCE_ORDER = Object.freeze([
  'text-layer',
  'ocr',
  'ocr-empty',
  'ocr-degraded',
  'blank',
])

/** 一枚桶一句人话，五句两两不同。这是给读的人加的注解，不是第二套判定：桶名仍以那一枚字面量为准。 */
export const PDF_PAGE_SOURCE_LABEL = Object.freeze({
  'text-layer': '文字层出字',
  'ocr': 'OCR 出字',
  'ocr-empty': 'OCR 跑了没检出字',
  'ocr-degraded': 'OCR 没跑成',
  'blank': '既无文字层也无图像',
})

/**
 * 这一格到底有没有读数：null / undefined / 数组 / 非对象都算「没读数」（非 PDF 那一支），一格都不画；
 * {} 是「有这一格，但一个数都没读到」，与 null 不是一件事，所以留在里面画「读不到」。
 */
export function hasPdfExtraction(cell) {
  return cell !== null && typeof cell === 'object' && !Array.isArray(cell)
}

/**
 * 页码成人话：「第 3、7、12 页」。非数字、0 与负数一律当没读到（PDF 的页码从 1 起）；
 * 超过 PDF_PAGE_LIST_CAP 枚就截，尾巴那句「另有 N 页未列出」说的就是没画下来的那几页。
 */
export function pdfPageNumberPhrase(numbers) {
  const list = (Array.isArray(numbers) ? numbers : [])
    .map(sizeNumber)
    .filter(page => page !== null && page > 0)
  if (!list.length) return ''
  const shown = list.slice(0, PDF_PAGE_LIST_CAP)
  const hidden = list.length - shown.length
  const head = `第 ${shown.join('、')} 页`
  return hidden > 0 ? `${head}，另有 ${hidden} 页未列出` : head
}

/**
 * 逐页来源：回执里有几枚桶就画几句，缺席的桶不画（替它补一句 0 页，等于替后端说它没说的话）。
 * 词表外的新桶按【原词】上屏 —— 宁可留一句看不懂的读数，也不静默丢掉一格。
 */
export function pdfSourceCountEntries(counts) {
  const source = hasPdfExtraction(counts) ? counts : null
  if (!source) return []
  const words = PDF_PAGE_SOURCE_ORDER.filter(word => Object.prototype.hasOwnProperty.call(source, word))
  for (const word of Object.keys(source)) {
    if (!words.includes(word)) words.push(word)
  }
  return words.map(word => {
    const count = sizeNumber(source[word])
    const label = PDF_PAGE_SOURCE_LABEL[word] || word
    return {
      word,
      count,
      text: count === null ? `${label}${TRUTH_UNREADABLE_SUFFIX}` : `${label} ${count} 页`,
    }
  })
}

/**
 * 上屏那几句话，一行一枚 { key, tone, lead, entries }；返回 [] ⇒ 整格不画（判据①）。
 * lead 是给人看的那一句，entries 只在「逐页来源」那行有内容（一枚桶一段，各说各的）。
 * 降级那一行的 lead 就是 degradation_note 的【原文】（判据③）；tone 只有 info / warn 两档，
 * 而 warn 的意义全在文字里 —— 红色只是补强，读屏拿到的是那两句字（判据⑦）。
 */
export function pdfExtractionLines(cell, { historical = false } = {}) {
  if (!hasPdfExtraction(cell)) return []
  const lines = []

  const pageCount = sizeNumber(cell.page_count)
  const scannedPages = sizeNumber(cell.scanned_pages)
  const numbers = pdfPageNumberPhrase(cell.scanned_page_numbers)
  const scope = historical ? '本版' : '本次'
  const tally = [pageCount === null ? `总页数${TRUTH_UNREADABLE_SUFFIX}` : `${scope}共 ${pageCount} 页`]
  if (scannedPages === null) {
    tally.push(`扫描页${TRUTH_UNREADABLE_SUFFIX}`)
  } else if (scannedPages > 0) {
    // 总数只出自 scanned_pages 这一枚读数；后面那串页码是回执自己那份清单的列举，两件事各说各的。
    tally.push(`扫描页 ${scannedPages} 页`)
  } else {
    tally.push('没有扫描页')
  }
  // 页码那一串单独上屏：清单与总数哪个读得出就画哪个。总数读不到时不许顺手把清单也藏掉 ——
  // 那是员工唯一能拿去逐页核对的东西（判据④），藏掉它等于把「没读到」说成「没有这回事」。
  if (numbers) tally.push(numbers)
  lines.push({ key: 'tally', tone: 'info', lead: tally.join(' · '), entries: [] })

  const sources = pdfSourceCountEntries(cell.source_counts)
  lines.push({
    key: 'sources',
    tone: 'info',
    lead: sources.length ? '逐页来源' : `逐页来源${TRUTH_UNREADABLE_SUFFIX}`,
    entries: sources,
  })

  if (scannedPages > 0) {
    lines.push({
      key: 'scan-table-limit',
      tone: 'info',
      lead: '扫描页仅提取文字。核对表格行列和金额时，请打开 PDF 原件或上传原始 Excel 文件。',
      entries: [],
    })
  }

  const note = typeof cell.degradation_note === 'string' ? cell.degradation_note : ''
  if (note.trim()) {
    lines.push({ key: 'degradation', tone: 'warn', lead: note, entries: [] })
  } else if (historical) {
    const degraded = pdfPageNumberPhrase(cell.ocr_degraded_page_numbers)
    if (degraded) lines.push({ key: 'degradation', tone: 'warn', lead: `未完成 OCR（${degraded}）`, entries: [] })
  }
  return lines
}

const PDF_PREVIEW_QUALITY_LABEL = {
  readable: '已提取可读内容',
  partial: '部分内容已提取',
  unreadable: '未提取到可读内容',
  failed: '读取失败',
}

export function pdfPreviewQualityLabel(quality) {
  return Object.hasOwn(PDF_PREVIEW_QUALITY_LABEL, quality?.status)
    ? PDF_PREVIEW_QUALITY_LABEL[quality.status]
    : '未记录这一版的读取情况'
}
</script>

<script setup>
const emit = defineEmits(['ask'])
import { computed, onDeactivated, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { http, errorDetail } from '../lib/http'
import { normalizeError } from '../lib/errcodes'
import { usePageReturn } from '../composables/usePageReturn'
import { useVisibleAccessReview } from '../composables/useVisibleAccessReview'
import { documentQuestion } from '../lib/document-selection'
import DocumentPreviewModal from './DocumentPreviewModal.vue'
import { documentCsv } from '../lib/documentCsv'
import PdfExtractionReadout from './PdfExtractionReadout.vue'
import { UiButton, UiEmptyState, UiErrorState, UiLoadingState } from './ui'
import VersionImpact from './VersionImpact.vue'
import { CloudUpload, FileText, Files, FileSpreadsheet } from 'lucide-vue-next'
// 删除确认沿用本仓已有那一套两步内联状态机（ArtifactList.vue 的 advanceDelete，
// DataPanel.vue 与 ChatPanel.vue 都是这么引的），不再新建第三套词汇。
import { advanceDelete, deleteButtonLabel, isPendingDelete } from './ArtifactList.vue'
// 密级这一格不自造措辞：整数级怎么说成人话，全站只有 lib/provenance.js 那一份口径
// （classificationLabel：整数级就说「密级 N 级」，不替客户发明档位名字）。
import { classificationLabel } from '../lib/provenance'
import { fileAccessLabel, fileClassificationLevel, filterFileClassification } from '../lib/file-access'
import RecordFinder from './ui/RecordFinder.vue'
import FileDirectoryControls from './ui/FileDirectoryControls.vue'
import { useFileDirectory } from '../composables/useFileDirectory'
import UiSearchSuggestions from './ui/UiSearchSuggestions.vue'
import { sortSuggestions } from '../composables/useSearchSuggestions'

// 列表存的是【行】而不是裸文件名：GET /documents/catalog 每一行都带着
// index_status / index_reason（app/documents/catalog.py 的 public_document_row），
// R49 判据②要的那张「未索引」脸只能从这两枚字段来。以前这里把行压成 filename 就丢掉
// 了它们 —— 服务端答了，界面把答案扔了，用户上传被排除的那篇就此在库里查无此脸。
const docs = ref([])
const listState = ref('loading')
// R313 格二 · 「有 N 份存在，但你看不见」那一格。读的是 GET /documents/catalog 成功体里的
// restricted（app/api/v1/chat.py:4235；形状只出自 app/api/v1/restricted.py 那一份 —— R200）。
// 后端早就把这句话发出来了，界面此前一个字都不提，权限不足的员工站在有资料的库里听到的仍是
// 「知识库是空的」（R313 当时屏上的原话；今天这一格写的是「这里还没有文档」）—— 那是会让人去重复上传、去找管理员的假话，不是措辞洁癖。
// 这里只取 count 与 message 两格：restricted_summary 本来就不点名资源，界面这边一枚也不补。
const restricted = ref(null)
// 本面板自己的失败提示；401 不在这里判，统一交给 lib/http.js 的响应拦截。
const notice = ref('')
// notice 以前是一句话，外加一个不管发生什么都「重新加载列表」的按钮。
// 现在把「哪一种事没成」和「重载列表是不是真的补救动作」分开带，交给 UiErrorState 呈现。下面这枚初值因此从不上屏，链路逐枚现读：屏上那一格吃 noticeTitle（DocPanel.vue:965「:title="noticeTitle"」），而它受 v-if 管（DocPanel.vue:964「v-if="notice"」）；noticeTitle 全件只有一处写者，就在 raiseNotice 之内（DocPanel.vue:365「noticeTitle.value = title」，函数头 DocPanel.vue:364「function raiseNotice(title, detail, retryable) {」），它的四枚调用点各自都带标题 —— DocPanel.vue:563「raiseNotice('文档列表没加载出来'」、DocPanel.vue:624「raiseNotice('文件没能下载'」、DocPanel.vue:807「raiseNotice('部分文档没能删除'」、DocPanel.vue:809「raiseNotice('删除没有完成'」；notice 的另一枚写者只把这条提示撤下来（DocPanel.vue:371「notice.value = ''」），撤下来时那一格压根不在屏上。坐标现读自主树 c3d386c，动到那几行请连带改这枚锚。
const noticeTitle = ref('这一步没有完成')
const noticeRetry = ref(false)

function raiseNotice(title, detail, retryable) {
  noticeTitle.value = title
  notice.value = detail
  noticeRetry.value = Boolean(retryable)
}

function dismissNotice() {
  notice.value = ''
  noticeRetry.value = false
}
const uploads = ref([])
const dragOver = ref(false)
const visibilityBusy = ref('')
const props = defineProps({
  userRole: {
    type: String,
    default: 'staff'
  }
})
const isAdmin = computed(() => props.userRole === 'admin')
// 上传档位跟着角色走：员工只能 1 级，负责人 1—2 级，管理员 1—3 级，审计员不投料。
// 服务端仍会在 app/api/v1/chat.py::upload_document 再判一次，这里只是不展示做不到的选项。
const UPLOAD_LEVELS_BY_ROLE = Object.freeze({
  staff: Object.freeze([1]),
  manager: Object.freeze([1, 2]),
  admin: Object.freeze([1, 2, 3]),
  auditor: Object.freeze([])
})
const allowedUploadLevels = computed(() => UPLOAD_LEVELS_BY_ROLE[props.userRole] || [])
const canUpload = computed(() => allowedUploadLevels.value.length > 0)
const searchQuery = ref('')
const documentResults = ref(null)
const uploadInput = ref(null)
// R313 格一 · 这一发上传按几级走。默认值与后端 chat.py 的 Form(1) 同值：不碰选择框 ⇒ 发出去的
// 仍是 1 级，与今天（压根不发这一枚字段）等价。改它只影响改后拼出去的那几份表单：
// 每一发读这一枚值的时刻在「建 FormData 那一刻」（见 uploadSingleFile），表单拼完之后再改下拉追不上它。
const uploadClassification = ref(DEFAULT_UPLOAD_CLASSIFICATION)

/**
 * 密级这一格的说法只经由全站那一份 classificationLabel（lib/provenance.js:147：整数级就说「密级 N 级」，
 * 不替客户发明档位名字）。它吃的是字符串（同文件 textOf 只认 string），所以这里补那一枚转换，
 * 措辞一个字都不改；顺手把值归一，屏上说的与表单发的中间就没有第二条路。
 */
function classificationWords(level) {
  return classificationLabel(String(normalizeClassification(level)))
}

/** 下拉里的每一档：文案走上面那一枚出口，本屏只负责把档位排出来。 */
const classificationChoices = computed(() => allowedUploadLevels.value.map(level => ({
  value: level,
  label: classificationWords(level),
  isDefault: level === DEFAULT_UPLOAD_CLASSIFICATION,
})))

watch(allowedUploadLevels, levels => {
  if (!levels.includes(uploadClassification.value)) {
    uploadClassification.value = levels[0] ?? DEFAULT_UPLOAD_CLASSIFICATION
  }
})

/** 密级与共享范围分开说：默认密级不能承诺跨部门公开。 */
const classificationNote = computed(() => {
  if (!canUpload.value) return '当前角色不能上传资料。'
  if (Number(uploadClassification.value) === 3) return '管理员和有权访问该文档的审计员可读。'
  if (Number(uploadClassification.value) === 2) return '管理员及授权范围内的负责人、审计员可读。'
  return '默认限本部门和管理员查看。跨部门共享由管理员设置。'
})

/**
 * 后端在成功体里说「有 N 份文档存在，但不在当前账号的可见范围内」，界面此前一个字都不提。
 * 计数只认正整数：restricted_summary 给的是 len(withheld)，界面上不许出现 NaN、负数或小数
 * 冒充份数；拿不到正的数就当这一格不存在。这把尺与 DataPanel.vue 的 rowCount 同一条（R186 已成口径）。
 */
function restrictedCount(value) {
  const count = Number(value)
  return Number.isFinite(count) && count > 0 ? Math.trunc(count) : 0
}

/** message 缺席时的兜底句：句式与后端那一句同构，只是没有数（有数的时候一律用后端原句）。 */
const RESTRICTED_DOCS_FALLBACK =
  '这里仅显示你有权查看的文档。如需查看其他资料，请联系管理员核对所属部门和查看权限。'

/**
 * 那一格的正脸：说「有 N 份存在但你看不见」，一个文件名都不点。
 * 点名一件对方无权访问的文档本身就是泄露，后端那两份投影里也没有名字，界面这边一枚都不补。
 * 形状照 DataPanel.vue:288 的 restrictedNotice，不另创第二套说法。
 */
const restrictedNotice = computed(() => {
  const tally = restricted.value
  const count = restrictedCount(tally && tally.count)
  if (!count) return null
  return {
    count,
    title: `还有 ${count} 份文档没有列在这里`,
    description: String((tally && tally.message) || '') || RESTRICTED_DOCS_FALLBACK,
  }
})
const preview = reactive({
  open: false,
  table: null,
  rowScope: null,
  filename: '',
  version: null,
  kind: 'text',
  text: '',
  blobUrl: '',
  loading: false,
  error: '',
  truncated: false,
  parseQuality: null,
  pageNumber: null,
  textLocationNotice: '',
})
const route = useRoute()
const router = useRouter()
let previewRequest = 0
let catalogRequest = 0
const checkingAccess = ref(false)

function startProgressTimer(item) {
  item.progress = Math.max(item.progress, 5)
  item.progressTimer = setInterval(() => {
    if (item.status !== 'uploading') {
      stopProgressTimer(item)
      return
    }
    const limit = item.phase === 'processing' ? 99 : 60
    if (item.progress < limit) {
      item.progress += Math.max(1, Math.ceil((limit - item.progress) * 0.12))
    }
  }, 400)
}

function stopProgressTimer(item) {
  if (!item.progressTimer) return
  clearInterval(item.progressTimer)
  item.progressTimer = null
}

function createUploadItem(file) {
  return reactive({
    id: `${Date.now()}-${Math.random().toString(36).slice(2)}`,
    name: file.name,
    status: 'uploading',
    phase: 'uploading',
    progress: 0,
    progressTimer: null,
    msg: '正在上传...',
    // 队列项带得上「这一发实际带出去的那一档」，回执之后回看还在（R313 格一）。
    // 初值就是后端 Form(1) 那一枚：uploadSingleFile 建表单时会按选择框改写它。
    // R338：这一格只活在【刚回来的那一发】回执里，所以初值是「没读数」而不是 0。
    // 判据①：回执为 null（非 PDF / .docx / .txt）⇒ pdfLines 是空数组 ⇒ 整格一笔都不画。
    pdf: null,
    pdfLines: [],
    classification: DEFAULT_UPLOAD_CLASSIFICATION
  })
}

// ==================== 未索引那张脸（R49 判据②） ====================
// 两枚字面量与 retrievalFace 共用模块作用域里的那一份，不在这里再声明一遍。

// 后端把「为什么没入索引」编成了稳定码（app/documents/index_policy.py），这里只把码念成
// 人话：句子不带数字，也不带码名——实测长度与阈值归服务端那句 notice 说，界面不另算一份。兜底这一句也不点屏名：服务端那句兜底长在 app/documents/index_policy.py:259（锚串 return "该文档未进入），它将来叫什么由 R422 那一单收口，本单一字不碰；界面这边不跟着报第三个名字。坐标现读自主树 c3d386c。
const INDEX_REASON_TEXT = {
  no_text_content: '没有读到可用文字，请检查文件是否为空白',
  below_minimum_size: '正文太短，请补充内容后重新上传',
  placeholder_skeleton: '大部分内容尚未填写，请填写后重新上传',
  outline_only_shell: '目前只有小节标题，请补充正文后重新上传',
  unchanged_content: '内容与已有版本相同',
  index_refused: '暂时无法使用这份资料，请稍后重试',
}
const INDEX_REASON_UNKNOWN = '暂时无法使用这份资料进行问答'

/** 三态分明：excluded 才有脸，indexed 不涂，键 absent 是 R49 之前入库的历史行。
 *  契约（catalog.py 的 public_document_row）明写客户端不许靠字段消失去推断，也不许把
 *  「从没判过」画成「故意不入索引」—— 所以 unrecorded 这一格什么都不画。 */
function indexStatus(row) {
  const status = row.index_status
  return status === INDEX_STATUS_EXCLUDED || status === INDEX_STATUS_INDEXED ? status : 'unrecorded'
}

function isExcluded(row) {
  return indexStatus(row) === INDEX_STATUS_EXCLUDED
}

function canUseDocument(row) {
  return indexStatus(row) === INDEX_STATUS_INDEXED && statusWord(row.parse_status) !== 'failed'
}

function indexReasonText(row) {
  const reason = row.index_reason
  const known = typeof reason === 'string' && Object.prototype.hasOwnProperty.call(INDEX_REASON_TEXT, reason)
  return known ? INDEX_REASON_TEXT[reason] : INDEX_REASON_UNKNOWN
}

function uploadMessage(data) {
  const version = Number.isInteger(data.version) && data.version > 0 ? '第 ' + data.version + ' 版' : ''
  if (data.index_publication?.reason === 'unchanged_content') {
    return '文件内容相同，已保留' + (version || '原版本') + '，没有新增版本。'
  }
  if (isExcluded(data)) return '文件已保留，暂不能用于问答。' + indexReasonText(data) + '。'
  if (data.status === 'ok' && indexStatus(data) === 'indexed') {
    return [version, '已可用于问答'].filter(Boolean).join(' · ')
  }
  return data.message || '上传完成'
}

const excludedDocs = computed(() => filteredDocs.value.filter(row => isExcluded(row)))

// 过滤后的文档列表
const listClassification = ref('')

const docScope = computed(() => filterFileClassification(docs.value, listClassification.value))
const { results: filteredDocs, rows: pageDocs, page, pages, order, date: fileDate, reset, reveal } =
  useFileDirectory(docScope, searchQuery, listClassification, row =>
    [row.owner_id && ownerTruth(row), row.version && '第 ' + row.version + ' 版', rowFaceText(row) || stageTruth(row), isExcluded(row) && '暂不能用于问答'].filter(Boolean).join(' '))
function resetDocumentFilters() {
  reset()
  documentResults.value?.focus({ preventScroll: true })
}
watch([page, order, searchQuery, listClassification], () => {
  if (documentResults.value) documentResults.value.scrollTop = 0
  cancelDelete()
})
const documentChoices = computed(() => listState.value === 'ready' && searchQuery.value.trim()
  ? sortSuggestions(filteredDocs.value.map(row => ({
    label: row.filename, category: '文档', row,
    detail: [fileDate(row), row.version && '第 ' + row.version + ' 版', rowFaceText(row) || stageTruth(row)].filter(Boolean).join(' · '),
  })), searchQuery.value) : [])

function previewChoice({ row }) {
  if (!reveal(row.filename)) return
  openDocument(row.filename, row.version)
}

/**
 * restricted 只按【形状】读：这一格只承认 count 与 message 两枚字段，别的一概不带进界面。
 * 后端今天不给名字（restricted_summary 的注释明写「资源标识一个字节都不进返回体」），
 * 界面这里再设一道：将来谁把投影改胖了，也带不出一串文件清单。
 */
function readRestricted(payload) {
  if (!payload || typeof payload !== 'object') return null
  return { count: payload.count, message: payload.message }
}

/** 返回值就是「这一发列表读到了没有」：轮询那一格要据此决定读不读得到状态。 */
async function loadDocs(quiet = false) {
  const request = ++catalogRequest
  if (quiet !== true) {
    listState.value = 'loading'
    dismissNotice()
  }
  // 上一轮那句「有 N 份看不见」不属于这一轮：重载先清，失败也清，不许留成陈话（与 DataPanel 同一条）。
  if (quiet !== true) restricted.value = null
  try {
    const res = await http.get('/documents/catalog', {
      params: { _ts: Date.now() }
    })
    if (request !== catalogRequest) return false
    // 行原样留下，索引状态才有地方住；老部署只回一串文件名时也接得住（回退成 unrecorded）。
    docs.value = (res.data.documents || [])
      .map(item => (typeof item === 'string' ? { filename: item } : item))
      .filter(row => Boolean(row && row.filename))
    // 服务端这一腿答了「有 N 份你看不见」，界面就得说这句话；它没给就是真没有。
    restricted.value = readRestricted(res.data.restricted)
    listState.value = 'ready'
    if (preview.open && !docs.value.some(row => row.filename === preview.filename)) {
      closeDocumentPreview()
      raiseNotice('这份文档已无法查看', '文档已被移除或共享范围已变化。请从列表选择其他文档。', false)
    }
    return true
  } catch (err) {
    if (request !== catalogRequest) return false
    listState.value = 'failed'
    if (checkingAccess.value || quiet === true) resetDocumentPreview()
    docs.value = []
    restricted.value = null
    console.error('文档列表加载失败', err)
    const detail = err?.response?.status === 503
      ? '资料服务暂时不可用，请稍后点击重新加载。'
      : errorDetail(err, '文档列表加载失败')
    raiseNotice('文档列表没加载出来', detail, true)
    return false
  } finally {
    if (request === catalogRequest) checkingAccess.value = false
  }
}

function recheckDocumentAccess() {
  if (document.hidden || checkingAccess.value) return
  checkingAccess.value = true
  void loadDocs()
}

async function fetchDocumentBlob(filename, inline = false, version = null) {
  const res = await http.get(`/documents/${encodeURIComponent(filename)}/file`, {
    responseType: 'blob',
    params: { inline, version_number: version, _ts: Date.now() }
  })
  return res.data
}

async function openDocument(filename, version = null, { pageNumber = null, section = '' } = {}) {
  resetDocumentPreview()
  const request = previewRequest
  preview.open = true
  preview.filename = filename
  preview.version = version
  preview.kind = 'text'
  preview.text = ''
  preview.loading = true
  preview.error = ''
  preview.truncated = false
  try {
    const res = await http.get(`/documents/${encodeURIComponent(filename)}/preview`, {
      params: { version_number: version, _ts: Date.now() }
    })
    if (request !== previewRequest) return
    preview.kind = res.data.kind || 'text'
    preview.table = documentCsv(filename, res.data)
    preview.rowScope = res.data.row_scope ?? null
    if (preview.table) preview.kind = 'table'
    preview.pageNumber = pageNumber
    preview.textLocationNotice = section ? '依据位置：' + section : ''
    preview.text = res.data.text || ''
    preview.truncated = Boolean(res.data.truncated)
    if (preview.kind === 'pdf') {
      preview.parseQuality = res.data.parse_quality ?? null
      const observedVersion = preview.parseQuality?.version
      if (version === null && Number.isInteger(observedVersion) && observedVersion > 0) preview.version = observedVersion
      const blob = await fetchDocumentBlob(filename, true, preview.version)
      if (request !== previewRequest) return
      preview.blobUrl = URL.createObjectURL(blob)
    }
  } catch (err) {
    if (request !== previewRequest) return
    preview.error = errorDetail(err, '文件预览失败')
    if ([403, 404].includes(err?.response?.status)) await loadDocs(true)
  } finally {
    if (request === previewRequest) preview.loading = false
  }
}

function resetDocumentPreview() {
  previewRequest += 1
  preview.open = false
  preview.table = null
  preview.rowScope = null
  preview.text = ''
  preview.parseQuality = null
  preview.pageNumber = null
  preview.textLocationNotice = ''
  if (preview.blobUrl) {
    URL.revokeObjectURL(preview.blobUrl)
    preview.blobUrl = ''
  }
}

function openRow(row, event) {
  const button = event?.currentTarget || document.activeElement
  const element = button?.closest?.('[data-testid="doc-row"]')
  returnAnchor = element && { element, filename: row.filename, version: row.version }
  openDocument(row.filename, row.version)
}
let returnAnchor
function closeDocumentPreview() {
  const anchor = returnAnchor
  returnAnchor = null
  resetDocumentPreview()
  if (anchor && anchor.filename === preview.filename && anchor.version === preview.version) {
    requestAnimationFrame(() => {
      if (preview.open || !anchor.element.isConnected ||
          !pageDocs.value.some(row => row.filename === anchor.filename && row.version === anchor.version)) return
      anchor.element.scrollIntoView({ block: 'center', behavior: 'instant' })
      anchor.element.querySelector('[data-testid="document-open"]')?.focus({ preventScroll: true })
    })
  }
  if (route?.query.document !== preview.filename || preview.version === null) return
  const back = router.options?.history?.state?.back
  const via = route.query.via
  if (['overview', 'project-graph'].includes(via) && back && router.resolve(back).name === via) {
    router.back()
    return
  }
  const query = { ...route.query }
  delete query.via
  delete query.document
  delete query.version
  delete query.page
  delete query.section
  router.replace({ query, hash: route.hash })
}

function positiveQueryInteger(value) {
  return typeof value === 'string' && /^[1-9]\d*$/.test(value) && Number.isSafeInteger(Number(value))
}

watch([
  () => route?.query.document,
  () => route?.query.version,
  () => route?.query.page,
  () => route?.query.section,
], ([filename, version, page, section]) => {
  // A malformed version link must never open the latest version.
  if (typeof filename === 'string' && filename.trim() && positiveQueryInteger(version)) {
    openDocument(filename, version, {
      pageNumber: positiveQueryInteger(page) ? Number(page) : null,
      section: typeof section === 'string' ? section.trim().slice(0, 300) : '',
    })
  } else if (preview.version !== null) {
    resetDocumentPreview()
  }
}, { immediate: true })

async function downloadDocument(filename, version = null) {
  try {
    const blob = await fetchDocumentBlob(filename, false, version)
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = filename
    link.click()
    setTimeout(() => URL.revokeObjectURL(url), 60000)
  } catch (err) {
    raiseNotice('文件没能下载', errorDetail(err, '文件下载失败'), false)
    if ([403, 404].includes(err?.response?.status)) await loadDocs(true)
  }
}

function isEnterpriseShared(row) {
  return typeof row?.visibility === 'string' && row.visibility.trim() === 'enterprise_shared'
}

function canEnterpriseShare(row) {
  return isAdmin.value && fileClassificationLevel(row) === 1 && canUseDocument(row)
}

async function setDocumentVisibility(filename, visibility) {
  if (!isAdmin.value) return
  visibilityBusy.value = filename
  dismissNotice()
  try {
    await http.put(`/documents/${encodeURIComponent(filename)}/visibility`, { visibility })
    await loadDocs()
  } catch (err) {
    const code = err?.response?.data?.detail
    const detail = code === 'enterprise_shared_requires_level_1'
      ? '只有 1 级资料可以发布到企业内共享。'
      : code === 'document_not_indexed'
        ? '这份文件还不能用于问答，暂时无法发布。'
        : errorDetail(err, '共享范围没有更新')
    raiseNotice('共享范围没有更新', detail, false)
  } finally {
    visibilityBusy.value = ''
  }
}

const pendingUpdates = ref([])
const pendingUpdate = computed(() => pendingUpdates.value[0])
const checkingUpdate = ref(false)
const versionError = ref('')
const expectedVersions = new WeakMap()
let reviewToken = 0

function clearUpdates() {
  reviewToken++
  pendingUpdates.value = []
  checkingUpdate.value = false
  versionError.value = ''
}

function nextUpdate() {
  pendingUpdates.value.shift()
  versionError.value = ''
}

async function confirmDocument() {
  if (!pendingUpdate.value || checkingUpdate.value || versionError.value) return
  const { row, file, level } = pendingUpdate.value
  const token = reviewToken
  checkingUpdate.value = true
  const loaded = await loadDocs(true)
  if (token !== reviewToken) return
  checkingUpdate.value = false
  const latest = docs.value.find(doc => doc.filename === row.filename)
  if (!loaded || !latest || latest.version !== row.version || latest.classification !== row.classification ||
      latest.visibility !== row.visibility || latest.owner_id !== row.owner_id || level !== normalizeClassification(uploadClassification.value)) {
    versionError.value = '未能确认原版本和权限。请取消，刷新列表后重新选择文件。'
    return
  }
  expectedVersions.set(file, row.version)
  nextUpdate()
  await sendDocuments([file])
}

async function uploadFilesParallel(files) {
  if (pendingUpdate.value || listState.value !== 'ready') {
    raiseNotice('还不能上传', '请先完成版本确认，或等文档列表加载完成后重新选择文件。', false)
    return
  }
  if (new Set(files.map(file => file.name.trim())).size !== files.length) {
    raiseNotice('所选文件有重名', '本次未上传。请把重名文件分开选择，或先改名。', false)
    return
  }
  const fresh = []
  const level = normalizeClassification(uploadClassification.value)
  for (const file of files) {
    const row = docs.value.find(doc => doc.filename === file.name.trim())
    if (row) pendingUpdates.value.push({ file, row, level })
    else fresh.push(file)
  }
  if (fresh.length) await sendDocuments(fresh)
}

async function sendDocuments(files) {
  const tasks = files.map(file => uploadSingleFile(file))
  const results = await Promise.allSettled(tasks)
  // Successful uploads already refreshed the catalog. A failed or lost receipt
  // may also have left a new version on the server.
  if (results.some(result => result.status === 'rejected' || !result.value)) await loadDocs()
}

// 🔴 这两枚签名（uploadSingleFile(file) / createUploadItem(file)）钉在
// tests/test_frontend_upload_auth.py:66-68 与 tests/test_frontend_upload_auth.py:99 那三枚字面量上（本单写集之外，一字未动）。
// 密级这一格因此不走「多传一枚参数」，改成建表单那一刻现读选择框 —— 语义等价：JS 单线程，
// uploadFilesParallel 的 map 会把每一发的表单在同一次同步执行里拼完，之后改下拉追不上已拼好的那几份。
async function uploadSingleFile(file) {
  const item = createUploadItem(file)
  uploads.value.unshift(item)
  startProgressTimer(item)
  const form = new FormData()
  form.append('file', file)
  form.append('expected_version', String(expectedVersions.get(file) ?? 0))
  // R313 格一：密级这一枚值【真发出去】。在这一行之前整个面板只有上面那一枚 append，所以后端
  // 永远拿的是 Form(1) 那个默认 —— 上传人从没被问过一句，全库默认 1 级。
  // 不碰选择框时这里发的就是同一枚 1：请求结果与今天相同（FastAPI 今天用 Form 默认补的那一枚也是 1）。
  // 🔴 这里永远不 append department：app/api/v1/chat.py 那段 docstring 写明了理由 —— 检索按
  // 【来问的人】的部门去匹配文档，客户端能挑部门就等于允许往别人的结果里投稿，服务端按 principal 自己定。
  item.classification = normalizeClassification(uploadClassification.value)
  form.append('classification', String(item.classification))
  try {
    const res = await http.post('/upload', form, {
      // Server-side OCR and indexing finish before the upload receipt. Match the API proxy window.
      timeout: 15 * 60 * 1000,
      onUploadProgress: (event) => {
        if (event.total) {
          const uploaded = event.loaded / event.total
          item.progress = Math.max(item.progress, Math.min(70, Math.round(uploaded * 70)))
        }
        if (!event.total || event.loaded >= event.total) {
          item.phase = 'processing'
          item.msg = '正在读取并保存文件…'
        }
      }
    })
    stopProgressTimer(item)
    item.progress = Math.max(item.progress, 70)
    item.status = res.data.status === 'ok' ? 'done' : 'skipped'
    if (item.status === 'done') {
      item.progress = 100
      item.phase = 'done'
    }
    item.msg = uploadMessage(res.data)
    // R338：把回执里那一格 PDF 提取读数搬上屏（形状见 app/api/v1/chat.py:4412）。
    // 🔴 判据⑤：上面 item.status / item.progress / item.msg 那几行一字未动 —— 这一格是【追加】，
    // 不是替换。「上传完成」与「这几页 OCR 没跑成、永远搜不到」两句同时为真，少任何一句都是假话；
    // status 为 skipped 那一支也不因它变成成功：那一支照旧走上面那张 ⏭️ 脸，这里只补读数。
    item.pdf = res.data.pdf_extraction ?? null
    item.pdfLines = pdfExtractionLines(item.pdf)
    const filename = res.data.filename || item.name
    const previous = docs.value.find(row => row.filename === filename)
    if (previous && previous.version !== res.data.version) {
      // Retire the old actions in the same render as the new receipt.
      checkingAccess.value = true
      selectedFiles.value.delete(filename)
    }
    await loadDocs()
    // G01：回执落地才打开轮询窗口，盯的就是刚传的这一批。文件名取回执那一份，不拿本地
    // File.name 顶 —— 服务端会把显示名规范化，两串不是一回事。
    armUploadPoll([res.data.filename || item.name])
    return true
  } catch (err) {
    stopProgressTimer(item)
    const code = normalizeError(err).code
    if (err?.response?.status === 409 && err.response.data?.detail === 'document_version_changed') {
      item.status = 'error'
      item.phase = 'error'
      item.msg = '同名文档已变化，本次未更新。请核对列表中的最新版本后重新选择。'
      return false
    }
    if (code === 'parse_failed' || code === 'index_publish_failed') {
      item.status = 'error'
      item.phase = 'error'
      item.msg = code === 'parse_failed'
        ? '文件已收到，但无法读取内容。请检查文件能否打开，再上传修复后的文件。'
        : '暂时无法把这份资料用于问答，请稍后重新上传。'
      return
    }
    if (!err?.response || err.response.status >= 500) {
      item.status = 'uncertain'
      item.phase = 'uncertain'
      item.msg = '未收到上传结果，请核对列表中的版本和内容，避免重复上传。'
      return
    }
    item.status = 'error'
    item.phase = 'error'
    item.msg = err?.response?.data?.detail === 'storage_unavailable'
      ? '存储服务暂不可用，请稍后再试。如果问题持续，请联系管理员。'
      : errorDetail(err, '上传失败')
  }
}

function onFileInput(e) {
  if (e.target.files.length) uploadFilesParallel([...e.target.files])
  e.target.value = ''
}

/**
 * 密级这一格只有这一枚入口：DOM 交回来的永远是字符串（"3"），越界与垃圾一律走
 * normalizeClassification 那道门退回默认档。所以「屏上显示的那一档」与「表单发出去的那一档」
 * 中间不存在第二条路 —— 也就不会出现界面写着 3 级、请求里其实另有一枚值。
 */
function chooseClassification(value) {
  const normalized = normalizeClassification(value)
  uploadClassification.value = allowedUploadLevels.value.includes(normalized)
    ? normalized
    : allowedUploadLevels.value[0] ?? DEFAULT_UPLOAD_CLASSIFICATION
}

/** 同一枚判据的 data-* 通道：没有读数就留空串，不写 0、也不写 "null" 这种看着像值的字符串。 */
function sizeAttr(row) {
  const source = row && typeof row === 'object' ? row : {}
  const size = sizeNumber(source.size_bytes)
  return size === null ? '' : String(size)
}

/**
 * R338 的 data-* 通道（与上面 sizeAttr 同一条规矩）：给人看的那几行只有中文，裸读数留给测试与诊断；
 * 取不到就留空串 —— 不写 0，也不写 "null" 这种看着像值的字符串。
 */
function pdfCountAttr(cell, key) {
  const value = hasPdfExtraction(cell) ? sizeNumber(cell[key]) : null
  return value === null ? '' : String(value)
}

/** ocr_available / ocr_attempted 是真布尔，原样回带；缺席或非布尔就留空串，不拿 false 冒充「读到了否」。 */
function pdfFlagAttr(cell, key) {
  if (!hasPdfExtraction(cell)) return ''
  const value = cell[key]
  return typeof value === 'boolean' ? String(value) : ''
}

/** 桶名与条数按后端那一枚字面量原样回带（text-layer=9 ocr-degraded=3），不套中文，免得长成第二本账。 */
function pdfSourceAttr(cell) {
  if (!hasPdfExtraction(cell)) return ''
  return pdfSourceCountEntries(cell.source_counts)
    .map(entry => `${entry.word}=${entry.count === null ? '' : entry.count}`)
    .join(' ')
}

function onDrop(e) {
  dragOver.value = false
  if (e.dataTransfer?.files.length) uploadFilesParallel([...e.dataTransfer.files])
}

// 批量删除
const selectedFiles = ref(new Set())
const outsidePage = computed(() => selectedFiles.value.size - pageDocs.value.filter(row => selectedFiles.value.has(row.filename)).length)
const describeSelected = name => ({ id: name, label: name })
const allVisibleSelected = computed(() => pageDocs.value.length > 0 && pageDocs.value.every(row => selectedFiles.value.has(row.filename)))
const selectedNotReady = computed(() => [...selectedFiles.value].some(name => !canUseDocument(docs.value.find(row => row.filename === name) || {})))
watch(docs, rows => {
  const visible = new Set(rows.map(row => row.filename))
  selectedFiles.value = new Set([...selectedFiles.value].filter(name => visible.has(name)))
}, { flush: 'sync' })

function askDocuments(names) {
  emit('ask', { query: documentQuestion('请填写要查询或比较的问题：', names), prepare: true, filename: '', documentFilenames: names })
}
const deleting = ref(false)
// G15：删除确认改成两步内联，不再用浏览器原生弹窗。两个理由都写在判据里：原生弹窗在
// 渲染型测试里根本不出现（那些「删之前必须先确认」的用例等于没验过），而私有化客户机上
// 浏览器策略常把它静默拦掉 —— 拦掉之后那句「要不要删」压根没露过面，一次点击就直接删。
// 这里第一次点击只把目标标成待确认，同一目标第二次点击才发请求；换了目标只会把待确认
// 挪过去，一次错位的点击删不掉没点过的那一行。与产物列表、数据文件删除共用同一枚状态机。
const pendingDelete = ref('')

/** 待确认目标分两个命名空间：单行按文件名、批量按选择集，二者形状不同永不相撞。 */
function rowDeleteKey(filename) {
  return 'row:' + String(filename ?? '')
}

function batchDeleteKey(files) {
  const list = Array.isArray(files) ? files : [...(files || [])]
  return 'batch:' + list.map(String).sort().join('\u0001')
}

// 改选择集就是改「要删哪些」：待确认必须作废，不许拿着上一版的确认去删这一版的选择。
watch(
  () => [...selectedFiles.value].map(String).sort().join('\u0001'),
  () => { pendingDelete.value = '' },
)

/** advanceDelete 三档收口：arm 只记账，execute 才清账放行，idle 什么都不做。 */
function stepDelete(key) {
  const step = advanceDelete(pendingDelete.value, key)
  pendingDelete.value = step === 'arm' ? key : ''
  return step
}

function cancelDelete() {
  pendingDelete.value = ''
}

function toggleSelect(filename) {
  if (selectedFiles.value.has(filename)) {
    selectedFiles.value.delete(filename)
  } else {
    selectedFiles.value.add(filename)
  }
}

function toggleAll() {
  if (allVisibleSelected.value) {
    pageDocs.value.forEach(row => selectedFiles.value.delete(row.filename))
  } else {
    pageDocs.value.forEach(row => selectedFiles.value.add(row.filename))
  }
}

async function deleteDocuments(files) {
  if (!files.length || deleting.value) return
  deleting.value = true
  try {
    const results = await Promise.allSettled(
      files.map(filename => http.delete(`/documents/${encodeURIComponent(filename)}`))
    )
    const failed = results
      .filter(r => r.status === 'rejected')
      .map(r => errorDetail(r.reason, ''))
      .filter(Boolean)
    selectedFiles.value.clear()
    await loadDocs()
    if (failed.length) raiseNotice('部分文档没能删除', `有 ${failed.length} 个文档未能删除：${failed.join('、')}`, false)
  } catch (err) {
    raiseNotice('删除没有完成', errorDetail(err, '删除失败'), false)
  } finally {
    deleting.value = false
  }
}

/** 批量那一枚的待确认：🔴 这里传的是【值】不是 ref，脚本里不解包就永远比不中。 */
function batchDeleteArmed() {
  return isPendingDelete(pendingDelete.value, batchDeleteKey([...selectedFiles.value]))
}

async function requestDeleteSelected() {
  const files = [...selectedFiles.value]
  if (!files.length || deleting.value) return
  if (stepDelete(batchDeleteKey(files)) !== 'execute') return
  await deleteDocuments(files)
}

async function requestDeleteOne(filename) {
  const target = String(filename ?? '')
  if (!target || deleting.value) return
  if (stepDelete(rowDeleteKey(target)) !== 'execute') return
  await deleteDocuments([target])
}

// ==================== 刚上传那一批的有限轮询（R288 G01） ====================
// 窗口只由「上传回执」这个用户动作打开；落定、离开这一屏、或数满 UPLOAD_POLL_MAX_TICKS
// 次就关。不是常驻定时器，也不在挂载期发任何新请求 —— 读的还是现成那一条
// GET /documents/catalog，行级 parse_status 的唯一事实源，本单一个字都没动后端。
const uploadWatch = ref([])
const uploadPollTicks = ref(0)
const uploadPollFault = ref(false)
// 窗口数满仍未落定的那几个名字：它们画「还没等到结果」，既不画「解析中」也不画「读不到」。
const uploadStalled = ref([])
let uploadPollTimer = null

// 本屏自己那发上传还挂着的那些文件：只有这是界面亲眼看见的在途，才允许画「解析中」。
const inflightUploads = computed(() => uploads.value
  .filter(upload => upload.status === 'uploading')
  .map(upload => upload.name))

// 轮询那一发取数失败时，只把「刚上传那一批」点名为读不到：同屏其它行是上一版真读到的，
// 把它们一起涂成读不到同样是假话。
const unreadableUploads = computed(() => (uploadPollFault.value ? uploadWatch.value : []))

function rowFaceKey(row) {
  return retrievalFace(row, inflightUploads.value, unreadableUploads.value, uploadStalled.value)
}

/** 「还没等到结果」这一格配一枚「再读一次」：出口由人点，不由界面在后台无限续。 */
function rowNeedsRecheck(row) {
  return rowFaceKey(row) === 'stalled'
}

function rowFaceText(row) {
  return retrievalFaceLabel(rowFaceKey(row))
}

/**
 * 收掉窗口。带名字收＝数满次数仍未落定，把它们点名为「还没等到结果」；
 * 不带名字收＝读数已落定或人离开这一屏，一张新脸都不留。
 */
function stopUploadPoll(stalledNames) {
  if (uploadPollTimer !== null) {
    clearTimeout(uploadPollTimer)
    uploadPollTimer = null
  }
  const expired = Array.isArray(stalledNames) ? stalledNames.map(String).filter(Boolean) : []
  uploadStalled.value = expired
  uploadWatch.value = []
  uploadPollTicks.value = 0
  uploadPollFault.value = false
}

function armUploadPoll(names) {
  const incoming = (Array.isArray(names) ? names : [names]).map(String).filter(Boolean)
  if (!incoming.length) return
  // 重新盯就是重新等：上一轮的「还没等到结果」必须作废，否则两句话会同时挂在同一行上。
  uploadStalled.value = uploadStalled.value.filter(name => !incoming.includes(name))
  uploadWatch.value = [...new Set([...uploadWatch.value, ...incoming])]
  uploadPollTicks.value = 0
  uploadPollFault.value = false
  scheduleUploadPoll()
}

function scheduleUploadPoll() {
  if (uploadPollTimer !== null) clearTimeout(uploadPollTimer)
  uploadPollTimer = setTimeout(runUploadPollTick, UPLOAD_POLL_INTERVAL_MS)
}

async function runUploadPollTick() {
  uploadPollTimer = null
  const watched = uploadWatch.value
  if (!watched.length) return
  uploadPollTicks.value += 1
  const read = await loadDocs()
  uploadPollFault.value = !read
  const faces = watched.map(filename => {
    const row = docs.value.find(item => item.filename === filename)
    return row === undefined ? 'unreadable' : rowFaceKey(row)
  })
  if (shouldReadUploadAgain(faces, uploadPollTicks.value, UPLOAD_POLL_MAX_TICKS)) {
    scheduleUploadPoll()
    return
  }
  // 收窗口有两种收法：全部落定就安静收；数满次数还没落定的那几个要留一张「还没等到结果」。
  // 少了这一笔，这一屏就是判据①明令禁止的「静默停在解析中」。
  const expired = uploadPollTicks.value >= UPLOAD_POLL_MAX_TICKS
    ? watched.filter((name, at) => isUnsettledFace(faces[at]))
    : []
  stopUploadPoll(expired)
}


function clearUploads() {
  uploads.value = uploads.value.filter(u => u.status === 'uploading')
}

// 挂载期这一发列表是 R49 之前就有的既有行为；本单不在 onMounted 里加任何新的自动请求，
// 上传之后的有限轮询只由「刚上传」那个动作打开（见 armUploadPoll）。
onMounted(loadDocs)
usePageReturn(recheckDocumentAccess)
let reviewingPreview = false
useVisibleAccessReview(() => preview.open && !reviewingPreview && !checkingAccess.value && listState.value === 'ready', async () => {
  reviewingPreview = true
  try { await loadDocs(true) } finally { reviewingPreview = false }
})
onDeactivated(clearUpdates)
onUnmounted(() => {
  clearUpdates()
  catalogRequest++
  resetDocumentPreview()
  uploads.value.forEach(stopProgressTimer)
  stopUploadPoll()
})
// 离开这一屏就关掉窗口：KeepAlive 把面板缓存着，人不在屏上不该继续替它发请求。
onDeactivated(stopUploadPoll)
</script>

<template>
  <div class="doc-panel" data-testid="documents-panel">
    <VersionImpact v-if="pendingUpdate" :key="pendingUpdate.row.filename" kind="document"
      :source="pendingUpdate.row" :incoming="pendingUpdate.file.name" :access="classificationWords(pendingUpdate.level)"
      :busy="checkingUpdate" :disabled="!!versionError" :error="versionError" @cancel="nextUpdate" @confirm="confirmDocument" />
    <!-- 面板标题 -->
    <div class="panel-hd">
      <div class="panel-hd-left">
        <Files :size="19" aria-hidden="true" />
        <strong>文档列表</strong>
        <span class="badge" data-testid="document-list-count">{{ listState === 'ready' ? filteredDocs.length : '—' }}</span>
      </div>

      <UiButton variant="ghost" size="sm" label="刷新" :disabled="listState === 'loading'" @click="loadDocs" />
    </div>

    <!-- 面板级失败提示：可重试，不用原生弹窗 -->
    <UiErrorState
      v-if="notice"
      :title="noticeTitle"
      :description="notice"
      :retryable="false"
      dense
    >
      <template #actions>
        <UiButton v-if="noticeRetry" variant="secondary" size="sm" label="重新加载" data-testid="documents-notice-retry" @click="loadDocs" />
        <UiButton variant="ghost" size="sm" label="关闭" data-testid="documents-notice-close" @click="dismissNotice" />
      </template>
    </UiErrorState>

    <!-- 上传区（紧凑） -->
    <div v-if="canUpload" class="drop-zone" data-testid="document-drop-zone" :class="{ drag: dragOver }"
         @dragover.prevent="dragOver = true"
         @dragleave.prevent="dragOver = false"
         @drop.prevent="onDrop">
      <label class="upload-label" :class="{ 'can-upload': !pendingUpdate && listState === 'ready' }">
        <CloudUpload :size="21" aria-hidden="true" />
        <span v-if="pendingUpdate">请先确认是否更新文件</span>
        <span v-else-if="listState !== 'ready'">{{ listState === 'failed' ? '请先重新加载文档列表' : '正在核对文档列表，稍后可上传…' }}</span>
        <span v-else>上传文档 <small>支持 PDF、DOCX、TXT、Markdown、Excel 和 CSV，可多选</small></span>
        <input ref="uploadInput" :disabled="!!pendingUpdate || listState !== 'ready'" data-testid="document-upload-input" type="file" class="upload-file" multiple accept=".pdf,.docx,.txt,.md,.xlsx,.csv" @change="onFileInput" />
      </label>
    </div>

    <!-- R313 · 格一：上传时终于智能助手密级。用原生 <select>（与 ChatPanel 那两枚选择框同一条规矩：
         键盘 / 读屏 / 输入法行为不重新发明，也不新增色值）。默认档就是后端 Form(1) 的那一枚 1，
         不动它 = 今天的行为。🔴 这一屏只有密级、没有部门：部门由服务端按 principal 判（chat.py 写明理由）。 -->
    <div v-if="canUpload" class="classification-bar" data-testid="document-classification-picker">
      <label class="classification-label" for="document-classification-select">保密级别</label>
      <select
        id="document-classification-select"
        class="classification-picker"
        data-testid="document-classification-select"
        :value="uploadClassification"
        @change="chooseClassification($event.target.value)"
      >
        <option
          v-for="choice in classificationChoices"
          :key="choice.value"
          :value="choice.value"
        >{{ choice.label }}{{ choice.isDefault ? '（默认）' : '' }}</option>
      </select>
      <span class="classification-note" data-testid="document-classification-note">{{ classificationNote }}</span>
    </div>

    <!-- 上传队列 -->
    <TransitionGroup name="queue">
      <div v-for="item in uploads" :key="item.id" :class="['upload-item', item.status]">
        <span v-if="item.status === 'uploading'" class="sr-only" role="status">正在读取文档</span>
        <svg
          v-if="item.status === 'uploading'"
          class="upload-progress-ring"
          aria-hidden="true"
          viewBox="0 0 24 24"
        >
          <circle
            cx="12"
            cy="12"
            r="9"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
            stroke-linecap="round"
            stroke-dasharray="42 14"
          />
        </svg>
        <span v-else>{{ item.status === 'done' ? '✅' : item.status === 'skipped' ? '⏭️' : item.status === 'uncertain' ? '待核对' : '❌' }}</span>
        <div class="up-body">
          <div class="up-line">
            <span class="up-name">{{ item.name }}</span>
            <span class="up-msg">{{ item.status === 'uploading' ? (item.phase === 'processing' ? '正在读取文档…' : '正在上传…') : item.msg }}</span>
            <!-- 这一发【实际带出去的】那一档：界面说的与表单发的是同一枚值，不是选择框现在的样子。 -->
            <span class="up-class" data-testid="upload-item-classification">{{ classificationWords(item.classification) }}</span>
          </div>
          <UiButton v-if="item.status === 'uncertain'" variant="secondary" size="sm" label="刷新文档列表" @click="loadDocs" />
          <PdfExtractionReadout
            v-if="item.pdfLines.length"
            :lines="item.pdfLines"
            data-testid="upload-pdf-readout"
            :data-pdf-page-count="pdfCountAttr(item.pdf, 'page_count')"
            :data-pdf-scanned-pages="pdfCountAttr(item.pdf, 'scanned_pages')"
            :data-pdf-ocr-available="pdfFlagAttr(item.pdf, 'ocr_available')"
            :data-pdf-source-counts="pdfSourceAttr(item.pdf)"
          />
          <div
            v-if="item.status === 'uploading' || item.status === 'done'"
            class="upload-progress-track"
            role="progressbar"
            aria-label="文件上传进度"
            :aria-valuenow="item.progress"
            aria-valuemin="0"
            aria-valuemax="100"
          >
            <div class="upload-progress-bar" :style="{ width: `${item.progress}%` }"></div>
          </div>
          <div v-if="item.status === 'uploading' || item.status === 'done'" class="upload-progress-meta">
            <span>{{ item.phase === 'done' ? '上传完成' : item.phase === 'processing' ? '正在读取文档…' : '正在上传…' }}</span>
            <span>{{ item.progress }}%</span>
          </div>
        </div>
      </div>
    </TransitionGroup>

    <UiButton
      v-if="uploads.some(u => u.status !== 'uploading')"
      class="clear-btn"
      variant="ghost"
      size="sm"
      label="清除已完成"
      data-testid="documents-clear-uploads"
      @click="clearUploads"
    />

    <!-- 搜索 -->
    <div class="search-bar">
      <UiSearchSuggestions v-model="searchQuery" label="搜索文档" placeholder="文件名、上传人、部门或日期"
        :items="documentChoices" :status="listState === 'ready' ? '' : listState === 'loading' ? '正在读取文档…' : '暂时无法读取文档，请重试。'"
        @select="previewChoice" @submit="documentChoices.length === 1 && previewChoice(documentChoices[0])" />
      <span v-if="listState === 'ready' && (searchQuery || listClassification)" class="search-result" data-testid="document-search-count">
        {{ filteredDocs.length }}/{{ docs.length }}
      </span>
    </div>

    <div class="directory-tools">
      <div class="classification-bar">
      <label for="document-list-classification">保密级别</label>
      <select id="document-list-classification" v-model="listClassification" data-testid="document-list-classification" class="classification-picker">
        <option value="">全部密级</option>
        <option v-for="level in UPLOAD_CLASSIFICATION_LEVELS" :key="level" :value="String(level)">{{ classificationWords(level) }}</option>
        <option v-if="docs.some(row => fileClassificationLevel(row) === 4)" value="4">历史资料 · 4 级</option>
        <option value="unknown">未登记密级</option>
      </select>

    </div>

    <!-- 批量操作栏 -->
    <FileDirectoryControls v-if="listState === 'ready' && docs.length" v-model:page="page" v-model:order="order" label="文档"
      :pages="pages" :active="!!(searchQuery || listClassification)" @reset="resetDocumentFilters" />
    </div>
    <div v-if="!checkingAccess && (filteredDocs.length || selectedFiles.size)" class="batch-bar">
      <label v-if="pageDocs.length" class="batch-toggle" @click.prevent="toggleAll">
        <input type="checkbox" :checked="allVisibleSelected" aria-label="选择本页全部文档" />
        <span class="batch-text">
          {{ allVisibleSelected ? '取消本页全选' : '全选本页' }}
        </span>
      </label>
      <span v-if="!selectedFiles.size" class="batch-text">勾选多份文档可以一起提问，换关键词搜索也会保留选择。</span>
      <div v-if="selectedFiles.size" class="batch-actions">
        <span role="status">已选 {{ selectedFiles.size }} 份<template v-if="outsidePage">，其中 {{ outsidePage }} 份不在本页</template></span>
        <UiButton variant="primary" size="sm" data-testid="documents-ask-selected" :disabled="selectedNotReady" @click="askDocuments([...selectedFiles])">基于选中 {{ selectedFiles.size }} 份文件提问</UiButton>
        <UiButton variant="ghost" size="sm" data-testid="documents-clear-selection" @click="selectedFiles.clear()">清空选择</UiButton>
        <details v-if="outsidePage || selectedFiles.size > 5" class="selected-review">
          <summary>查看全部已选文件</summary>
          <RecordFinder v-slot="{ rows }" :items="[...selectedFiles]" :describe="describeSelected"
            label="查找已选文档" placeholder="输入已选文件名" :page-size="6">
            <UiButton variant="ghost" v-for="name in rows" :key="name" class="remove-picked" type="button" @click="toggleSelect(name)">{{ name }} · 移出选择</UiButton>
          </RecordFinder>
        </details>
        <span v-if="selectedNotReady" role="status">部分资料还不能用于问答，请稍等或取消选择这些文件。</span>
        <UiButton
          v-if="isAdmin"
          class="batch-del"
          variant="danger"
          size="sm"
          :loading="deleting"
          :label="deleteButtonLabel({ pending: batchDeleteArmed(), busy: deleting, label: '🗑 删除选中' })"
          data-testid="documents-delete-selected"
          @click="requestDeleteSelected"
        />
        <UiButton
          v-if="batchDeleteArmed()"
          variant="ghost"
          size="sm"
          label="取消"
          data-testid="documents-delete-selected-cancel"
          @click="cancelDelete"
        />
        <!-- 原生弹窗那句「无法恢复」不能因为换成内联确认就丢掉：待确认时把它写在按钮旁边。 -->
        <span
          v-if="batchDeleteArmed()"
          class="batch-note"
          role="status"
          data-testid="documents-delete-warning"
        >将删除全部已选的 {{ selectedFiles.size }} 份文档<template v-if="outsidePage">，包括本页以外的 {{ outsidePage }} 份</template>。删除后无法恢复</span>
      </div>
    </div>

    <!-- 文档列表 -->
    <div ref="documentResults" class="doc-list" data-testid="document-list" role="region" aria-label="文档列表" tabindex="-1">
      <UiLoadingState v-if="listState === 'loading'" title="正在加载文档列表" dense />
      <!-- R313 · 格二：空脸那一句只在【真的一枚都没有】时才许说出口；原文不复述进这枚注释（SSR 会留着注释，复述就把 panel-states 那枚 toContain 喂成假绿）。
           后端在同一个成功体里另挂了 restricted（app/api/v1/chat.py:4235）=「有，但你看不见」，
           那是与「没有」正相反的一句话，两句不许同时站在这块屏上（与 DataPanel 判据 1④ 同一条）。 -->
      <UiEmptyState
        v-if="listState === 'ready' && docs.length === 0 && !restrictedNotice"
        title="暂无文档"
        :description="canUpload ? '上传制度、手册或其他企业文档后，即可在这里查看。' : '需要查阅制度时，请联系部门资料负责人提供文件，或请管理员核对访问权限。'"
        :action-label="canUpload ? '上传文档' : ''"
        @action="uploadInput?.click()"
      />
      <UiEmptyState
        v-else-if="listState === 'ready' && docs.length > 0 && filteredDocs.length === 0"
        title="没有符合当前筛选条件的文档"
        action-label="清除筛选"
        action-variant="secondary"
        dense
        @action="resetDocumentFilters"
      />

      <div v-if="!checkingAccess">
        <div v-for="row in pageDocs" :key="row.filename" data-testid="doc-row"
             :class="['doc-row', { selected: selectedFiles.has(row.filename) }]"
             :data-index-status="indexStatus(row)"
             :data-index-reason="row.index_reason || ''"
             @click="toggleSelect(row.filename)">
          <!-- 选择框（管理员） -->
          <input type="checkbox" class="check-box" :aria-label="'选择文档 ' + row.filename" :checked="selectedFiles.has(row.filename)" @click.stop="toggleSelect(row.filename)" />

          <component :is="/\.(csv|xlsx)$/i.test(row.filename) ? FileSpreadsheet : FileText" class="doc-icon" :size="18" aria-hidden="true" />
          <div class="doc-main">
            <div class="doc-line">
              <span class="doc-name" :title="row.filename">{{ row.filename }}</span>
              <!-- R49②：被排除的那篇要在库里看得见，而且要看得见原因，
                   不许只留一个图标让人猜；也不许拿「这一步上传被跳过」冒充「这篇未索引」。 -->
              <span v-if="isExcluded(row)" class="doc-index-flag" data-testid="doc-index-status"
                    data-index-status="excluded">暂不能用于问答</span>
              <!-- R288 G01：这一格只说读数说过的话。indexed 才有「已可检索」，excluded 走
                   上面那张未索引的脸（这里返回空串，一行不摆两句话），读不到就画读不到。 -->
              <span
                v-if="rowFaceText(row)"
                class="doc-retrieval"
                data-testid="doc-retrieval"
                :data-retrieval-face="rowFaceKey(row)"
              >{{ rowFaceText(row) }}</span>
              <!-- 盯过一整轮仍没结果：给一次「再读一次」的出口，不许让人只能整页刷新。
                   点它只重开同一个窗口，读的还是那一条 GET /documents/catalog。 -->
              <UiButton
                v-if="rowNeedsRecheck(row)"
                class="doc-recheck-btn"
                variant="ghost"
                size="sm"
                label="再读一次"
                data-testid="doc-retrieval-recheck"
                @click.stop="armUploadPoll([row.filename])"
              />
            </div>
            <p v-if="isExcluded(row)" class="doc-index-reason" data-testid="doc-index-reason"
               :data-index-reason="row.index_reason || ''">{{ indexReasonText(row) }}。文件已保留。</p>
            <p v-else-if="rowFaceKey(row) === 'failed'" class="doc-index-reason" data-testid="doc-index-reason">
              文件已保留，但无法读取内容，暂不能用于问答。请检查文件能否打开，再上传修复后的文件。
            </p>
            <!-- R313 · 格三：谁传的 / 多大 / 这一版到哪一步 —— 三句全读这一行已有的字段
                 （public_document_row 的 owner_id、size_bytes、parse_status），不为这一格多发一次请求，
                 也不要求后端加字段。裸值走 data-* 通道给测试与诊断，给人看的那一行只有中文。 -->
            <p class="doc-truth" data-testid="doc-row-truth"
               :data-owner-id="row.owner_id || ''"
               :data-size-bytes="sizeAttr(row)"
               :data-parse-status="row.parse_status || ''">
              {{ [fileDate(row), row.version && '第 ' + row.version + ' 版', row.owner_id && ownerTruth(row), row.size_bytes != null && sizeTruth(row), row.parse_status && stageTruth(row)].filter(Boolean).join(' · ') }}
            </p>
            <p class="doc-truth" data-testid="doc-file-access">{{ fileAccessLabel(row) }}</p>
          </div>
          <div class="doc-actions">
            <UiButton
              v-if="canUseDocument(row)"
              variant="secondary"
              size="sm"
              data-testid="document-ask"
              @click.stop="askDocuments([row.filename])"
            >基于此文件提问</UiButton>
            <UiButton
              class="doc-open-btn"
              variant="secondary"
              size="sm"
              :label="/\.(csv|xlsx)$/i.test(row.filename) ? '查看与下载' : '打开'"
              data-testid="document-open"
              @click.stop="openRow(row, $event)"
            />
            <UiButton
              v-if="!/\.(csv|xlsx)$/i.test(row.filename)"
              class="doc-open-btn"
              variant="secondary"
              size="sm"
              label="下载"
              data-testid="document-download"
              @click.stop="downloadDocument(row.filename, row.version)"
            />
            <UiButton
              v-if="isAdmin && isEnterpriseShared(row)"
              variant="secondary"
              size="sm"
              label="取消企业内共享"
              data-testid="document-unpublish"
              :loading="visibilityBusy === row.filename"
              @click.stop="setDocumentVisibility(row.filename, 'private')"
            />
            <UiButton
              v-else-if="canEnterpriseShare(row)"
              variant="secondary"
              size="sm"
              label="发布到企业内共享"
              data-testid="document-publish"
              :loading="visibilityBusy === row.filename"
              @click.stop="setDocumentVisibility(row.filename, 'enterprise_shared')"
            />

          <!-- 删除按钮（管理员）：第一次点击只把这一行改成确认文案，第二次才发请求 -->
            <UiButton
              v-if="isAdmin"
              class="del-btn"
              variant="danger"
              size="sm"
              title="删除"
              :loading="deleting"
              :label="deleteButtonLabel({ pending: isPendingDelete(pendingDelete, rowDeleteKey(row.filename)), busy: deleting, label: '删除' })"
              data-testid="document-delete-one"
              @click.stop="requestDeleteOne(row.filename)"
            />
            <UiButton
              v-if="isAdmin && isPendingDelete(pendingDelete, rowDeleteKey(row.filename))"
              variant="ghost"
              size="sm"
              label="取消"
              data-testid="document-delete-one-cancel"
              @click.stop="cancelDelete"
            />
          </div>
        </div>
      </div>

      <p v-if="restrictedNotice" class="upload-hint" data-testid="documents-restricted">
        这里仅列出你有权查看的文档。如需查看其他资料，请联系管理员核对权限。
      </p>
    </div>

    <!-- 底栏统计 -->
    <div v-if="listState === 'ready' && docs.length > 0" class="panel-footer">
      <span data-testid="document-filter-summary">显示 {{ filteredDocs.length }} / 当前账号可见 {{ docs.length }} 个文档</span>
      <span v-if="excludedDocs.length" class="footer-excluded" data-testid="document-excluded-count">{{ excludedDocs.length }} 份暂不能用于问答</span>
      <span v-if="isAdmin" class="footer-hint">点击选择 · 批量删除</span>
    </div>

    <DocumentPreviewModal
      :open="preview.open"
      :filename="preview.filename"
      :document-version="preview.version"
      :page-number="preview.pageNumber"
      :text-location-notice="preview.textLocationNotice"
      :kind="preview.kind"
      :columns="preview.table?.columns"
      :rows="preview.table?.rows"
      :preserve-cell-text="!!preview.table"
      :row-scope="preview.rowScope"
      :table-notice="preview.table ? preview.textLocationNotice : ''"
      :text="preview.text"
      :blob-url="preview.blobUrl"
      :loading="preview.loading || checkingAccess"
      :error="preview.error"
      :truncated="preview.truncated"
      @close="closeDocumentPreview"
      @download="downloadDocument(preview.filename, preview.version)"
    >
      <template #quality>
        <PdfExtractionReadout
          v-if="preview.kind === 'pdf'"
          variant="preview"
          :label="pdfPreviewQualityLabel(preview.parseQuality)"
          :lines="pdfExtractionLines(preview.parseQuality?.pdf_extraction, { historical: true })"
          data-testid="preview-pdf-quality"
        />
      </template>
    </DocumentPreviewModal>
  </div>
</template>

<style scoped>
.doc-panel {
  flex: 1; display: flex; flex-direction: column; overflow: hidden;
  padding: 0 14px 10px; user-select: none;
}

/* ===== 面板标题 ===== */
.panel-hd {
  display: flex; align-items: center; justify-content: space-between;
  padding: 14px 0 10px; border-bottom: 1px solid color-mix(in srgb, var(--legacy-void) 5%, transparent);
  font-size: 14px; gap: 8px;
}
.panel-hd-left { display: flex; align-items: center; gap: 6px; }
.badge { color: var(--legacy-ink-mid); font-size: 11px; font-weight: 600; padding: 1px 8px; border-radius: 10px; }

/* 管理员开关 */
.admin-toggle { display: flex; align-items: center; gap: 6px; cursor: pointer; font-size: 11px; }
.admin-label { font-size: 13px; }
.admin-toggle input { display: none; }
.toggle-slider { width: 32px; height: 18px; border-radius: 10px; background: var(--legacy-line); position: relative; transition: all 0.2s; }
.toggle-slider::after { content: ''; position: absolute; top: 2px; left: 2px; width: 14px; height: 14px; border-radius: 50%; background: var(--legacy-paper); transition: all 0.2s; box-shadow: 0 1px 3px color-mix(in srgb, var(--legacy-void) 15%, transparent); }
.admin-toggle input:checked + .toggle-slider { background: var(--legacy-ep-danger); }
.admin-toggle input:checked + .toggle-slider::after { left: 16px; }

/* ===== 搜索栏 ===== */
.search-bar {
  display: grid; gap: 6px; min-width: 0;
  margin: 10px 0;
}
.search-result { font-size: 13px; color: var(--ink-soft); }

/* ===== 上传区 ===== */
.drop-zone {
  border: 1.5px dashed var(--legacy-line); border-radius: 8px;
 transition: all 0.2s; margin-bottom: 8px;
}
.drop-zone.drag { border-color: var(--legacy-ep-primary); }
.upload-label {
  display: flex; align-items: center; justify-content: center; gap: 8px;
  padding: 10px; cursor: pointer; font-size: 12px; color: var(--legacy-ink-mid);
}
.upload-file { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
.upload-label:focus-within { outline: 2px solid var(--accent); border-radius: 8px; }

/* ===== 上传队列 ===== */
.upload-item {
  display: flex; align-items: center; gap: 6px; padding: 6px 10px; margin-bottom: 4px;
  border-radius: 6px; font-size: 11px; background: var(--legacy-paper); border: 1px solid var(--legacy-line-pale);
}
.upload-item.done { background: color-mix(in srgb, var(--legacy-ep-success) 4%, transparent); border-color: var(--legacy-ep-success-line); }
.upload-item.error { background: color-mix(in srgb, var(--legacy-ep-danger) 4%, transparent); border-color: var(--legacy-ep-danger-line); }
.up-body { flex: 1; min-width: 0; }
.up-line { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 8px; min-width: 0; }
.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}
.upload-progress-ring {
  width: 14px;
  height: 14px;
  flex-shrink: 0;
  color: var(--legacy-ep-primary);
  animation: upload-progress-spin 0.85s linear infinite;
  transform-origin: 50% 50%;
}
.upload-progress-track {
  height: 4px;
  margin-top: 5px;
  overflow: hidden;
  border-radius: 999px;
  background: var(--legacy-fill-mist);
}
.upload-progress-bar {
  height: 100%;
  min-width: 2px;
  border-radius: inherit;
  background: linear-gradient(90deg, var(--legacy-ep-primary), var(--legacy-ep-success));
  transition: width 0.2s ease;
}
.upload-progress-meta {
  display: flex;
  justify-content: space-between;
  margin-top: 3px;
  color: var(--legacy-ink-soft);
  font-size: 10px;
}
.up-name { flex: 1 1 15rem; min-width: 0; overflow-wrap: anywhere; font-weight: 500; }
.up-msg { color: var(--legacy-ep-success); min-width: 0; overflow-wrap: anywhere; }
.upload-item.skipped .up-msg, .upload-item.uncertain .up-msg { color: var(--text); }
@media (max-width: 600px) {
  .up-name, .up-msg { flex-basis: 100%; }
  .upload-item { align-items: flex-start; }
}
.upload-item.error .up-msg { color: var(--legacy-ep-danger); }
.clear-btn {
  display: block; width: 100%; padding: 4px; border: none; background: none;
  color: var(--legacy-ink-soft); cursor: pointer; font-size: 11px; font-family: inherit;
  border-radius: 4px; margin-bottom: 4px;
}
.clear-btn:hover { color: var(--legacy-ink-mid); background: var(--legacy-fill); }

/* ===== 批量操作栏 ===== */
.batch-bar {
  display: flex; align-items: center; justify-content: space-between;
  padding: 6px 8px; margin-bottom: 4px;
  background: color-mix(in srgb, var(--legacy-ep-danger) 4%, transparent); border-radius: 6px;
}
.batch-toggle { display: flex; align-items: center; gap: 6px; cursor: pointer; font-size: 12px; color: var(--legacy-ink-mid); }
.batch-toggle input { cursor: pointer; }
.batch-text { user-select: none; }
.batch-del {
  padding: 4px 12px; border: 1px solid var(--legacy-ep-danger-line); border-radius: 4px;
  background: var(--legacy-paper); color: var(--legacy-ep-danger); cursor: pointer; font-size: 12px;
  font-family: inherit; transition: all 0.15s;
}
.batch-del:hover { background: var(--legacy-ep-danger); color: var(--legacy-paper); }

/* ===== 文档列表 ===== */
.doc-list { flex: 1; overflow-y: auto; }
.doc-list::-webkit-scrollbar { width: 3px; }
.doc-list::-webkit-scrollbar-thumb { background: var(--legacy-line); border-radius: 3px; }

/* ===== 文档行 ===== */
.doc-row {
  display: flex; align-items: center; gap: 8px;
  padding: 7px 8px; margin-bottom: 2px;
  border-radius: 6px; font-size: 12px;
  transition: all 0.15s; cursor: pointer;
  border: 1px solid transparent;
}
.doc-row:hover { background: color-mix(in srgb, var(--legacy-ep-primary) 3%, transparent); }
.doc-row:has([data-testid="document-open"]:focus) { outline: 2px solid var(--accent); outline-offset: -2px; }
.doc-row.selected { background: color-mix(in srgb, var(--legacy-ep-primary) 6%, transparent); border-color: color-mix(in srgb, var(--legacy-ep-primary) 15%, transparent); }

.check-box { font-size: 14px; flex-shrink: 0; color: var(--legacy-ink-soft); }
.doc-row.selected .check-box { color: var(--legacy-ep-primary); }

.doc-icon, .panel-hd-left svg { flex: none; color: var(--accent); }
.doc-name { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--legacy-ink-strong); }
.doc-actions { display: flex; align-items: center; gap: 6px; flex-shrink: 0; }
.doc-open-btn {
  border: 1px solid var(--legacy-line);
  background: var(--legacy-paper);
  color: var(--legacy-ink-mid);
  border-radius: 6px;
  padding: 3px 8px;
  font-size: 11px;
  cursor: pointer;
}

.del-btn {
  background: none; border: none; color: var(--legacy-ink-faint); cursor: pointer;
  padding: 3px 6px; border-radius: 4px; font-size: 12px; flex-shrink: 0;
  opacity: 0; transition: all 0.15s;
}
.doc-row:hover .del-btn { opacity: 1; }
.del-btn:hover { color: var(--legacy-ep-danger); background: color-mix(in srgb, var(--legacy-ep-danger) 8%, transparent); }

@media (max-width: 480px) {
  .doc-row { flex-wrap: wrap; align-items: flex-start; }
  .doc-main { flex: 1 1 calc(100% - 52px); }
  .doc-actions { width: 100%; justify-content: flex-end; flex-wrap: wrap; padding-left: 28px; }
}

/* ===== 底栏 ===== */
.panel-footer {
  display: flex; justify-content: space-between; padding: 8px 0 0;
  border-top: 1px solid color-mix(in srgb, var(--legacy-void) 4%, transparent); font-size: 11px; color: var(--legacy-ink-faint); flex-shrink: 0;
}
.footer-hint { color: var(--legacy-ep-danger); }

/* ===== 动画 ===== */
.queue-enter-active { transition: all 0.2s ease; }
.queue-leave-active { transition: all 0.15s ease; }
.queue-enter-from { opacity: 0; transform: translateY(-6px); }
.queue-leave-to { opacity: 0; }

@keyframes upload-progress-spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}

.doc-panel {
  color: var(--text);
  padding: 0 18px 18px;
}

.panel-hd {
  border-bottom-color: var(--line);
  color: var(--text);
}

.badge,
.search-bar,
.upload-item,
.doc-row,
.batch-bar {
  background: color-mix(in srgb, var(--legacy-paper) 3.5%, transparent);
  border-color: var(--line);
}

.badge {
  color: var(--cyan);
  background: color-mix(in srgb, var(--legacy-aqua-bright) 10%, transparent);
}

.search-bar {
  box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--legacy-paper) 2%, transparent);
}

.search-input,
.doc-name,
.up-name,
.panel-hd strong {
  color: var(--text);
}

.search-input::placeholder,
.search-result,
.upload-hint,
.footer-hint,
.up-msg,
.panel-footer {
  color: var(--muted);
}

.drop-zone {
  border-color: color-mix(in srgb, var(--legacy-aqua-bright) 28%, transparent);
  background: color-mix(in srgb, var(--legacy-aqua-bright) 3.5%, transparent);
}

.drop-zone.drag {
  border-color: var(--cyan);
  background: color-mix(in srgb, var(--legacy-aqua-bright) 10%, transparent);
}

.upload-label {
  color: var(--ink-soft);
  min-height: 48px;
  cursor: default;
}
.upload-label.can-upload { color: var(--accent); cursor: pointer; font-size: 14px; font-weight: 600; }
.upload-label.can-upload small { color: var(--text-2); font-weight: 400; }
@media (max-width: 620px) {
  .upload-label svg { flex: none; }
  .app-root .doc-panel .upload-label small { display: block; margin: 3px 0 0; line-height: 1.5; }
}

.doc-row:hover,
.doc-row.selected {
  background: color-mix(in srgb, var(--legacy-periwinkle-strong) 10%, transparent);
  border-color: color-mix(in srgb, var(--legacy-periwinkle-strong) 28%, transparent);
}

.doc-open-btn,
.del-btn,
.batch-del,
.clear-btn {
  border-color: var(--line-strong);
  background: color-mix(in srgb, var(--legacy-paper) 4%, transparent);
  color: var(--ink-soft);
}

.doc-open-btn:hover {
  border-color: var(--blue);
  color: var(--legacy-periwinkle-pale);
  background: color-mix(in srgb, var(--legacy-periwinkle-strong) 12%, transparent);
}

.del-btn:hover,
.batch-del:hover {
  border-color: var(--red);
  color: var(--legacy-coral-soft);
  background: color-mix(in srgb, var(--red) 12%, transparent);
}

.panel-footer {
  border-top-color: var(--line);
}

/* ===== 未索引这张脸（R49②） =====
   色值只引 theme.css 里已有的 token，本单不新增、不改值（预算 148 枚告警已顶满）。 */
.doc-main {
  flex: 1; min-width: 0;
}
.doc-line {
  display: flex; align-items: center; gap: 6px; min-width: 0;
}
.doc-index-flag {
  flex-shrink: 0;
  padding: 1px 6px;
  border: 1px solid color-mix(in srgb, var(--amber) 34%, transparent);
  border-radius: 999px;
  background: color-mix(in srgb, var(--amber) 12%, transparent);
  color: var(--amber);
  font-size: 11px;
}
.doc-index-reason {
  margin: 2px 0 0;
  color: var(--muted);
  font-size: 11px;
  line-height: 1.5;
}
.footer-excluded {
  color: var(--amber);
}

/* ===== 检索状态那一格（R288 G01） =====
   色值只借 theme.css 已有的 token，并且刻意绕开 --red / --blue 那两枚名字会撞 stylelint
   关键字正则的：本仓 lint:colors 预算钉死在 148 枚告警，多一枚就是违约（判据①）。
   也不写 background：r151 那条浅色板棘轮只准降，这一格不该给它添数。 */
.doc-retrieval {
  flex-shrink: 0;
  padding: 1px 6px;
  border: 1px solid color-mix(in srgb, var(--muted) 34%, transparent);
  border-radius: 999px;
  color: var(--muted);
  font-size: 11px;
}

.doc-retrieval[data-retrieval-face="retrievable"] {
  border-color: color-mix(in srgb, var(--cyan) 34%, transparent);
  color: var(--cyan);
}

.doc-retrieval[data-retrieval-face="parsing"] {
  border-color: color-mix(in srgb, var(--amber) 34%, transparent);
  color: var(--amber);
}

.doc-retrieval[data-retrieval-face="failed"] {
  border-color: color-mix(in srgb, var(--legacy-ep-danger) 34%, transparent);
  color: var(--legacy-ep-danger);
}

/* 数满窗口仍没落定：还是琥珀色（还没好），但换成虚线边，和「解析中」不是一张脸。 */
.doc-retrieval[data-retrieval-face="stalled"] {
  border-style: dashed;
  border-color: color-mix(in srgb, var(--amber) 34%, transparent);
  color: var(--amber);
}

/* 「再读一次」贴着那一格，尺寸收进行内，不新造控件高度档，也不引新色值。 */
.doc-recheck-btn {
  min-height: 20px;
  padding: 0 6px;
  font-size: 11px;
}

/* 待确认那一档：取消与「无法恢复」并排，句子不给按钮文案让位。 */
.batch-bar, .batch-actions { flex-wrap:wrap; align-items:flex-start; min-width:0; gap:8px; font-size:14px }
.batch-actions { display: flex; flex:1 1 480px; align-items: center; }
.batch-actions .selected-review { order:2; max-width:100%; }
.batch-toggle { min-height:36px; }
.doc-panel .classification-bar { font-size:13px }
.directory-tools { display:flex; align-items:center; gap:8px 14px; flex-wrap:wrap; margin-bottom:10px }
.directory-tools .classification-bar, .directory-tools :deep(.file-controls) { margin:0 }
.directory-tools :deep(.file-controls) { flex:1 1 auto }
.directory-tools .classification-bar { min-height:40px }
@media (max-width:600px) {
  .directory-tools { align-items:start; gap:8px }
  .directory-tools .classification-bar label { position:absolute; width:1px; height:1px; overflow:hidden; clip-path:inset(50%) }
  .directory-tools :deep(.file-controls) { display:contents }
  .directory-tools :deep(.pager) { gap:6px }
  .directory-tools :deep(.reset) { padding:0 4px }
  .batch-actions .selected-review { flex-basis:100% }
}
.batch-note { color: var(--legacy-ep-danger); font-size: 11px; }

/* ===== 上传密级这一格（R313 格一） =====
   色值只引 theme.css 里已有的 token（--muted / --surface-2 / --line-strong），本单不新增、
   不改值：lint:colors 的 148 枚告警已顶满，多一枚就是违约（判据①）。
   控件形状照 ChatPanel 里那枚档位选择器（原生 select 已有先例，不新造一档控件高度）。
   措辞改口的理由（R350，2026-09-27）：这一格与档位语义毫无关系，只是抄形状；而
   tests/test_r32_lane_contract.py:659 拿 \blane\b 全仓扫「提档位的发货源件」，必须逐名
   等于 R141 那份名单——一句无关注释里的 CSS 类名把它顶红了（本格第四枚门红）。正解是改
   这句无关注释，不是往名单里加一件根本不发货的源件（那才是真放宽）。 */
.classification-bar {
  display: flex; align-items: center; gap: 6px; flex-wrap: wrap;
  margin: 0 0 8px; font-size: 11px;
}
.selected-review { width:100%; overflow-wrap:anywhere }
.selected-review summary { cursor:pointer; color:var(--accent); padding:8px 0 }
.selected-review .remove-picked { white-space:normal; max-width:100%; cursor:pointer; color:var(--ink); display:block; background:transparent; border:none; min-height:42px; text-align:left; font:inherit; overflow-wrap:anywhere }
.classification-label { color: var(--muted); }
.classification-picker {
  font-family: inherit;
  font-size: var(--t-xs);
  color: var(--muted);
  background: var(--surface-2);
  border: 1px solid var(--line-strong);
  border-radius: var(--r-sm);
  padding: var(--s-1) 6px;
}
.classification-note { color: var(--muted); }

/* ===== 行内真值那一行（R313 格三） =====
   与 .doc-index-reason 同档（同色同字号），这一格是补白不是主角，不写 background：
   浅色卡片棘轮（r151 的 LIGHT_BG_SITES=18）只准降，本单一枚都不给它添数。 */
.doc-truth {
  margin: 2px 0 0;
  color: var(--muted);
  font-size: 11px;
  line-height: 1.5;
}
.up-class { flex-shrink: 0; font-size: 11px; }
</style>
