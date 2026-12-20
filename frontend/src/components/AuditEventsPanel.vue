<script>
export default { name: 'AuditEventsPanel' }
</script>

<script setup>
import { computed, nextTick, onMounted, onUnmounted, provide, reactive, ref, watch } from 'vue'
import {
  AUDIT_ACTION_NAMES,
  AUDIT_FACE_DENIED,
  AUDIT_FACE_EMPTY_FILTERED,
  AUDIT_FACE_EMPTY_RECORDED,
  AUDIT_FACE_LOADING,
  AUDIT_FACE_READY,
  AUDIT_FACE_STORAGE,
  AUDIT_FACE_UNAUTHORIZED,
  AUDIT_ORDER_NEWEST_FIRST,
  AUDIT_RESULT_NAMES,
  AUDIT_RETRYABLE_FACES,
  auditActionName,
  auditOperationName,
  auditActorName,
  auditBlankView,
  auditResourceLabel,
  auditResultName,
  loadAuditEvents,
} from '../lib/auditEvents'
import { exportAudit, subject } from '../lib/audit-display'
import { useRouter } from 'vue-router'
import { USER_KEY } from '../lib/http'
import { diagnosticTime } from '../lib/diagnostic-time'
import AuditEventList from './AuditEventList.vue'
import UiSearchSuggestions from './ui/UiSearchSuggestions.vue'
import { sortSuggestions } from '../composables/useSearchSuggestions'
import { UiButton, UiEmptyState, UiErrorState, UiField, UiLoadingState, UiSelect } from './ui'

