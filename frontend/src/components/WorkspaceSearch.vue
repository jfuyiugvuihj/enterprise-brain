<script setup>
import { computed, nextTick, onDeactivated, onUnmounted, ref, shallowRef, watch } from 'vue'
import { Search, FileText, Table2, MessagesSquare, ChartColumn, BriefcaseBusiness, X } from 'lucide-vue-next'
import { UiButton, UiDialog } from './ui'
import { usePageReturn } from '../composables/usePageReturn'
import { useVisibleAccessReview } from '../composables/useVisibleAccessReview'
import { catalogs, lookup, projectIn, projectTables, readCatalog } from '../lib/workspaceSearch'

const props = defineProps({ browse: Boolean, disabled: Boolean, seed: String, canAnalyze: Boolean })
const emit = defineEmits(['select'])
const icons = { 文档: FileText, 数据表: Table2, 对话: MessagesSquare, 报告: ChartColumn, 业务记录: BriefcaseBusiness }
const open = ref(false), field = ref(null), text = ref(''), tab = ref('全部')
const catalog = shallowRef({}), matches = shallowRef([]), selected = shallowRef(null)
const pending = ref([]), failed = ref([]), more = ref({}), checking = ref(false), notice = ref('')
const scanning = ref(false), incomplete = ref(false), resume = ref(null), limit = ref(10)
const kinds = computed(() => Object.keys(catalogs).filter(k => k !== '数据表' || props.canAnalyze || props.browse))
const keyword = computed(() => text.value.trim())
const code = computed(() => keyword.value && projectIn(keyword.value) === keyword.value ? keyword.value : '')
const rows = computed(() => keyword.value ? lookup(catalog.value, keyword.value, matches.value) : [])
const visible = computed(() => {
  if (tab.value !== '全部') return rows.value.filter(row => tab.value === row.kind)
  const first = [], rest = [], seen = new Set()
  for (const item of rows.value) {
    if (seen.has(item.kind) && item.href === selected.value?.href) {
      const index = first.findIndex(row => row.kind === item.kind)
      rest.push(first[index])
      first[index] = item
    } else if (seen.has(item.kind)) rest.push(item)
    else { first.push(item); seen.add(item.kind) }
  }
  return [...first, ...rest]
})
const busy = computed(() => pending.value.length > 0 || scanning.value)
const relevant = kind => tab.value === '全部' || tab.value === kind
const includeTables = computed(() => relevant('数据表') || tab.value === '报告')
const unavailable = computed(() => kinds.value.filter(k => relevant(k) && failed.value.includes(k)))
const missingTables = computed(() => includeTables.value && incomplete.value)
const needsRetry = computed(() => unavailable.value.length > 0 || missingTables.value)
const allUnavailable = computed(() => tab.value === '全部'
  ? unavailable.value.length === kinds.value.length && !Object.values(catalog.value).some(list => list.length)
  : unavailable.value.includes(tab.value) && !catalog.value[tab.value]?.length)
const partial = computed(() => needsRetry.value || resume.value != null
  || kinds.value.some(kind => relevant(kind) && more.value[kind] != null))
const staged = ref(false)
const candidate = computed(() => {
  if (props.browse || !keyword.value || !relevant('数据表') || scanning.value || incomplete.value
    || pending.value.includes('数据表') || resume.value != null || failed.value.includes('数据表')) return null
  const tables = rows.value.filter(r => r.kind === '数据表')
  return tables.length === 1 && (code.value || tables[0].title.toLowerCase() === keyword.value.toLowerCase()) ? tables[0] : null
})
watch(candidate, item => {
  if (!item || !open.value || !staged.value || selected.value) return
  selected.value = item
  staged.value = false
  notice.value = ''
})
function toggle(row) {
  staged.value = false
  selected.value = selected.value?.href === row?.href ? null : row
  notice.value = ''
}
let batch, scan, timer

