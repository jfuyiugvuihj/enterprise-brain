<script>
export default { name: 'TracePanel' }
</script>

<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  RUNS_FACE_LOADING,
  cellKind,
  durationText,
  eventCountNote,
  ledgerBlankView,
  ledgerIdleView,
  loadRunRoster,
  loadTraceEvents,
  loadTraceLedger,
  missingStageNote,
  runsBlankView,
  traceBlankView,
  traceIdleView,
} from '../lib/traces'
import { UiButton, UiEmptyState, UiErrorState, UiLoadingState, UiTable } from './ui'
import TraceTaskList from './TraceTaskList.vue'
import HistorySearch from './ui/HistorySearch.vue'
import HistoryPages from './ui/HistoryPages.vue'
import TraceTaskOverview from './TraceTaskOverview.vue'
import { taskSummary, taskStates } from '../lib/trace-task'
import { readBackendSession } from '../lib/sessions'
import { diagnosticTime } from '../lib/diagnostic-time'
import { operationTimes } from '../lib/operation-times'
import { http, ROLE_KEY, USER_KEY } from '../lib/http'
import CalculationRuns from './CalculationRuns.vue'
import RetrievalComparison from './RetrievalComparison.vue'

const route = useRoute()
const router = useRouter()

function traceIdFromAddress() {
  const raw = route?.query?.trace
  return typeof raw === 'string' ? raw.trim() : ''
}

/** 甲那一格：运行清单。 */
const roster = ref(runsBlankView())
/** 乙那一格：一条运行的事件回放。 */
const eventCell = ref(traceIdleView())
/** 丙那一格：同一条运行的分段账。 */
const ledgerCell = ref(ledgerIdleView())

const picked = ref(traceIdFromAddress())
const directId = ref('')
const traceInput = ref('')
const taskTerm = ref('')
const taskOffset = ref(0)
const taskOldest = ref(false)
const taskState = ref('')
const taskSize = 8
function taskParams(q, offset, limit) {
  return { q, offset, limit, state: taskState.value, oldest: taskOldest.value, tz: -new Date().getTimezoneOffset() }
}
async function suggestTasks(q, signal) {
  const view = await loadRunRoster(taskParams(q, 0, 6), signal)
  if (!['ready', 'empty'].includes(cellKind(view))) throw Error('暂时无法查找')
  return view.rows.map(row => ({ id: row.traceId, label: row.summary.title,
    detail: [row.summary.startedAt, row.summary.owner, taskStates[row.summary.state]].filter(Boolean).join(' · ') }))
}
function clearSelection() {
  if (!picked.value) return
  const query = { ...route?.query }
  delete query.trace
  picked.value = ''
  loadDetail('')
  router?.replace({ query })
}
const taskList = ref(null)
async function returnToTasks() {
  const row = taskList.value?.querySelector('.trace-list__row[aria-pressed="true"]')
  clearSelection()
  await nextTick()
  const target = row?.isConnected ? row : taskList.value?.querySelector('h3')
  target?.focus({ preventScroll: true })
  target?.scrollIntoView({ block: 'center' })
}
function findTasks(q = taskTerm.value, offset = 0) {
  clearSelection()
  taskOffset.value = offset
  taskTerm.value = traceInput.value = q
  loadRoster()
}
const detailHeading = ref(null)
const sourceSession = ref('')
const showCalculation = ref(false)
const showSourceComparison = ref(false)
const canInspect = typeof localStorage !== 'undefined' && localStorage.getItem(ROLE_KEY) === 'admin'
const listedCount = ref(0)
const previewBusy = ref(false)
const taskPreviews = ref({})
const taskBatch = 6

let rosterToken = 0
let detailToken = 0