const router = useRouter()
provide('auditReviewDrafts', new Map())
const target = computed(() => router?.currentRoute.value.query.review || '')
const direct = ref(false)
async function showTarget(id) {
  direct.value = true
  if (typeof id !== 'string' || !/^aud-[a-f0-9]{32}$/.test(id)) {
    ++auditToken
    busy.value = false
    view.value = auditBlankView(AUDIT_FACE_EMPTY_FILTERED)
    return
  }
  form.keyword = id
  await loadIntoView({ query: { keyword: id, category: 'risk' }, selectId: id })
}
function leaveTarget() {
  const back = router?.options?.history?.state?.back
  if (back && ['approval','audit-events'].includes(router.resolve(back).name)) router.back()
  else {
    direct.value = false
    router.replace({ name: 'audit-events' })
    clearFilters()
  }
}
watch(target, id => {
  if (id) showTarget(id)
  else if (direct.value) {
    direct.value = false
    const saved = window.history.state?.auditView
    if (saved?.owner && saved.owner === localStorage.getItem(USER_KEY)) restoreList(saved)
    else clearFilters()
  }
})
async function riskList(category) {
  form.category = form.category === category ? '' : category
  await loadIntoView()
}
let auditToken = 0
const view = ref(auditBlankView())
const busy = ref(false)
const form = reactive({ keyword: '', category:'', department: '', username: '', action: '', outcome: '', resource: '', from: '', to: '', limit: '' })
const range = ref('recent')
const ranges = [
  { id: 'recent', label: '全部时间', hours: 0 },
  { id: 'day', label: '近 24 小时', hours: 24 },
  { id: 'week', label: '近 7 天', hours: 168 },
]
const loading = computed(() => view.value.face === AUDIT_FACE_LOADING)
const ready = computed(() => view.value.face === AUDIT_FACE_READY)
const filtered = computed(() => view.value.face === AUDIT_FACE_EMPTY_FILTERED)
const isEmpty = computed(() => [AUDIT_FACE_EMPTY_FILTERED, AUDIT_FACE_EMPTY_RECORDED].includes(view.value.face))
const failureMessages = {
  [AUDIT_FACE_UNAUTHORIZED]: '请重新登录后查看操作记录。',
  [AUDIT_FACE_DENIED]: '你没有权限查看操作记录，请联系管理员。',
  [AUDIT_FACE_STORAGE]: '暂时无法读取操作记录，请稍后再来。',
}
const rows = computed(() => (ready.value ? view.value.rows || [] : []))
const jumpPage = ref('')
const pageSize = 20
const oldest = ref(false)
const currentPage = ref(1)
const selected = ref(undefined)
const advanced = ref(false)
const lastQuery = ref({})
const restore = typeof window !== 'undefined' ? window.history?.state?.auditView : null
function remember() {
  if (typeof window === 'undefined' || !window.history?.replaceState) return
  const auditView = { owner: localStorage.getItem(USER_KEY), form: { ...lastQuery.value },
    page: currentPage.value, selected: selected.value, range:range.value, advanced:advanced.value }
  window.history.replaceState({ ...window.history.state, auditView }, '')
}
function selectRow(value) {
  selected.value = value
  remember()
}
const resultsHeading = ref(null)
const pageCount = computed(() => Math.max(1, Math.ceil((view.value.total || 0) / (view.value.size || pageSize))))
const pageRows = rows
const displayAccount = ref('')
const displayResource = ref('')
function choicesFor(field, text, label) {
  const term = text.trim().toLowerCase()
  if (!term) return []
  const result = new Map()
  for (const row of rows.value) {
    const value = row[field]
    const name = field === 'resource' ? subject(row) : auditActorName(value, row.role)
    if ((field === 'resource' && row.reason.startsWith('operation_')) || !value || !name || result.has(value) || ![value, name].some(key => key.toLowerCase().includes(term))) continue
    result.set(value, { label: name, value, category: label, detail: diagnosticTime(row.timestamp) })
  }
  return sortSuggestions([...result.values()], term)
}
const accountItems = computed(() => choicesFor('username', displayAccount.value, '账号'))
const resourceItems = computed(() => choicesFor('resource', displayResource.value, '对象'))
const departmentItems = computed(() => {
  const names = new Set(rows.value.flatMap(row => row.actorDepartments.split('、')).filter(Boolean))
  return sortSuggestions([...names].filter(name => name.includes(form.department.trim())).map(name => ({ label:name, value:name, category:'部门' })), form.department.trim())
})
const remoteChoices = ref([])
const suggestionStatus = ref('')
watch(() => ({ ...form }), (filters, _, cleanup) => {
  remoteChoices.value = []
  suggestionStatus.value = ''
  const term = filters.keyword.trim().toLowerCase()
  if (!term || busy.value) return
  const controller = new AbortController()
  suggestionStatus.value = '正在查找相关记录…'
  const timer = setTimeout(async () => {
    const result = await loadAuditEvents({ ...filters, saved: true, limit: 6, oldest: oldest.value }, controller.signal)
    if (controller.signal.aborted) return
    suggestionStatus.value = [AUDIT_FACE_READY, AUDIT_FACE_EMPTY_FILTERED, AUDIT_FACE_EMPTY_RECORDED].includes(result.face)
      ? '' : '暂时无法显示建议，可点击查找。'
    remoteChoices.value = (result.rows || []).map(row => ({
      label: [auditOperationName(row), subject(row)].filter(Boolean).join(' · '), category: '记录', value: row.eventId,
      detail: [auditActorName(row.username, row.role), diagnosticTime(row.timestamp)].join(' · '),
    })).filter(row => row.value)
  }, 380)
  cleanup(() => { clearTimeout(timer); controller.abort() })
})
const suggestions = computed(() => [...remoteChoices.value, ...choicesFor('username', form.keyword, '账号'),
  ...choicesFor('resource', form.keyword, '对象')].slice(0,8))
function pickSuggestion(item) {
  if (item.category === '记录') {
    loadIntoView({ selectId: item.value })
    return
  }
  if (item.category === '对象') {
    form.resource = item.value
    displayResource.value = item.label
    form.keyword = ''
  } else form.keyword = item.value
  loadIntoView()
}
const lookupHint = '当前列表没有匹配建议，可按回车查找更多记录。'
const counts = computed(() => view.value.counts || {})
const categories = [
  {value:'',label:'全部记录'}, {value:'exclude_catalog',label:'排除系统自动筛选'},
  {value:'catalog',label:'只看系统自动筛选'}, {value:'expense',label:'费用申请与审批'},
  {value:'risk',label:'重点操作'}, {value:'reviews',label:'核实记录'},
  {value:'assistant',label:'助手确认与执行'}, {value:'alert',label:'异常处理'},
]
const quickCategories = [
  {value:'exclude_catalog', label:'排除自动筛选'},
  {value:'catalog', label:'只看自动筛选'},
  ...categories.filter(c => ['risk','reviews'].includes(c.value)),
]
const filterNames = {
  category:'业务范围',
  keyword:'关键词', department:'所属部门', username: '操作账号', action: '操作类型', outcome: '处理结果', resource: '操作对象',
  from: '开始时间', to: '结束时间',
}
const filterFormatters = {
  category: value => categories.find(item => item.value === value)?.label,
  username: auditActorName, action: auditActionName, outcome: auditResultName, from: diagnosticTime, to: diagnosticTime,
  resource: value => auditResourceLabel(value) || '系统操作',
}
const filters = computed(() => (counts.value.filters || [])
  .filter(pair => Object.hasOwn(filterNames, pair.key))
  .map(({ key, value }) => ({ key, label: filterNames[key], name: filterFormatters[key]?.(value) || value })))