function resetScan() {
  clearTimeout(timer)
  scan?.abort()
  matches.value = []
  scanning.value = incomplete.value = false
  resume.value = null
}
function stop() {
  batch?.abort()
  resetScan()
  catalog.value = {}
  selected.value = null
  pending.value = []
  more.value = {}
  failed.value = []
  checking.value = false
}
async function load(kind, signal, offset = 0) {
  failed.value = failed.value.filter(k => k !== kind)
  try {
    const result = await readCatalog(kind, signal, offset)
    if (signal.aborted) return
    catalog.value = { ...catalog.value, [kind]: [...(catalog.value[kind] || []), ...result.rows] }
    more.value[kind] = result.next
  } catch (error) {
    if (signal.aborted) return
    if ([403, 404].includes(error.response?.status)) {
      delete more.value[kind]
      catalog.value = { ...catalog.value, [kind]: [] }
      if (selected.value?.kind === kind) selected.value = null
    } else if (!failed.value.includes(kind)) failed.value.push(kind)
  } finally {
    if (!signal.aborted) pending.value = pending.value.filter(k => k !== kind)
  }
}
function loadCatalogs(kindsToRead, signal, previous = null) {
  // Mark queued categories busy up front so automatic table selection waits
  // for its own catalog. Limit simultaneous reads when opening the dialog.
  const queue = [...kindsToRead]
  const original = keyword.value
  pending.value.push(...queue)
  async function readNext() {
    while (!signal.aborted && queue.length) {
      const kind = queue.shift()
      await load(kind, signal, more.value[kind] ?? 0)
      if (signal.aborted || keyword.value !== original || kind !== previous?.kind || checking.value) continue
      if (stillCurrent(previous, catalog.value[kind])) selected.value ||= previous
      else if (!failed.value.includes(kind)) notice.value = '原资料已变更或暂时无法查看，请重新选择。'
    }
  }
  void readNext()
  void readNext()
}
function retryMissing() {
  if (!batch || busy.value || checking.value) return
  notice.value = ''
  staged.value = false
  loadCatalogs(unavailable.value, batch.signal)
  if (missingTables.value) schedule()
}
async function searchTables(offset = 0) {
  scan = new AbortController()
  const { signal } = scan
  scanning.value = true
  try {
    const result = await projectTables(code.value, offset, signal)
    if (signal.aborted) return
    matches.value = [...matches.value, ...result.matches]
    incomplete.value ||= result.incomplete
    resume.value = result.next_offset
  } catch {
    if (!signal.aborted) incomplete.value = true
  } finally {
    if (!signal.aborted) scanning.value = false
  }
}
function schedule() {
  resetScan()
  if (!open.value || !code.value || !kinds.value.includes('数据表') || !includeTables.value) return
  scanning.value = true
  timer = setTimeout(() => searchTables(), 350)
}
function refresh(returning = false) {
  const previous = selected.value
  stop()
  batch = new AbortController()
  const { signal } = batch
  notice.value = ''
  if (returning) staged.value = false
  loadCatalogs(kinds.value, signal, previous)
  schedule()
}
function stillCurrent(item, list) {
  return list?.some(row => row.filename === item.title && (item.kind === '文档'
    ? row.index_status === 'indexed' && row.version === item.version : row.version_id === item.version))
}
async function apply() {
  if (!selected.value || props.disabled || checking.value) return
  const item = selected.value, { signal } = batch
  checking.value = true
  try {
    const { rows: latest } = await readCatalog(item.kind, signal)
    if (signal.aborted || props.disabled || item !== selected.value) return
    if (!stillCurrent(item, latest)) {
      selected.value = null
      refresh(true)
      notice.value = '资料已变更或不再可见，请重新选择。'
      return
    }
    emit('select', item)
    open.value = false
  } catch {
    if (!signal.aborted && selected.value === item) {
      if (!relevant(item.kind)) tab.value = item.kind
      invalidateCatalog(item.kind)
    }
  } finally {
    if (!signal.aborted) checking.value = false
  }
}
function invalidateCatalog(kind) {
  catalog.value = { ...catalog.value, [kind]: [] }
  delete more.value[kind]
  staged.value = false
  if (!failed.value.includes(kind)) failed.value.push(kind)
  if (selected.value?.kind === kind) selected.value = null
}
function loadMore(kind) {
  if (batch && !pending.value.includes(kind)) loadCatalogs([kind], batch.signal)
}
function start(seed = '') {
  staged.value = true
  text.value = seed
  tab.value = '全部'
  open.value = true
  refresh()
  nextTick(() => nextTick(() => field.value?.focus()))
}
watch(open, (value, _, cleanup) => {
  if (!value) return stop()
  const viewport = window.visualViewport
  if (!viewport) return
  const resize = () => {
    const panel = field.value?.closest('.ui-dialog')
    panel?.style.setProperty('--finder-height', viewport.height + 'px')
    panel?.style.setProperty('--finder-top', viewport.offsetTop + 'px')
  }
  nextTick(resize)
  viewport.addEventListener('resize', resize)
  viewport.addEventListener('scroll', resize)
  cleanup(() => {
    viewport.removeEventListener('resize', resize)
    viewport.removeEventListener('scroll', resize)
  })
})
watch([keyword, tab], () => { limit.value = 10 })
watch(keyword, () => {
  if (!open.value) return
  selected.value = null
  notice.value = ''
  staged.value = true
}, { flush: 'sync' })
watch([code, includeTables], schedule, { flush: 'sync' })
usePageReturn(() => { if (open.value) refresh(true) })
let reviewing = false
useVisibleAccessReview(() => open.value && keyword.value && !busy.value && !checking.value && !reviewing, async () => {
  const { signal } = batch
  reviewing = true
  try {
    await Promise.all(['文档', '数据表'].filter(kind => catalog.value[kind] && !failed.value.includes(kind)).map(async kind => {
      try {
        const { rows: latest } = await readCatalog(kind, signal)
        if (signal.aborted) return
        if (selected.value?.kind === kind && !stillCurrent(selected.value, latest)) {
          selected.value = null
          staged.value = false
          notice.value = '原资料已变更或不再可见，请重新选择。'
        }
        catalog.value = { ...catalog.value, [kind]: latest }
      } catch {
        if (signal.aborted) return
        invalidateCatalog(kind)
      }
    }))
  } finally {
    reviewing = false
  }
})
onDeactivated(() => { open.value = false })
onUnmounted(stop)
defineExpose({ start })
</script>