const rosterKind = computed(() => cellKind(roster.value))
const eventKind = computed(() => cellKind(eventCell.value))
const ledgerKind = computed(() => cellKind(ledgerCell.value))
const rosterLoading = computed(() => rosterKind.value === 'loading')
const runRows = computed(() => (rosterKind.value === 'ready' ? roster.value.rows : []))
const eventRows = computed(() => eventKind.value === 'ready' ? eventCell.value.events.map(event => ({
  ...event,
  stampText: diagnosticTime(event.timestampMs, event.stampText),
})) : [])
const stageRows = computed(() => (ledgerKind.value === 'ready' ? ledgerCell.value.rows : []))
const eventNote = computed(() => eventCountNote(eventCell.value))
const selectedTask = computed(() => ({
  ...taskSummary(eventCell.value),
  owner: runRows.value.find(row => row.traceId === picked.value)?.summary?.owner || '',
}))
const times = computed(() => operationTimes(eventRows.value))
const confirmation = ref(null)
const selectedElapsed = computed(() => runRows.value.find(row => row.traceId === picked.value)?.endToEndMs ?? times.value.elapsed)
const stages = computed(() => [
  ['模型排队', times.value.queue], ['查找资料', times.value.search], ['生成回答', times.value.generation],
  ['等待确认', confirmation.value?.elapsed], ['导出报告', times.value.export],
])
const sourceOverview = computed(() => route?.query?.from === 'slo')
const fromAudit = computed(() => route?.query?.from === 'audit')
const fromLink = computed(() => sourceOverview.value || fromAudit.value)
const backToOverview = computed(() => {
  const query = { ...route.query }
  delete query.trace
  delete query.from
  return { name:'slo', query }
})
const listedTasks = computed(() => {
  if (roster.value.scope === 'persisted') return runRows.value
  const batch = runRows.value.slice(0, listedCount.value)
  if (fromLink.value && picked.value) {
    const target = runRows.value.find(row => row.traceId === picked.value)
    if (target && !batch.includes(target)) batch.push(target)
    if (!target && eventKind.value === 'ready') {
      batch.push({ traceId: picked.value, summary: selectedTask.value, endToEndMs: selectedElapsed.value })
    }
  }
  return batch.map(row => ({
    ...row,
    summary: row.summary || taskPreviews.value[row.traceId] || null,
  })).sort((first, second) => {
    if (fromLink.value && first.traceId !== second.traceId) {
      if (first.traceId === picked.value) return -1
      if (second.traceId === picked.value) return 1
    }
    return (second.summary?.startedMs ?? -1) - (first.summary?.startedMs ?? -1)
  })
})
const ledgerNote = computed(() => missingStageNote(ledgerCell.value.missing))
const eventColumns = [
  { key: 'stampText', label: '时间', formatter: value => value || '时间未记录' },
  { key: 'eventLabel', label: '发生了什么' },
  { key: 'statusLabel', label: '状态' },
]

const stageColumns = [
  { key: 'label', label: '步骤' },
  { key: 'totalMs', label: '用时', formatter: durationText },
]

async function loadMoreTasks() {
  if (previewBusy.value) return
  const mine = rosterToken
  const batch = runRows.value.slice(listedCount.value, listedCount.value + taskBatch)
  if (!batch.length) return
  listedCount.value += batch.length
  const missing = batch.filter(row => !row.summary)
  if (!missing.length) return
  previewBusy.value = true
  const previews = await Promise.all(missing.map(async row => [
    row.traceId, taskSummary(await loadTraceEvents(row.traceId)),
  ]))
  if (mine !== rosterToken) return
  taskPreviews.value = { ...taskPreviews.value, ...Object.fromEntries(previews) }
  previewBusy.value = false
}

async function pickTask(id) {
  if (!id?.trim()) return
  adoptRun(id)
  await nextTick()
  detailHeading.value?.focus({ preventScroll: true })
  if (window.matchMedia('(max-width: 900px)').matches) {
    detailHeading.value?.closest('section')?.scrollIntoView({ block: 'start' })
  } else detailHeading.value?.scrollIntoView({ block: 'nearest' })
}

async function loadRoster() {
  const mine = ++rosterToken
  roster.value = runsBlankView(RUNS_FACE_LOADING)
  listedCount.value = 0
  taskPreviews.value = {}
  previewBusy.value = false
  const next = await loadRunRoster(taskParams(taskTerm.value, taskOffset.value, taskSize))
  if (mine !== rosterToken) return
  roster.value = next
  if (next.scope === 'persisted') listedCount.value = next.rows.length
  else void loadMoreTasks()
}

async function loadDetail(traceId) {
  const mine = ++detailToken
  sourceSession.value = ''
  if (!traceId) {
    eventCell.value = traceIdleView()
    ledgerCell.value = ledgerIdleView()
    return
  }
  eventCell.value = traceBlankView(RUNS_FACE_LOADING)
  ledgerCell.value = ledgerBlankView(RUNS_FACE_LOADING)
  // 同一枚编号各发一发，各归各的脸：乙问不出不拖累丙，丙缺样本也不替乙说「没有」。
  confirmation.value = null
  if (canInspect) {
    http.get('/operations/wait/' + encodeURIComponent(traceId)).then(({ data }) => {
      if (mine === detailToken) confirmation.value = data.confirmation
    }).catch(() => { if (mine === detailToken) confirmation.value = { failed: true } })
  }
  const ledgerJob = loadTraceLedger(traceId)
  const eventView = await loadTraceEvents(traceId)
  if (mine !== detailToken) return
  eventCell.value = eventView
  if (fromLink.value && window.matchMedia('(max-width: 900px)').matches) {
    nextTick(() => detailHeading.value?.closest('section')?.scrollIntoView({ block: 'start' }))
  }
  const { sessionOwner, sessionId } = taskSummary(eventView)
  if (sessionId && sessionOwner && sessionOwner === localStorage.getItem(USER_KEY)) {
    void readBackendSession(sessionId).then(session => {
      if (mine === detailToken && session.outcome === 'found') sourceSession.value = sessionId
    })
  }
  const ledgerView = await ledgerJob
  if (mine !== detailToken) return
  ledgerCell.value = ledgerView
}