const resultOptions = [
  { value: '', label: '所有结果' },
  ...Object.entries(AUDIT_RESULT_NAMES).map(([value, label]) => ({ value, label })),
]
const actionOptions = [
  { value: '', label: '所有操作' },
  ...Object.entries(AUDIT_ACTION_NAMES).map(([value, label]) => ({ value, label })),
]

async function loadIntoView({ submitted = true, page = 1, selectId, query } = {}) {
  const mine = ++auditToken
  busy.value = true
  view.value = auditBlankView(AUDIT_FACE_LOADING)
  const applied = { ...(query || form), saved: true, oldest: oldest.value }
  applied.limit = Math.min(200, Math.max(1, Math.trunc(Number(applied.limit) || pageSize)))
  applied.offset = (page - 1) * applied.limit
  const next = await loadAuditEvents(applied)
  if (mine !== auditToken) return
  if (direct.value && selectId && next.face === AUDIT_FACE_READY) {
    next.rows = next.rows.filter(item => item.eventId === selectId)
    if (!next.rows.length) next.face = AUDIT_FACE_EMPTY_FILTERED
  }
  view.value = next
  lastQuery.value = applied
  currentPage.value = Math.floor((next.offset || 0) / (next.size || pageSize)) + 1
  selected.value = selectId
  busy.value = false
  if (submitted && typeof window !== 'undefined' && window.matchMedia?.('(max-width:800px)').matches) {
    if (ready.value || isEmpty.value) advanced.value = false
    await nextTick()
    if (mine !== auditToken) return
    const target = resultsHeading.value || document.querySelector('[data-testid="audit-failure"]')
    target?.scrollIntoView({ block:'nearest' })
  }
  remember()
}

async function changePage(page) {
  if (!Number.isInteger(page) || page < 1 || page > pageCount.value) return
  jumpPage.value = ''
  await loadIntoView({ page, query: lastQuery.value, submitted: false })
  await nextTick()
  resultsHeading.value?.focus()
}

function useRange(option) {
  range.value = option.id
  if (option.hours) {
    const start = new Date(Date.now() - option.hours * 3_600_000)
    const local = new Date(start.getTime() - start.getTimezoneOffset() * 60_000)
    form.from = local.toISOString().slice(0, 16)
  } else {
    form.from = ''
  }
  form.to = ''
  loadIntoView()
}

function clearFilters() {
  displayAccount.value = displayResource.value = ''
  Object.assign(form, { keyword: '', category:'', department: '', username: '', action: '', outcome: '', resource: '', from: '', to: '', limit: '' })
  range.value = 'recent'
  oldest.value = false
  advanced.value = false
  loadIntoView()
}

async function restoreList(saved) {
  for (const field of Object.keys(form)) form[field] = saved.form[field] ?? ''
  oldest.value = !!saved.form.oldest
  displayAccount.value = form.username
  displayResource.value = auditResourceLabel(form.resource)
  range.value = saved.range
  advanced.value = saved.advanced
  await loadIntoView({ submitted:false, page:saved.page, selectId:saved.selected })
}
onMounted(async () => {
  if (target.value) return showTarget(target.value)
  if (restore?.owner && restore.owner === localStorage.getItem(USER_KEY)) await restoreList(restore)
  else await loadIntoView({submitted:false})
})
onUnmounted(() => { auditToken += 1 })

function textOrUnrecorded(value) {
  const raw = typeof value === 'string' ? value.trim() : ''
  return raw || '未记录'
}
</script>