<template>
  <UiButton variant="secondary" size="sm" data-testid="workspace-search" @click="start(seed)">
    <Search :size="17" aria-hidden="true" />{{ browse ? '查找资料与记录' : '查找资料' }}
  </UiButton>
  <UiDialog v-model="open" size="lg" title="查找资料与记录" layout="finder">
    <template #icon><Search :size="23" aria-hidden="true" /></template>
    <div class="finder">
      <div class="query">
        <Search :size="19" aria-hidden="true" />
        <input ref="field" v-model="text" @keydown.esc.stop="!$event.isComposing && (open = false)" aria-label="查找资料与记录" placeholder="输入项目编号、文件名或关键词" maxlength="120" />
        <UiButton custom-layout v-if="text" type="button" aria-label="清空搜索" @click="text = ''; field.focus()"><X :size="18" /></UiButton>
      </div>
      <nav aria-label="搜索分类">
        <UiButton custom-layout v-for="kind in ['全部', ...kinds]" :key="kind" type="button" :aria-pressed="tab === kind" @click="tab = kind">{{ kind }}</UiButton>
      </nav>
      <p v-if="notice" role="alert">{{ notice }}</p>
      <div v-if="needsRetry" class="retry" role="alert">
        <span>{{ allUnavailable ? '暂时读不到资料，请检查网络后重试。' : [...unavailable, ...(missingTables ? ['部分表格'] : [])].join('、') + '暂时读不到，其他结果仍可查看。' }}</span>
        <UiButton size="sm" variant="secondary" :disabled="busy || checking" @click="retryMissing">重新加载</UiButton>
      </div>
      <p v-if="!keyword" class="empty">按名称查文档、数据表、对话和报告，也能查自己的费用说明。<br />输入完整项目编号，例如 CC-304，还能查表内记录。</p>
      <template v-else>
        <div role="status">
          <p v-if="busy">{{ scanning ? '正在核对表内项目编号…' : '正在查找…' }}</p>
          <p v-if="code && !browse && relevant('数据表') && !busy && !partial && visible.length && !rows.some(r => r.kind === '数据表')" class="hint">没有找到包含这个项目编号的数据表。请核对编号，或请同事共享对应明细表。</p>
          <p v-else-if="!visible.length && !busy && !needsRetry" class="empty">{{ partial ? '已查范围内暂无匹配' : '没有找到相关' + (tab === '全部' ? '资料与记录' : tab) }}<br />{{ tab === '数据表' ? '请核对表名、项目编号或请同事共享对应明细表。' : '试试缩短名称或核对项目编号。' }}</p>
          <p v-else-if="!selected && code && !browse && relevant('数据表') && rows.filter(r => r.kind === '数据表').length > 1" class="hint">有多张表涉及这个项目，请查看后选一张。</p>
        </div>
        <div class="results" :key="tab + keyword">
          <article v-for="row in visible.slice(0, limit)" :key="row.href" :class="{ chosen: selected?.href === row.href }">
            <span :data-kind="row.kind"><component :is="icons[row.kind]" :size="22" /><span class="type-name">{{ row.kind }}</span></span>
            <div><strong>{{ row.title }}</strong><small>{{ [row.meta, row.why].filter(Boolean).join(' · ') }}</small></div>
            <div class="links">
              <a :href="row.href" target="_blank" rel="noopener" :aria-label="'在新标签页打开' + row.title">在新页{{ row.usable ? '查看' : '打开' }}</a>
              <UiButton custom-layout v-if="row.usable && !browse" type="button" :disabled="disabled || checking" :aria-pressed="selected?.href === row.href"
                @click="toggle(row)">{{ selected?.href === row.href ? '撤销' : '选用' }}</UiButton>
            </div>
          </article>
          <UiButton custom-layout v-if="visible.length > limit" type="button" @click="limit += 10">显示更多结果</UiButton>
          <UiButton custom-layout v-if="resume != null" type="button" :disabled="scanning" @click="searchTables(resume)">继续查其余数据表</UiButton>
          <template v-for="kind in kinds" :key="kind">
            <UiButton custom-layout v-if="more[kind] != null && relevant(kind) && !failed.includes(kind)" type="button" :disabled="pending.includes(kind)" @click="loadMore(kind)">继续查{{ kind }}</UiButton>
          </template>
        </div>
      </template>
    </div>
    <template #footer="{ close }">
      <div class="finder foot">
        <div v-if="selected" class="hint"><span :title="selected.title">{{ candidate?.href === selected.href ? '仅匹配这张表，请核对' : '已选' }} {{ selected.title }}</span> <UiButton custom-layout type="button" :disabled="checking" @click="toggle(null)">取消选择</UiButton></div>
        <UiButton variant="secondary" @click="close">{{ browse ? '关闭' : '返回提问' }}</UiButton>
        <UiButton v-if="!browse" variant="primary" :disabled="!selected || disabled || checking" @click="apply">{{ checking ? '正在核对…' : '使用所选资料' }}</UiButton>
      </div>
    </template>
  </UiDialog>