// 地址是真相：从侧栏进来、从 ?trace=<编号> 深链进来、后退回上一枚运行，选中的都跟着地址走。
// 写法逐字照 ChatPanel.vue:333 那一枚 watch：地址里那一格是主，屏上选中的是影。
watch(() => route?.query?.trace, () => {
  const next = traceIdFromAddress()
  if (next === picked.value) return
  picked.value = next
  loadDetail(next)
})

function adoptRun(traceId) {
  const next = typeof traceId === 'string' ? traceId.trim() : ''
  picked.value = next
  if (next && traceIdFromAddress() !== next) {
    router?.replace({ query: { ...route?.query, trace: next } })
  }
  loadDetail(next)
}

onMounted(() => {
  loadRoster()
  if (picked.value) loadDetail(picked.value)
})

onUnmounted(() => {
  // 离开这一屏就把两枚号都作废：迟到的回包不许画到别的屏上。
  rosterToken += 1
  detailToken += 1
})
</script>

<template>
  <div class="panel-shell admin-workspace trace-workspace" data-testid="trace-panel" :data-face="roster.face">
    <UiButton custom-layout v-if="fromAudit" type="button" class="back-overview" @click="router.back()">← 返回操作记录</UiButton>
    <RouterLink v-if="sourceOverview" class="back-overview" :to="backToOverview">← 返回系统运行概览</RouterLink>
    <header class="diagnostic-intro">
      <div>
        <h2>这次任务卡在哪？</h2>
        <p>从列表选一条任务，查看做到哪一步、为什么停下。</p>
      </div>
      <UiButton label="刷新任务" variant="secondary" size="sm" :loading="rosterLoading"
        data-testid="reload-runs" @click="loadRoster" />
    </header>

    <div class="trace-workspace__columns">
      <section ref="taskList" class="panel-card trace-workspace__list" data-testid="runs-cell" :data-face="roster.face">
        <div class="trace-workspace__list-header">
          <h3 tabindex="-1">任务列表</h3>
          <details v-if="roster.face !== 'denied' && roster.face !== 'unauthorized'" class="trace-workspace__lookup">
            <summary>按完整编号打开</summary>
            <form class="trace-lookup" @submit.prevent="pickTask(directId)">
              <input v-model="directId" aria-label="任务编号" placeholder="粘贴完整任务编号" maxlength="200" />
              <UiButton type="submit" label="打开任务" variant="primary" :disabled="!directId.trim()" />
            </form>
          </details>
        </div>
        <template v-if="roster.scope !== 'process' && !['denied', 'unauthorized'].includes(roster.face)">
          <HistorySearch v-model="traceInput" label="查找任务" placeholder="发起人、任务或日期"
            :applied="taskTerm" :pending="rosterLoading" :suggest="suggestTasks" :context="taskState + taskOldest"
            @select="pickTask($event.id)" @search="findTasks($event)" />
          <div class="task-controls">
            <select v-model="taskState" aria-label="按任务状态筛选" :disabled="rosterLoading" @change="findTasks(traceInput)">
              <option value="">全部状态</option>
              <option v-for="state in ['completed','pending','failed','cancelled','rejected']" :key="state" :value="state">{{ taskStates[state] }}</option>
            </select>
            <HistoryPages label="任务翻页" :offset="taskOffset" :size="taskSize" :next="roster.next" :busy="rosterLoading"
              :oldest="taskOldest" @move="findTasks(taskTerm, $event)" @sort="taskOldest = $event; findTasks(traceInput)" />
          </div>
          <UiButton custom-layout v-if="taskState || taskOldest" class="task-reset" type="button" :disabled="rosterLoading"
            @click="taskState = ''; taskOldest = false; findTasks('')">清空筛选{{ taskTerm ? ' · ' + taskTerm : '' }}</UiButton>
        </template>
        <UiLoadingState v-if="rosterKind === 'loading'" label="正在读取任务列表" data-testid="runs-loading" />
        <UiErrorState v-else-if="rosterKind === 'failure'" :title="roster.title" :description="roster.description"
          :retryable="roster.retryable" data-testid="runs-failure" @retry="loadRoster" />
        <UiEmptyState v-else-if="rosterKind === 'empty'" :title="taskTerm || taskState || taskOffset ? '没有匹配的任务' : '暂无任务记录'"
          description="如果已有任务编号，可在上方按编号打开记录。" data-testid="runs-empty" />
        <template v-else>
          <p v-if="roster.scope === 'process'" class="trace-workspace__note">仅显示本次服务启动后的记录。</p>
          <TraceTaskList :remote="roster.scope === 'persisted'" :items="listedTasks" :picked="picked" :loading-more="previewBusy" :more="listedCount < runRows.length"
            @pick="pickTask" @more="loadMoreTasks" />
        </template>
      </section>

      <section class="panel-card trace-workspace__detail" :class="{ 'trace-workspace__detail--picked': picked }"
        data-testid="events-cell" :data-face="eventCell.face">
        <div class="task-heading">
          <h3 ref="detailHeading" tabindex="-1">这次任务发生了什么</h3>
          <UiButton v-if="picked" size="sm" variant="ghost" @click="returnToTasks">返回任务列表</UiButton>
        </div>
        <UiLoadingState v-if="eventKind === 'loading'" label="正在读取任务经过" data-testid="events-loading" />
        <UiEmptyState v-else-if="eventKind === 'idle'" title="先选一条任务"
          description="选择后，这里会显示任务结果、失败原因和处理经过。" data-testid="events-idle" />
        <UiEmptyState v-else-if="eventKind === 'empty'" title="没找到这条任务的经过"
          description="核对任务编号，或从任务列表选一条记录。" data-testid="events-absent" />
        <UiErrorState v-else-if="eventKind === 'failure'" :title="eventCell.title" :description="eventCell.description"
          :retryable="eventCell.retryable" data-testid="events-failure" @retry="loadDetail(picked)" />
        <template v-else>
          <div v-if="canInspect" class="operations-times" data-testid="operation-times">
            <div v-for="[label, value] in stages" :key="label">
              {{ label }}
              <strong>{{ label === '等待确认' && confirmation?.failed ? '读取失败'
                : label === '等待确认' && confirmation?.waiting ? '等待中'
                : value == null ? '未记录' : durationText(value) }}</strong>
            </div>
            <small>只显示本次请求记录的用时。同类步骤累计，部分时间可能重叠，确认前的等待单列，不计入继续执行的用时。</small>
            <UiButton custom-layout v-if="fromAudit" type="button" class="back-overview mobile-back" @click="router.back()">返回操作记录</UiButton>
            <RouterLink v-if="sourceOverview" :to="backToOverview">返回系统运行概览</RouterLink>
          </div>
          <TraceTaskOverview :task="selectedTask" :elapsed="selectedElapsed" />
          <RouterLink v-if="sourceSession" class="trace-workspace__session"
            :to="{ name: 'chat', query: { session: sourceSession } }">返回原对话</RouterLink>
          <p class="trace-workspace__id">任务编号 {{ picked }}</p>
          <details :key="picked" class="trace-workspace__disclosure">
            <summary>查看完整记录</summary>
            <p class="demo-note" data-testid="events-count">{{ eventNote }}</p>
            <UiTable :columns="eventColumns" :rows="eventRows" row-key="sequence" aria-label="任务完整记录" data-testid="events-table">
              <template #cell-eventLabel="{ value, row }">
                <span>
                  {{ row.toolLabel || value }}
                  <template v-if="row.statusRaw === 'failed' && row.failureReason"> · {{ row.failureReason }}</template>
                </span>
              </template>
            </UiTable>
          </details>
        </template>
        <details v-if="picked" :key="'ledger-' + picked" class="trace-workspace__disclosure" data-testid="ledger-cell" :data-face="ledgerCell.face">
          <summary>查看每步用时</summary>
          <UiLoadingState v-if="ledgerKind === 'loading'" label="正在读取每步用时" data-testid="ledger-loading" />
          <UiEmptyState v-else-if="['idle', 'empty'].includes(ledgerKind)" :title="ledgerCell.title"
            :description="ledgerCell.description" data-testid="ledger-empty" />
          <UiErrorState v-else-if="ledgerKind === 'failure'" :title="ledgerCell.title" :description="ledgerCell.description"
            :retryable="ledgerCell.retryable" data-testid="ledger-failure" @retry="loadDetail(picked)" />
          <template v-else>
            <p v-if="ledgerNote" class="demo-note" data-testid="ledger-note">{{ ledgerNote }}</p>
            <UiTable :columns="stageColumns" :rows="stageRows" row-key="stageKey" aria-label="任务每步用时" data-testid="ledger-table" />
          </template>
        </details>
      </section>
    </div>
    <template v-if="canInspect && ['ready', 'empty'].includes(rosterKind)">
      <details v-if="picked && eventKind === 'ready'" class="panel-card trace-workspace__disclosure"
        @toggle="showCalculation = $event.currentTarget.open">
        <summary>查看怎么算出结果的</summary>
        <CalculationRuns v-if="showCalculation" :trace-id="picked" />
      </details>
      <details class="panel-card trace-workspace__disclosure" @toggle="showSourceComparison = $event.currentTarget.open">
        <summary>对比能找到哪些资料</summary>
        <RetrievalComparison v-if="showSourceComparison" />
      </details>
    </template>
  </div>