<template>
  <div class="panel-shell admin-workspace" :class="{ inspecting: selected && ready, direct }" data-testid="audit-panel" :data-face="view.face">
    <header class="diagnostic-intro">
      <div>
        <h2>操作记录与风险管理</h2>
        <p>查找操作，核对发生了什么。</p>
      </div>
    </header>

    <div class="review-nav" v-if="direct">
      <UiButton label="返回上一页" variant="secondary" @click="leaveTarget" />
      <span>查看原始操作及核实记录</span>
    </div>
    <div v-else class="review-nav" role="group" aria-label="常用审计范围">
      <UiButton custom-layout v-for="opt in quickCategories" :key="opt.value"
        type="button" :disabled="busy" :aria-pressed="form.category===opt.value" @click="riskList(opt.value)">{{ opt.label }}</UiButton>
      <span v-if="['catalog','exclude_catalog'].includes(form.category)">自动筛选是系统按权限整理资料列表的记录。再次点击可恢复全部范围。</span>
      <span v-else>重点操作包括共享、权限变动、资料删除和短时间内多次获准下载。</span>
    </div>
    <section v-if="!direct" class="panel-card" data-testid="audit-filters-form" aria-labelledby="audit-filter-title">
      <h3 id="audit-filter-title" class="diagnostic-visually-hidden">查找操作记录</h3>
      <form @submit.prevent="loadIntoView">
        <div class="toolbar">
      <div class="audit-ranges" role="group" aria-label="快速选择时间范围">
        <UiButton v-for="option in ranges" :key="option.id" :label="option.label" size="sm"
          :variant="range === option.id ? 'secondary' : 'ghost'" :aria-pressed="range === option.id"
          :disabled="busy" @click="useRange(option)" />
      </div>
          <UiSearchSuggestions v-model="form.keyword" label="搜索账号或对象" placeholder="查账号、部门、文件名或核实说明"
            :items="suggestions" :status="suggestionStatus" empty-hint="没有找到相关操作，试试账号或单号。" :disabled="busy" @submit="loadIntoView" @select="pickSuggestion" />
          <UiButton variant="ghost" type="button" label="更多条件" :aria-expanded="advanced" @click="advanced=!advanced" />
          <UiButton type="submit" label="查找" variant="primary" :loading="busy" data-testid="audit-query" />
          <UiButton type="button" label="导出本页" variant="secondary" :disabled="!pageRows.length || busy" @click="exportAudit(pageRows)" />
        </div>
        <section v-show="advanced" class="advanced">
        <div class="audit-filter-grid">
          <div class="audit-search">操作账号
            <UiSearchSuggestions v-model="displayAccount" label="操作账号" placeholder="输入账号查看建议"
              :items="accountItems" :empty-hint="lookupHint" :disabled="busy"
              @update:model-value="form.username = $event" @submit="loadIntoView"
              @select="displayAccount = $event.label; form.username = $event.value" />
          </div>
          <UiSelect v-model="form.category" :options="categories" label="业务范围" />
          <UiSelect v-model="form.action" :options="actionOptions" label="操作类型" />
          <UiSelect v-model="form.outcome" :options="resultOptions" label="处理结果" />
          <div class="audit-search">所属部门
            <UiSearchSuggestions v-model="form.department" label="所属部门" placeholder="完整部门名"
              :items="departmentItems" :empty-hint="lookupHint" :disabled="busy" @submit="loadIntoView"
              @select="form.department = $event.value" />
          </div>
        </div>

          <div class="audit-advanced-grid">
            <UiField v-model="form.from" label="开始时间" type="datetime-local" @update:model-value="range = ''" />
            <UiField v-model="form.to" label="结束时间" type="datetime-local" @update:model-value="range = ''" />
            <div class="audit-search">操作对象
              <UiSearchSuggestions v-model="displayResource" label="操作对象" placeholder="输入名称或编号"
                :items="resourceItems" :empty-hint="lookupHint" :disabled="busy"
                @update:model-value="form.resource = $event" @submit="loadIntoView"
                @select="displayResource = $event.label; form.resource = $event.value" />
            </div>
            <UiField v-model="form.limit" label="每页条数" type="number" placeholder="默认 20，最多 200" />
          </div>
          <p class="demo-note">按本机时间查询，包含开始时间，不包含结束时间。所属部门按操作时的归属显示当前名称。</p>
          <UiButton type="submit" class="apply-mobile" variant="primary" label="应用条件" :loading="busy" />
        </section>
        <div v-if="advanced || filters.length || form.keyword" class="audit-filter-actions">
          <span v-for="pair in filters" :key="pair.key">{{ pair.label }}　{{ pair.name }}</span>
          <UiButton label="重置筛选" variant="ghost" size="sm" :disabled="busy" data-testid="audit-clear" @click="clearFilters" />
        </div>
      </form>
    </section>

    <UiLoadingState v-if="loading" label="正在查找操作记录" :rows="3" data-testid="audit-loading" />
    <UiErrorState v-else-if="!ready && !isEmpty" :title="failureMessages[view.face] || '未能读取操作记录，请重试。'"
      :retryable="AUDIT_RETRYABLE_FACES.includes(view.face)" :busy="busy"
      data-testid="audit-failure" @retry="loadIntoView" />
    <section v-else class="audit-results" data-testid="audit-events-card" :data-face="view.face">
      <div class="section-head audit-results__heading">
        <h3 ref="resultsHeading" tabindex="-1">找到 <span data-testid="audit-events-total">{{ textOrUnrecorded(counts.eventsTotal) }}</span> 操作</h3>
        <UiButton :label="oldest ? '最早在前 ↑' : '最新在前 ↓'" variant="ghost" size="sm" :disabled="busy"
          @click="oldest = !oldest; loadIntoView({query: lastQuery})" />
        <UiButton label="刷新记录" variant="ghost" size="sm" :disabled="busy"
          data-testid="reload-audit" @click="direct ? showTarget(target) : loadIntoView()" />
      </div>
      <section v-if="!view.saved" class="audit-counts" data-testid="audit-counts" aria-live="polite">
        <p v-if="counts.truncated" class="demo-note" data-testid="audit-truncated">
          仅查询了近期记录，本页显示 <strong data-testid="audit-event-count">{{ textOrUnrecorded(counts.eventCount) }}</strong>。
          可翻页查看其余记录。
        </p>
      </section>
      <UiEmptyState v-if="direct && isEmpty" title="未找到这条原始操作" description="请返回上一页，刷新后再查看。" />
      <UiEmptyState v-else-if="isEmpty && view.beforeWindow" :title="view.title" :description="view.description" data-testid="audit-empty" />
      <UiEmptyState v-else-if="isEmpty" :title="filtered ? '没有找到符合条件的操作' : '近期暂无操作记录'"
        :description="filtered ? '可以调整筛选条件再查一次。' : '有新操作时，记录会出现在这里。'" data-testid="audit-empty" />
      <nav v-if="!direct && ready && pageCount > 1" class="audit-results__pages" aria-label="操作记录分页">
        <UiButton label="上一页" size="sm" :disabled="currentPage === 1" @click="changePage(currentPage - 1)" />
        <span>第 {{ currentPage }} 页，共 {{ pageCount }} 页</span>
        <UiButton label="下一页" size="sm" :disabled="currentPage === pageCount" @click="changePage(currentPage + 1)" />
        <form @submit.prevent="changePage(Number(jumpPage))">
          <input v-model="jumpPage" aria-label="前往页码" type="number" min="1" :max="pageCount" required placeholder="页码" />
          <UiButton label="跳转" type="submit" size="sm" variant="ghost" />
        </form>
      </nav>
      <AuditEventList v-if="ready" :key="currentPage" :rows="pageRows" :selected="selected" @select="direct && !$event ? leaveTarget() : selectRow($event)" />
      <details class="audit-detail">
        <summary>查询范围</summary>
        <p class="demo-note" data-testid="audit-window">
          可查询 <strong data-testid="audit-recorded-total">{{ textOrUnrecorded(counts.recordedTotal) }}</strong> 操作。
          {{ counts.windowText }}
        </p>
        <p v-if="view.saved || !counts.truncated" class="demo-note">
          本次显示 <strong data-testid="audit-event-count">{{ textOrUnrecorded(counts.eventCount) }}</strong>。
        </p>
        <p class="demo-note" data-testid="audit-order">{{ counts.order === AUDIT_ORDER_NEWEST_FIRST ? '最新记录排在最前面。' : counts.order === 'oldest_first' ? '最早记录排在最前面。' : '未提供排序信息。' }}</p>
        <p class="demo-note" data-testid="audit-filters-note">{{ filters.length ? '本次使用的筛选条件' : '本次未使用筛选条件。' }}</p>
        <ul v-if="filters.length" class="audit-filter-pairs">
          <li v-for="pair in filters" :key="pair.key" data-testid="audit-filter-pair">{{ pair.label }} · {{ textOrUnrecorded(pair.name) }}</li>
        </ul>
      </details>
    </section>
  </div>
