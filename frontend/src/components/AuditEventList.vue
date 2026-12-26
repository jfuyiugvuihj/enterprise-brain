<script setup>
import { UiButton } from './ui'
import { computed, nextTick, ref, watch, onUnmounted } from 'vue'
import AuditReview from './AuditReview.vue'
import HistorySearch from './ui/HistorySearch.vue'
import HistoryPages from './ui/HistoryPages.vue'
import { ArrowLeft, Bell, ChevronRight, FileText, UserRound, X } from 'lucide-vue-next'
import { auditActorName, auditOperationName, auditOperationResult, loadAuditEvents, AUDIT_FACE_READY } from '../lib/auditEvents'
import { description, changes, subject } from '../lib/audit-display'
import { diagnosticTime } from '../lib/diagnostic-time'
import { ROLE_KEY } from '../lib/http'

const props = defineProps({ rows: { type: Array, required: true }, selected: String })
const emit = defineEmits(['select'])
const admin = typeof localStorage !== 'undefined' && localStorage.getItem(ROLE_KEY) === 'admin'
const selected = computed(() => props.rows.find(row => row.eventId && row.eventId === props.selected)
  || (props.selected?.startsWith('row-') ? props.rows[Number(props.selected.slice(4))] : null))
const detail = ref(null)
const list = ref(null)
const timeline = ref([])
const progress = ref('')
const actor = row => auditActorName(row.username, row.role)
const time = row => diagnosticTime(row.timestamp, row.stampText) || '未记录'
const tone = row => {
  if (row.catalogFilter) return ''
  if (['failed','failure','denied','rejected'].includes(row.outcomeRaw) || row.expenseStatus === 'rejected') return 'blocked'
  if (['success','succeeded','completed'].includes(row.outcomeRaw)) return 'normal'
  return row.outcomeRaw === 'allowed' && auditOperationResult(row) !== '访问获准' ? 'normal' : ''
}
// Keep totals, paging, original order and export at event granularity. Only collapse
// adjacent automatic checks with a known common request and actor on this page.
const groups = computed(() => {
  const result = []
  props.rows.forEach((row, index) => {
    const previous = result.at(-1)
    const same = row.catalogFilter && previous?.row.catalogFilter &&
      previous.row.username === row.username && previous.row.action === row.action &&
      (row.catalogBatch ? previous.row.catalogBatch === row.catalogBatch :
        !previous.row.catalogBatch && row.requestId && previous.row.requestId === row.requestId)
    if (same) previous.entries.push({ row, index })
    else result.push({ row, index, entries: [{ row, index }] })
  })
  return result
})
const expanded = ref(new Set())
function toggle(group) {
  if (expanded.value.has(group.index)) {
    expanded.value.delete(group.index)
    if (group.entries.some(e => e.row === selected.value)) emit('select', '')
  } else expanded.value.add(group.index)
}
watch(() => props.rows, () => expanded.value.clear())
watch([selected, groups], () => {
  const group = groups.value.find(g => g.entries.some(e => e.row === selected.value))
  if (group) expanded.value.add(group.index)
}, { immediate:true })
const active = computed(() => selected.value || (props.selected === '' || groups.value[0]?.entries.length > 1 ? null : props.rows[0]))
const relatedPanel = ref(null)
const recentOnly = ref(false)
const pageSize = 5
const offset = ref(0)
const total = ref(0)
const oldest = ref(false)
const query = ref('')
const applied = ref('')
const busy = ref(false)
const relatedOptions = computed(() => {
  const row = active.value
  if (!row) return null
  if (row.document) return { document: row.document }
  if (row.confirmation) return { confirmation: row.confirmation }
  if (row.alertId) return { alert_id: row.alertId }
  if (row.traceId && row.resource) return { resource: row.resource, trace_id: row.traceId }
  if (/^(?:departments|job_roles):/.test(row.resource) || /^[0-9a-f]{32}$/i.test(row.resource)) {
    return { resource: row.resource }
  }
  return null
})
let controller
async function related(start = 0, term = applied.value, order = oldest.value) {
  controller?.abort()
  timeline.value = []
  progress.value = ''
  total.value = 0
  recentOnly.value = false
  busy.value = false
  if (!relatedOptions.value) return
  const { signal } = controller = new AbortController()
  applied.value = query.value = term
  oldest.value = order
  offset.value = start
  busy.value = true
  const view = await loadAuditEvents({ saved: true, ...relatedOptions.value,
    keyword: term, limit: pageSize, offset: start, oldest: order }, signal)
  if (signal.aborted) return
  busy.value = false
  recentOnly.value = !view.saved && (view.face === AUDIT_FACE_READY || view.face?.startsWith('empty'))
  if (view.face !== AUDIT_FACE_READY) {
    progress.value = view.face?.startsWith('empty') ? (term ? '没有匹配的操作，请清空搜索。' : '当前范围内没有相关记录') : '读取失败'
    return
  }
  const key = active.value.document ? 'document' : active.value.confirmation ? 'confirmation' : 'traceId'
  if (active.value[key] && view.rows.some(entry => entry[key] !== active.value[key])) {
    progress.value = '无法核对这次任务的操作记录。'
    return
  }
  offset.value = view.offset
  total.value = view.total
  timeline.value = view.rows
}
async function moveRelated(start) {
  const row = active.value
  await related(start)
  await nextTick()
  if (active.value !== row || busy.value) return
  relatedPanel.value?.focus({ preventScroll: true })
  relatedPanel.value?.scrollIntoView({ block: 'nearest' })
}
async function suggestRelated(term, signal) {
  const view = await loadAuditEvents({ saved: true, ...relatedOptions.value, keyword: term, limit: 20, oldest: oldest.value }, signal)
  if (view.face !== AUDIT_FACE_READY && !view.face?.startsWith('empty')) throw Error()
  const choices = new Map()
  const word = term.toLowerCase()
  for (const entry of view.rows) {
    if (entry.username?.toLowerCase().includes(word)) {
      choices.set(entry.username, { label: entry.username, category: '操作账号', value: entry.username })
    }
    if (entry.eventId?.toLowerCase().includes(word)) {
      choices.set(entry.eventId, { label: auditOperationName(entry), category: '操作记录', value: entry.eventId,
        detail: [actor(entry), time(entry), '尾号 ' + entry.eventId.slice(-8)].join(' · ') })
    }
  }
  return [...choices.values()]
}
watch(active, () => {
  query.value = applied.value = ''
  oldest.value = false
  related()
}, { immediate: true })
onUnmounted(() => controller?.abort())
async function open(row, index) {
  emit('select', row.eventId || 'row-' + index)
  await nextTick()
  detail.value?.focus({ preventScroll:true })
  detail.value?.scrollIntoView({ block: 'start' })
}
async function back() {
  const index = props.rows.indexOf(selected.value)
  emit('select', '')
  await nextTick()
  list.value?.querySelectorAll('[data-testid="audit-record"]')[index]?.focus()
}
</script>

