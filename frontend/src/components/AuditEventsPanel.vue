<script>
export default { name: 'AuditEventsPanel' }
</script>

<script setup>
import { computed, nextTick, onMounted, onUnmounted, reactive, ref } from 'vue'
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
  auditActorName,
  auditBlankView,
  auditResourceLabel,
  auditResultName,
  loadAuditEvents,
} from '../lib/auditEvents'
import { diagnosticTime } from '../lib/diagnostic-time'
import AuditEventList from './AuditEventList.vue'
import UiSearchSuggestions from './ui/UiSearchSuggestions.vue'
import { sortSuggestions } from '../composables/useSearchSuggestions'
import { UiButton, UiEmptyState, UiErrorState, UiField, UiLoadingState, UiSelect } from './ui'

let auditToken = 0
const view = ref(auditBlankView())
const busy = ref(false)
const form = reactive({ username: '', action: '', outcome: '', resource: '', from: '', to: '', limit: '' })
const range = ref('recent')
const ranges = [
  { id: 'recent', label: '最近记录', hours: 0 },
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
const pageSize = 20
const currentPage = ref(1)
const resultsHeading = ref(null)
const pageCount = computed(() => Math.max(1, Math.ceil(rows.value.length / pageSize)))
const pageRows = computed(() => rows.value.slice((currentPage.value - 1) * pageSize, currentPage.value * pageSize))
const displayAccount = ref('')
const displayResource = ref('')
function choicesFor(field, text, label) {
  const term = text.trim().toLowerCase()
  if (!term) return []
  const result = new Map()
  for (const row of rows.value) {
    const value = row[field]
    const name = field === 'resource' ? auditResourceLabel(value) : auditActorName(value, row.role)
    if (!value || !name || result.has(value) || ![value, name].some(key => key.toLowerCase().includes(term))) continue
    result.set(value, { label: name, value, category: label, detail: diagnosticTime(row.timestamp) })
  }
  return sortSuggestions([...result.values()], term)
}
const accountItems = computed(() => choicesFor('username', displayAccount.value, '账号'))
const resourceItems = computed(() => choicesFor('resource', displayResource.value, '对象'))
const lookupHint = '本页记录中没有匹配建议，可输入完整名称或编号再查找。'
const counts = computed(() => view.value.counts || {})
const filterNames = {
  username: '操作账号', action: '操作类型', outcome: '处理结果', resource: '操作对象',
  from: '开始时间', to: '结束时间',
}
const filterFormatters = {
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

async function loadIntoView() {
  const mine = ++auditToken
  busy.value = true
  view.value = auditBlankView(AUDIT_FACE_LOADING)
  const next = await loadAuditEvents({ ...form })
  if (mine !== auditToken) return
  view.value = next
  currentPage.value = 1
  busy.value = false
}

async function changePage(page) {
  currentPage.value = page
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
  Object.assign(form, { username: '', action: '', outcome: '', resource: '', from: '', to: '', limit: '' })
  range.value = 'recent'
  loadIntoView()
}

onMounted(loadIntoView)
onUnmounted(() => { auditToken += 1 })

function textOrUnrecorded(value) {
  const raw = typeof value === 'string' ? value.trim() : ''
  return raw || '未记录'
}
</script>

<template>
  <div class="panel-shell admin-workspace" data-testid="audit-panel" :data-face="view.face">
    <header class="diagnostic-intro">
      <div>
        <h2>谁在什么时候做了什么？</h2>
        <p>查谁下载了文件、谁处理了审批，或者哪次操作被拦下。</p>
      </div>
    </header>

    <section class="panel-card" data-testid="audit-filters-form" aria-labelledby="audit-filter-title">
      <h3 id="audit-filter-title" class="diagnostic-visually-hidden">查找操作记录</h3>
      <div class="audit-ranges" role="group" aria-label="快速选择时间范围">
        <UiButton v-for="option in ranges" :key="option.id" :label="option.label" size="sm"
          :variant="range === option.id ? 'secondary' : 'ghost'" :aria-pressed="range === option.id"
          :disabled="busy" @click="useRange(option)" />
      </div>
      <form @submit.prevent="loadIntoView">
        <div class="audit-filter-grid">
          <div class="audit-search">操作账号
            <UiSearchSuggestions v-model="displayAccount" label="操作账号" placeholder="输入账号查看建议"
              :items="accountItems" :empty-hint="lookupHint" :disabled="busy"
              @update:model-value="form.username = $event" @submit="loadIntoView"
              @select="displayAccount = $event.label; form.username = $event.value" />
          </div>
          <UiSelect v-model="form.action" :options="actionOptions" label="操作类型" />
          <UiSelect v-model="form.outcome" :options="resultOptions" label="处理结果" />
          <UiButton type="submit" label="查找操作" variant="primary" :loading="busy" data-testid="audit-query" />
        </div>
        <details class="audit-detail audit-more">
          <summary>更多条件</summary>
          <div class="audit-advanced-grid">
            <UiField v-model="form.from" label="开始时间" type="datetime-local" @update:model-value="range = ''" />
            <UiField v-model="form.to" label="结束时间" type="datetime-local" @update:model-value="range = ''" />
            <div class="audit-search">操作对象
              <UiSearchSuggestions v-model="displayResource" label="操作对象" placeholder="输入名称或编号"
                :items="resourceItems" :empty-hint="lookupHint" :disabled="busy"
                @update:model-value="form.resource = $event" @submit="loadIntoView"
                @select="displayResource = $event.label; form.resource = $event.value" />
            </div>
            <UiField v-model="form.limit" label="最多显示多少条" type="number" placeholder="使用默认条数" />
          </div>
          <p class="demo-note">按本机时间查询，包含开始时间，不包含结束时间。</p>
        </details>
        <div class="audit-filter-actions">
          <UiButton label="重置筛选" variant="ghost" size="sm" :disabled="busy" data-testid="audit-clear" @click="clearFilters" />
        </div>
      </form>
    </section>

    <UiLoadingState v-if="loading" label="正在查找操作记录" :rows="3" data-testid="audit-loading" />
    <UiErrorState v-else-if="!ready && !isEmpty" :title="failureMessages[view.face] || '未能读取操作记录，请重试。'"
      :retryable="AUDIT_RETRYABLE_FACES.includes(view.face)" :busy="busy"
      data-testid="audit-failure" @retry="loadIntoView" />
    <section v-else class="panel-card audit-results" data-testid="audit-events-card" :data-face="view.face">
      <div class="section-head audit-results__heading">
        <h3 ref="resultsHeading" tabindex="-1">找到 <span data-testid="audit-events-total">{{ textOrUnrecorded(counts.eventsTotal) }}</span> 操作</h3>
        <span class="demo-note audit-results__clock">时间按本机显示</span>
        <UiButton label="刷新记录" variant="ghost" size="sm" :disabled="busy"
          data-testid="reload-audit" @click="loadIntoView" />
      </div>
      <section class="audit-counts" data-testid="audit-counts" aria-live="polite">
        <p v-if="counts.truncated" class="demo-note" data-testid="audit-truncated">
          当前显示 <strong data-testid="audit-event-count">{{ textOrUnrecorded(counts.eventCount) }}</strong>。
          可以缩小时间范围或增加显示条数。
        </p>
      </section>
      <UiEmptyState v-if="isEmpty && view.beforeWindow" :title="view.title" :description="view.description" data-testid="audit-empty" />
      <UiEmptyState v-else-if="isEmpty" :title="filtered ? '没有找到符合条件的操作' : '近期暂无操作记录'"
        :description="filtered ? '可以调整筛选条件再查一次。' : '有新操作时，记录会出现在这里。'" data-testid="audit-empty" />
      <AuditEventList v-if="ready" :rows="pageRows" />
      <nav v-if="ready && pageCount > 1" class="audit-results__pages" aria-label="操作记录分页">
        <UiButton label="上一页" variant="secondary" size="sm" :disabled="currentPage === 1" @click="changePage(currentPage - 1)" />
        <span>第 {{ currentPage }} 页，共 {{ pageCount }} 页</span>
        <UiButton label="下一页" variant="secondary" size="sm" :disabled="currentPage === pageCount" @click="changePage(currentPage + 1)" />
      </nav>
      <details class="audit-detail">
        <summary>查询范围</summary>
        <p class="demo-note" data-testid="audit-window">
          本页可查询近期收录的 <strong data-testid="audit-recorded-total">{{ textOrUnrecorded(counts.recordedTotal) }}</strong> 操作。
          {{ counts.windowText }}
        </p>
        <p v-if="!counts.truncated" class="demo-note">
          本次显示 <strong data-testid="audit-event-count">{{ textOrUnrecorded(counts.eventCount) }}</strong>。
        </p>
        <p class="demo-note" data-testid="audit-order">{{ counts.order === AUDIT_ORDER_NEWEST_FIRST ? '最新记录排在最前面。' : '未提供排序信息。' }}</p>
        <p class="demo-note" data-testid="audit-filters-note">{{ filters.length ? '本次使用的筛选条件' : '本次未使用筛选条件。' }}</p>
        <ul v-if="filters.length" class="audit-filter-pairs">
          <li v-for="pair in filters" :key="pair.key" data-testid="audit-filter-pair">{{ pair.label }} · {{ textOrUnrecorded(pair.name) }}</li>
        </ul>
      </details>
    </section>
  </div>
</template>

<style scoped>
.panel-shell { grid-template-columns: minmax(0, 1fr); }
.audit-search { display: grid; gap: 5px; min-width: 0; color: var(--ink-soft); font-size: 14px; }
.audit-filter-grid, .audit-advanced-grid {
  display: grid;
  gap: 12px;
  grid-template-columns: repeat(3, minmax(0, 1fr)) auto;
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
.audit-results { min-width: 0; }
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
</style>