</template>

<style scoped>
.review-nav { display:flex; align-items:center; gap:8px; flex-wrap:wrap; margin:0; color:var(--text-2); font-size:14px; }
.review-nav button { border:1px solid var(--border-1); border-radius:9px; background:var(--surface-1); color:var(--text-1); padding:8px 14px; min-height:42px; font:inherit; cursor:pointer; }
.review-nav button[aria-pressed=true] { color:var(--accent); background:var(--brand-soft,var(--surface-3)); border-color:var(--accent); }
.direct .audit-results__heading, .direct .audit-detail, .direct :deep(.audit-directory) { display:none; }
.direct :deep(.audit-split) { grid-template-columns: minmax(0,1fr); }
.direct { width:100%; max-width:850px; margin-inline:auto; }
.panel-shell { grid-template-columns: minmax(0, 1fr); }
.audit-search { display: grid; gap: 5px; min-width: 0; color: var(--ink-soft); font-size: 14px; }
.audit-filter-grid, .audit-advanced-grid {
  display: grid;
  gap: 12px;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  align-items: start;
}
.audit-filter-grid > .ui-button { height: 44px; margin-top: 24px; white-space: nowrap; }
.audit-advanced-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); padding-top: 10px; }
.audit-ranges, .audit-filter-actions { display: flex; flex-wrap: wrap; gap: 8px; }
.audit-ranges { margin: 0 0 16px; }
.audit-filter-actions { margin-top: 12px; }
.audit-detail > summary { margin-block: var(--s-3); cursor: pointer; color: var(--accent); }
.audit-more { margin-block: 14px 0; }
.audit-results__heading h3 { margin: 0; }
.audit-results__clock { margin-inline-start: auto; }
.audit-results { display:grid; gap:10px; min-width: 0; }
.audit-results__pages { display: flex; flex-wrap: wrap; align-items: center; justify-content: center; gap: .75rem; }
.audit-counts { margin-bottom: var(--s-3); color: var(--text-2); }
.audit-filter-pairs { display: grid; gap: 4px; margin: 8px 0 0; padding-left: 20px; overflow-wrap: anywhere; }
@media (max-width: 1024px) {
  .audit-filter-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 600px) {
  .audit-filter-grid, .audit-advanced-grid { grid-template-columns: minmax(0, 1fr); }
  .audit-ranges .ui-button, .audit-filter-actions .ui-button { min-height: 44px; }
}