</template>

<style scoped>
.finder { color:var(--text-1); font-size:15px; line-height:1.55; overflow-wrap:anywhere; }
.type-name { position:absolute; width:1px; height:1px; overflow:hidden; clip-path:inset(50%); }
:where(.finder) button:where(.ui-button-custom),.links a { cursor:pointer; font:inherit; font-weight:600; border:none; color:var(--accent,#225be3); background:transparent; min-height:40px; padding:0 10px; }
.finder button.ui-button-custom:disabled { opacity:.55; cursor:default; }
.query,.links,.query button,.links a,article>span,.foot { display:flex; align-items:center; gap:8px; }
.query { padding:0 4px 0 14px; border:1px solid #c4d3eb; border-radius:10px; color:#536784; }
.query:focus-within { border-color:#2359e6; box-shadow:0 0 0 3px #2462e214; }
.query input { border:none; background:none; font:inherit; font-size:16px; color:inherit; padding:0; box-shadow:none; outline:none; min-height:46px; flex:1; min-width:0; }
nav { display:flex; flex-wrap:wrap; gap:12px; margin-top:8px; border-bottom:1px solid #dae4f5; }
nav button { color:var(--text-2); border-bottom:3px solid transparent; }
nav button[aria-pressed=true] { color:#2058d8; border-color:currentColor; }
.results { max-height:43dvh; overflow:auto; overscroll-behavior:contain; }
article { display:grid; grid-template-columns:auto minmax(0,1fr) auto; gap:14px; align-items:center; padding:14px 6px; border-bottom:1px solid #e3ebf9; }
article>span { width:42px; height:42px; justify-content:center; border-radius:11px; color:#225eda; background:#ebf3ff; }
article>span[data-kind="数据表"] { color:#128456; background:#e2f7ed; }
article>span[data-kind="报告"] { color:#aa5518; background:#fff2e7; }
article>span[data-kind="对话"],article>span[data-kind="业务记录"] { color:#654dd1; background:#f1edff; }
small { display:block; color:var(--text-2); margin-top:4px; font-size:14px; }
.links a,.links button { border:1px solid #cfddf5; text-decoration:none; justify-content:center; border-radius:8px; min-width:64px; box-sizing:border-box; }
.links button { background:#2259e5; color:white; }
.chosen,.hint { background:#eef5ff; border-radius:10px; }
.hint { padding:9px 12px; color:#1a489d; width:100%; box-sizing:border-box; }
.foot { flex-wrap:wrap; justify-content:flex-end; width:100%; }
.foot .hint { display:flex; align-items:center; justify-content:space-between; gap:8px; }
.hint button { flex-shrink:0; }
.empty { text-align:center; padding:26px 0; color:var(--text-2); }
[role=alert] { color:#a1351b; }
.retry { display:flex; align-items:center; justify-content:space-between; gap:12px; padding:10px 12px; margin-top:10px; border-radius:10px; background:#fff5ec; }
.retry :deep(button) { flex-shrink:0; min-height:40px; }
@media(max-width:600px) {
  nav { gap:0; justify-content:space-between; }
  nav button { padding:0 1px; font-size:14px; min-height:44px; }
  article { grid-template-columns:auto minmax(0,1fr); align-items:start; gap:8px; padding:12px 4px; }
  article>span { width:34px; height:34px; }
  .links { grid-column:2; }
  .links>* { flex:1; min-height:44px; }
  .finder:not(.foot) { display:flex; flex-direction:column; height:100%; min-height:0 }
  .finder:not(.foot)>:not(.results) { flex:none }
  .finder [role=status] p { margin:6px 0 }
  .finder .results { flex:1 1 auto; min-height:100px; max-height:none; scrollbar-gutter:stable }
  .foot .hint { padding:6px 10px; min-height:44px }
  .foot .hint span { min-width:0; display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden }
  .foot .hint button { flex:none; white-space:nowrap; padding:0 4px }
  .foot > .ui-button { min-width:0; flex:1; padding:0 4px }
  .finder nav { flex-wrap:nowrap; gap:10px; overflow:auto; scrollbar-width:thin }
  .finder nav button { flex:none; white-space:nowrap }
  .query { margin:3px }
  .finder :is(article, .hint) { font-size:14px }
  .finder small { font-size:13px }
}
</style>

<style>
.ui-dialog[data-layout="finder"] .ui-dialog__panel { max-width:920px; gap:16px; padding:22px 26px }
.ui-dialog[data-layout="finder"] .ui-dialog__head { align-items:center }
.ui-dialog[data-layout="finder"] .ui-dialog__title { display:flex; gap:10px; align-items:center; font-size:22px }
.ui-dialog[data-layout="finder"] .ui-dialog__foot .ui-button { min-height:44px; padding-inline:24px }
@media (max-width:600px) {
  .ui-dialog[data-layout="finder"] { padding:0; bottom:auto; top:var(--finder-top,0); height:var(--finder-height,100dvh) }
  .ui-dialog[data-layout="finder"] .ui-dialog__panel { height:100%; border-radius:0; border:0; overflow:hidden; gap:8px; padding:calc(6px + env(safe-area-inset-top)) 14px calc(10px + env(safe-area-inset-bottom)) }
  .ui-dialog[data-layout="finder"] .ui-dialog__body { flex:1 1 auto; min-height:0; overflow:auto }
  .ui-dialog[data-layout="finder"] .ui-dialog__title { font-size:19px }
  .ui-dialog[data-layout="finder"] .ui-dialog__foot .ui-button { padding-inline:4px }
}
@media (max-width:600px) and (max-height:460px) {
  .ui-dialog[data-layout="finder"] .ui-dialog__panel { gap:4px }
  .ui-dialog[data-layout="finder"] .ui-dialog__title { font-size:17px }
}
</style>
