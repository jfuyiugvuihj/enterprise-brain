<script>
export default { name: 'AuditEventsPanel' }
</script>

<script setup>
import { computed, onMounted, onUnmounted, reactive, ref } from 'vue'
import {
  AUDIT_ACTION_NAMES,
  AUDIT_FACE_EMPTY_FILTERED,
  AUDIT_FACE_EMPTY_RECORDED,
  AUDIT_FACE_LOADING,
  AUDIT_FACE_READY,
  AUDIT_LOADING_TEXT,
  AUDIT_RESULT_NAMES,
  auditBlankView,
  auditFaceView,
  auditFiltersNote,
  loadAuditEvents,
} from '../lib/auditEvents'
import AuditEventList from './AuditEventList.vue'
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
const isEmpty = computed(() => [AUDIT_FACE_EMPTY_FILTERED, AUDIT_FACE_EMPTY_RECORDED].includes(view.value.face))
const failure = computed(() => {
  if (loading.value || ready.value || isEmpty.value) return null
  return auditFaceView(view.value)
})
const rows = computed(() => (ready.value ? view.value.rows || [] : []))
const counts = computed(() => view.value.counts || {})
const limits = computed(() => view.value.limits || {})
const filters = computed(() => counts.value.filters || [])
const filtersNote = computed(() => auditFiltersNote(counts.value.filters))
const resultOptions = computed(() => [
  { value: '', label: '所有结果' },
  ...Object.entries(AUDIT_RESULT_NAMES).map(([value, label]) => ({ value, label })),
  ...(form.outcome && !Object.hasOwn(AUDIT_RESULT_NAMES, form.outcome)
    ? [{ value: form.outcome, label: '自定义结果' }] : []),
])
const actionOptions = computed(() => [
  { value: '', label: '所有操作' },
  ...Object.entries(AUDIT_ACTION_NAMES).map(([value, label]) => ({ value, label })),
  ...(form.action && !Object.hasOwn(AUDIT_ACTION_NAMES, form.action)
    ? [{ value: form.action, label: '自定义操作' }] : []),
])