.diagnostic-intro h2 { font-size:26px; }
.apply-mobile { display:none; }
.toolbar { display:grid; grid-template-columns:auto minmax(0,1fr) repeat(3,auto); align-items:center; gap:10px; }
.audit-ranges { margin:0; }
.advanced { margin-top:16px; }
.audit-filter-actions { align-items:center; font-size:14px; }
.audit-filter-actions span { padding:6px 10px; border-radius:8px; background:var(--surface-3); overflow-wrap:anywhere; }
.audit-results { background:transparent; padding:0; border:none; box-shadow:none; }
.audit-results__heading { margin-bottom:4px; }
.audit-results__heading h3 { font-size:18px; }
.audit-results__pages { justify-content: flex-start; margin: 0 0 4px; font-size: 14px; }
.audit-results__pages form { display:flex; align-items:center; gap:4px; }
.audit-results__pages input { width:85px; border-radius:8px; border:1px solid var(--line-strong); padding:6px; font:inherit; }
@media (max-width: 600px) {
  .audit-results__pages { gap:6px; justify-content: center; }
  .audit-results__pages input, .audit-results__pages button { min-height:42px; }
}
@media(max-width:1120px) {
 .toolbar { grid-template-columns:1fr auto auto auto; }
 .audit-ranges { grid-column:1/-1; }
}
@media(max-width:800px) {
 .toolbar { grid-template-columns:1fr 1fr 1fr; gap:6px; }
 .toolbar > :nth-child(2) { grid-column:1/-1; }
 .toolbar > .ui-button { padding-inline:6px; min-height:42px; }
 .inspecting .review-nav, .inspecting .diagnostic-intro, .inspecting [data-testid="audit-filters-form"],
 .inspecting .audit-results__heading, .inspecting .audit-counts, .inspecting .audit-results__pages,
 .inspecting .audit-detail, .audit-results__clock { display:none; }
 .diagnostic-intro { display:none; }
 .apply-mobile { display:flex; width:100%; }
 .audit-ranges { gap:2px; }
}
</style>