<template>
  <div class="audit-split" :class="{ inspecting: selected, collapsed: !active }" @keydown.esc="back">
    <div class="audit-directory" ref="list" data-testid="audit-events-table">
      <template v-for="group in groups" :key="group.row.eventId || group.index">
        <UiButton v-if="group.entries.length > 1" custom-layout class="checks" :aria-expanded="expanded.has(group.index)"
          @click="toggle(group)">
          <strong>系统自动筛选 · 本页 {{ group.entries.length }} 条</strong>
          <small>{{ actor(group.row) }} · {{ time(group.row) }}</small>
          <span>{{ expanded.has(group.index) ? '收起' : '展开' }}</span>
        </UiButton>
        <UiButton custom-layout v-for="{ row, index:i } in group.entries" :key="row.eventId || i"
          v-show="group.entries.length === 1 || expanded.has(group.index)" type="button" data-testid="audit-record"
        :aria-pressed="row === active" @click="open(row,i)">
        <span class="icon"><component :is="row.alertId ? Bell : row.action === 'users:manage' ? UserRound : FileText" :size="18" /></span>
        <span class="main"><strong>{{ auditOperationName(row) }}</strong>
          <small v-if="row.document || row.confirmation || row.catalogFilter || row.alertId || row.outcomeRaw === 'denied' || row.action === 'users:manage' || row.action === 'audit:review' || row.action === 'resource:download' || row.action === 'resource:delete'" class="filename">{{ subject(row) }}</small>
          <small>{{ actor(row) }}{{ row.actorDepartments ? ' · ' + row.actorDepartments : '' }}</small>
        </span>
        <span class="end"><b :class="tone(row)">{{ auditOperationResult(row) }}</b><time>{{ time(row) }}</time></span>
        </UiButton>
      </template>
    </div>
    <section v-if="active" ref="detail" class="audit-detail-view" tabindex="-1" data-testid="audit-detail">
      <div class="heading"><strong>操作详情</strong>
        <UiButton custom-layout type="button" aria-label="返回操作记录" @click="back"><X class="close" :size="18" /><span class="return"><ArrowLeft :size="16" /> 返回操作记录</span></UiButton>
      </div>
      <h3><b :class="tone(active)">{{ auditOperationResult(active) }}</b>{{ auditOperationName(active) }}</h3>
      <div class="object"><FileText :size="17" />{{ subject(active) }}</div>
      <dl>
        <div><dt>操作人</dt><dd>{{ actor(active) }}</dd></div>
        <div><dt>所属部门</dt><dd>{{ active.actorDepartments || '未记录' }}</dd></div>
        <div><dt>时间</dt><dd>{{ time(active) }}</dd></div>
        <template v-if="active.alertId || Object.keys(active.before).length || changes(active.after, active.action) !== '未记录'">
          <div><dt>处理前</dt><dd>{{ changes(active.before, active.action) }}</dd></div>
          <div><dt>处理后</dt><dd>{{ changes(active.after, active.action) }}</dd></div>
        </template>
      </dl>
      <p v-if="description(active)" class="description">{{ description(active) }}</p>
      <RouterLink v-if="active.alertId && admin" class="link" :to="{name:'insights',query:{alert:active.alertId}}">
        <FileText :size="16" />查看异常记录<ChevronRight :size="15" />
      </RouterLink>
      <RouterLink v-if="active.traceId && admin" class="link" :to="{name:'traces',query:{trace:active.traceId,from:'audit'}}">
        <FileText :size="16" />查看任务经过<ChevronRight :size="15" />
      </RouterLink>
      <RouterLink v-if="active.reason==='audit_review_recorded'" class="link"
        :to="{ name:'audit-events', query:{ review:active.resource } }">查看原始操作和核实经过</RouterLink>
      <AuditReview v-else-if="active.eventId && ['users:manage','resource:download','resource:delete'].includes(active.action)
        && ['allowed','completed','succeeded'].includes(active.outcomeRaw) && active.reason!=='permission_granted'"
        :key="active.eventId" :item="active" :admin="admin" />
      <details :key="active.id"><summary>更多信息</summary>
        <small>记录编号　{{ active.eventId || '未记录' }}</small>
        <small v-if="active.reason.startsWith('expense_approval_') && /^[0-9a-f]{32}$/i.test(active.resource)">申请编号　{{ active.resource }}</small>
      </details>
      <section v-if="relatedOptions" :key="active.eventId" ref="relatedPanel" tabindex="-1" class="related" @keydown.esc.stop>
        <strong>{{ active.document ? '这份文档的操作记录' : active.traceId || active.confirmation ? '这次任务的处理经过' : '同一对象的操作记录' }}{{ total ? ' · ' + total + ' 条' : '' }}</strong>
        <small v-if="recentOnly">仅显示近期可查的操作。</small>
        <HistorySearch v-if="total > pageSize || applied || query" v-model="query" label="查找相关操作"
          placeholder="输入操作账号或记录编号" :suggest="suggestRelated" :applied="applied" :pending="busy"
          :context="String(oldest)" @search="related(0, $event)" @select="related(0, $event.value)" />
        <HistoryPages v-if="total > 1 || oldest" label="相关操作翻页" :oldest="oldest" :busy="busy"
          :size="pageSize" :offset="offset" :next="offset + pageSize < total ? offset + pageSize : null"
          @sort="related(0, applied, $event)" @move="moveRelated($event)" />
        <p v-if="busy" role="status">正在查找相关操作…</p>
        <p v-else-if="progress" role="status">{{ progress }}
          <UiButton custom-layout v-if="progress === '读取失败'" @click="related(offset)">重试</UiButton>
        </p>
        <div v-for="entry in timeline" :key="entry.id" class="timeline-item">
          <span>{{ auditOperationName(entry) }} · {{ actor(entry) }}<small>{{ entry.version ? '第 ' + entry.version + ' 版 · ' : '' }}{{ auditOperationResult(entry) }}</small></span>
          <time>{{ time(entry) }}</time>
        </div>
      </section>
    </section>
  </div>