</template>

<style scoped>
button.back-overview { background:none; border:none; cursor:pointer; padding:0; min-height:36px; grid-column:1/-1; text-align:left; }
.back-overview, .operations-times a { color:var(--accent); font-weight:600; text-decoration:none; }
.operations-times { display:grid; grid-template-columns:repeat(auto-fit,minmax(100px,1fr)); gap:8px; margin:12px 0 20px; font-size:14px; }
.operations-times div { background:#f0f5ff; border-radius:10px; padding:10px; }
.operations-times strong { display:block; margin-top:7px; }
.operations-times small { grid-column:1/-1; color:#536782; line-height:1.6; font-size:13px; }
.operations-times a { grid-column:1/-1; }
@media (min-width:901px) { .operations-times a, .mobile-back { display:none; } }
.trace-workspace .diagnostic-intro { display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px; }
.trace-workspace { grid-template-columns: minmax(0, 1fr); }
.trace-workspace__columns { display: grid; grid-template-columns: minmax(0, 4fr) minmax(0, 5fr); gap: 14px; align-items: start; }
.trace-workspace__list, .trace-workspace__detail { display: grid; gap: 14px; min-width: 0; overflow-wrap: anywhere; }
.trace-workspace h3 { margin: 0; }
.task-heading { display: flex; align-items: center; flex-wrap: wrap; gap: 4px; justify-content: space-between; }
.task-heading .ui-button { color: var(--accent); min-height: 44px; padding-inline: 4px; }
.trace-workspace h3:focus-visible { outline: 2px solid var(--accent); outline-offset: 3px; border-radius: 4px; }
.trace-workspace__detail { scroll-margin-top: 10px; }
.trace-workspace__list-header { display: flex; justify-content: space-between; align-items: baseline; flex-wrap: wrap; gap: 10px; }
.trace-workspace__lookup { flex: 0 1 auto; min-width: 0; }
.trace-workspace__lookup[open] { flex-basis: 100%; }
.trace-workspace__lookup > summary, .trace-workspace__disclosure > summary {
  padding-block: 8px; cursor: pointer; font-weight: 600; color: var(--accent);
}
.trace-workspace__disclosure > summary:focus-visible, .trace-workspace__lookup > summary:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}
.task-controls { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.task-controls select, .trace-lookup input { min-height: 44px; min-width: 0; border-radius: 9px; color: var(--ink); font: inherit; font-size: 14px; background: var(--surface-1); border: 1px solid var(--line-strong); padding: 6px; }
.task-reset { overflow-wrap: anywhere; background: transparent; border: none; color: #2059da; padding: 10px 0; }
.trace-lookup { display: flex; flex-wrap: wrap; gap: 10px; align-items: end; padding-top: 8px; }
.trace-workspace__note { color: var(--text-2); margin: 0; font-size: var(--t-sm); }
.trace-lookup :deep(.ui-button) { min-height: 44px; white-space: nowrap; }
.trace-workspace__detail h3 { scroll-margin-top: 16px; }
.trace-workspace__session {
  width: fit-content;
  padding: 8px 12px;
  border-radius: 7px;
  color: var(--text-invert);
  background: var(--accent);
  font-size: 14px;
  font-weight: 600;
}
.trace-workspace__session:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.trace-workspace__id { overflow-wrap: anywhere; color: var(--text-2); }
@media (max-width: 900px) {
  .trace-workspace__columns { grid-template-columns: minmax(0, 1fr); }
  /* 给加载中的详情预留一屏，让手机选中任务后能立即对齐标题。 */
  .trace-workspace__detail--picked { min-height: calc(100dvh - 120px); align-content: start; }
}
</style>