async function loadIntoView() {
  const mine = ++auditToken
  busy.value = true
  view.value = auditBlankView(AUDIT_FACE_LOADING)
  const next = await loadAuditEvents({ ...form })
  if (mine !== auditToken) return
  view.value = next
  busy.value = false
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
          <UiField v-model="form.username" label="操作账号" placeholder="输入完整用户名" />
          <UiSelect v-model="form.action" :options="actionOptions" label="操作类型" />
          <UiSelect v-model="form.outcome" :options="resultOptions" label="处理结果" />
          <UiButton type="submit" label="查找操作" variant="primary" :loading="busy" data-testid="audit-query" />
        </div>
        <details class="audit-detail audit-more">
          <summary>更多条件</summary>
          <div class="audit-advanced-grid">
            <UiField v-model="form.from" label="开始时间（含）" type="datetime-local" @update:model-value="range = ''" />
            <UiField v-model="form.to" label="结束时间（不含）" type="datetime-local" @update:model-value="range = ''" />
            <UiField v-model="form.resource" label="操作对象" placeholder="输入完整名称或编号" />
            <UiField v-model="form.action" label="自定义操作标识" placeholder="可从记录详情复制" />
            <UiField v-model="form.outcome" label="自定义结果标识" placeholder="可从记录详情复制" />
            <UiField v-model="form.limit" label="最多显示" type="number" placeholder="使用默认条数" />
          </div>
          <p class="demo-note">起止时间使用浏览器时区。</p>
        </details>
        <div class="audit-filter-actions">
          <UiButton label="重置筛选" variant="ghost" size="sm" :disabled="busy" data-testid="audit-clear" @click="clearFilters" />
        </div>
      </form>
    </section>

    <UiLoadingState v-if="loading" :label="AUDIT_LOADING_TEXT" :rows="3" data-testid="audit-loading" />
    <UiErrorState v-else-if="failure" :title="failure.title" :description="failure.description"
      :code-label="failure.codeLabel" :retryable="failure.retryable" :busy="busy"
      data-testid="audit-failure" @retry="loadIntoView" />
    <section v-else class="panel-card audit-results" data-testid="audit-events-card" :data-face="view.face">
      <div class="section-head audit-results__heading">
        <h3>找到 <span data-testid="audit-events-total">{{ textOrUnrecorded(counts.eventsTotal) }}</span> 操作</h3>
        <span class="demo-note audit-results__clock">时间按本机显示</span>
        <UiButton label="刷新记录" variant="ghost" size="sm" :disabled="busy"
          data-testid="reload-audit" @click="loadIntoView" />
      </div>
      <section class="audit-counts" data-testid="audit-counts" aria-live="polite">
        <p v-if="counts.truncated" class="demo-note">
          当前显示 <strong data-testid="audit-event-count">{{ textOrUnrecorded(counts.eventCount) }}</strong>
        </p>
        <p v-if="counts.truncated" class="demo-note" data-testid="audit-truncated">
          {{ counts.truncatedText }}可缩小时间范围或增加显示条数。
        </p>
      </section>
      <UiEmptyState v-if="isEmpty" :title="view.title" :description="view.description" data-testid="audit-empty" />
      <AuditEventList v-if="ready" :rows="rows" />
      <details class="audit-detail">
        <summary>查询范围</summary>
        <p class="demo-note" data-testid="audit-filters-note">{{ filtersNote }}</p>
        <p class="demo-note" data-testid="audit-window">{{ counts.windowText }}</p>
        <p v-if="!counts.truncated" class="demo-note" data-testid="audit-truncated">{{ counts.truncatedText }}</p>
        <p class="demo-note" data-testid="audit-order">{{ textOrUnrecorded(counts.orderText) }}</p>
        <dl class="audit-facts">
          <div v-if="!counts.truncated"><dt>本次显示</dt><dd data-testid="audit-event-count">{{ textOrUnrecorded(counts.eventCount) }}</dd></div>
          <div><dt>近期窗口记录数</dt><dd data-testid="audit-recorded-total">{{ textOrUnrecorded(counts.recordedTotal) }}</dd></div>
          <div><dt>实际显示上限</dt><dd>{{ textOrUnrecorded(limits.appliedLimit) }}</dd></div>
          <div><dt>请求的显示上限</dt><dd data-testid="audit-requested-limit">{{ textOrUnrecorded(limits.requestedLimit) }}</dd></div>
          <div><dt>是否达到上限</dt><dd data-testid="audit-clamped">{{ textOrUnrecorded(limits.clampedText) }}</dd></div>
          <div><dt>默认与最多</dt><dd>{{ textOrUnrecorded(limits.defaultLimit) }} / {{ textOrUnrecorded(limits.maxLimit) }}</dd></div>
        </dl>
        <p class="demo-note">查看账号 {{ textOrUnrecorded(counts.requestedBy) }} · 来源 {{ textOrUnrecorded(counts.source) }}</p>
        <ul v-if="filters.length" class="audit-filter-pairs">
          <li v-for="pair in filters" :key="pair.key" data-testid="audit-filter-pair">{{ pair.key }} = {{ textOrUnrecorded(pair.value) }}</li>
        </ul>
      </details>
    </section>
  </div>
</template>

<style scoped>
.panel-shell { grid-template-columns: minmax(0, 1fr); }
.audit-filter-grid, .audit-advanced-grid {
  display: grid;
  gap: 12px;
  grid-template-columns: repeat(3, minmax(0, 1fr)) auto;
  align-items: end;
}
.audit-filter-grid > .ui-button { height: 42px; margin-bottom: 1px; white-space: nowrap; }
.audit-advanced-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); padding-top: 10px; }
.audit-ranges, .audit-filter-actions { display: flex; flex-wrap: wrap; gap: 8px; }
.audit-ranges { margin: 0 0 16px; }
.audit-filter-actions { margin-top: 12px; }
.audit-detail > summary { margin-block: var(--s-3); cursor: pointer; color: var(--accent); }
.audit-more { margin-block: 14px 0; }
.audit-results__heading h3 { margin: 0; }
.audit-results__clock { margin-inline-start: auto; }
.audit-results { min-width: 0; }
.audit-counts { margin-bottom: var(--s-3); color: var(--text-2); }
.audit-facts {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 8rem), 1fr));
  gap: var(--s-2);
  margin: var(--s-3) 0;
}
.audit-facts > div { padding: var(--s-3); }
.audit-facts dd { margin: var(--s-1) 0 0; }
.audit-filter-pairs { display: grid; gap: 4px; margin: 8px 0 0; padding-left: 20px; overflow-wrap: anywhere; }
@media (max-width: 1024px) {
  .audit-filter-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 600px) {
  .audit-filter-grid, .audit-advanced-grid { grid-template-columns: minmax(0, 1fr); }
  .audit-ranges .ui-button, .audit-filter-actions .ui-button { min-height: 44px; }
}
</style>