</template>

<style scoped>
.audit-split { display:grid; grid-template-columns:1fr 1fr; gap:14px; min-width:0; align-items:start; font-size:14px; }
.audit-split.collapsed { grid-template-columns:minmax(0,1fr); }
.audit-directory, .audit-detail-view { min-width:0; border:1px solid var(--border-1); border-radius:14px; background:var(--surface-1,#fff); padding:10px; }
.audit-directory { max-height:max(490px,65dvh); overflow-y:auto; }
button { border:0; background:transparent; font:inherit; color:var(--accent); cursor:pointer; }
.audit-directory button { display:grid; grid-template-columns:auto minmax(0,1fr) auto; align-items:center; gap:10px; text-align:left; padding:14px 10px; color:var(--text-1); width:100%; border-bottom:1px solid var(--border-1); }
.audit-directory button.checks { grid-template-columns:minmax(0,1fr) auto; overflow-wrap:anywhere; background:var(--surface-3); }
.checks small { grid-column:1; }
.checks span { grid-column:2; grid-row:1/3; color:var(--accent); }
.audit-directory button:hover { background:var(--surface-3); }
.audit-directory button[aria-pressed=true] { border-radius:8px; box-shadow:inset 3px 0 var(--accent); background:#eaf2ff; }
.icon { display:grid; place-items:center; height:34px; width:34px; border-radius:50%; background:#f4f8ff; color:var(--accent); }
.main,.end { display:grid; gap:6px; overflow-wrap:anywhere; }
.end { justify-items:end; }
.filename { white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.main { min-width:0; grid-template-columns:minmax(0,1fr); }
small,time,dt { color:var(--text-2); font-size:13px; line-height:1.45; }
time { font-size:12px; }
b { font-size:12px; color:#435779; background:#eff3fa; border-radius:7px; padding:4px 8px; }
.normal { background:#e1f6ee; color:#05634b; }
.blocked { background:#ffecec; color:#a82b31; }
.audit-detail-view { padding:18px 20px; overflow-wrap:anywhere; scroll-margin-top:80px; }
.audit-detail-view:focus { outline:none; }
.heading, h3, .link, .object, .related .timeline-item { display:flex; align-items:center; gap:10px; }
.heading { justify-content:space-between; font-size:16px; }
.heading button { display:flex;align-items:center;min-height:34px; }
h3 { font-size:19px; margin:12px 0; flex-wrap:wrap; }
.object,summary { background:#f2f6fe; border-radius:8px; padding:12px; }
.object svg { flex-shrink:0; }
dl { margin:8px 0; }
dl div { display:grid; grid-template-columns:26% 1fr; gap:12px; padding:12px 0; border-bottom:1px solid var(--border-1); }
dd { margin:0; }
.link { width:fit-content; text-decoration:none; margin:15px auto; border:1px solid var(--accent); border-radius:8px; padding:10px 18px; color:var(--accent); }
.description { line-height:1.6; color:var(--text-2); }
details { margin-top:15px; }
summary { cursor:pointer; }
details small, .related small { display:block; margin-top:6px; }
.related :deep(.history-search) { margin-top: 12px; }
.related { scroll-margin-block: 80px 96px; border-top:1px solid var(--border-1); padding-top:15px; margin-top:16px; }
.related .timeline-item { padding:12px 0 0; align-items:start; }
.related .timeline-item:before { content:''; width:8px; height:8px; border-radius:50%; background:var(--accent); flex:none; margin-top:6px; }
.related time { margin-left:auto; flex-shrink:0; }
.return { display:none; }
@media(max-width:800px) {
 .audit-split { grid-template-columns:minmax(0,1fr); }
 .audit-directory { max-height:none; padding:3px; }
 .audit-directory button { padding:12px 6px; grid-template-columns:1fr auto; gap:5px; }
 .icon,.inspecting .audit-directory,.audit-split:not(.inspecting) .audit-detail-view,.heading strong,.heading .close { display:none; }
 .audit-directory button[aria-pressed=true] { box-shadow:none; background:none; }
 .audit-detail-view { padding:12px; }
 .return { display:flex; align-items:center; gap:8px; min-height:40px; }
 .related time { max-width:82px; }
}
</style>
