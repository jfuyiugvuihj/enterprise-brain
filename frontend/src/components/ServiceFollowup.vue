<script setup>
import { UiButton } from './ui'
import RecordFinder from './ui/RecordFinder.vue'
import { diagnosticTime } from '../lib/diagnostic-time'
import { onMounted, onUnmounted, ref } from 'vue'
import { ChevronRight, RefreshCw, TriangleAlert, CircleCheck } from 'lucide-vue-next'
import { formatStamp, readableAlertMessage } from '../lib/alerts'
import { http } from '../lib/http'

const props = defineProps({ inspectionsOnly:Boolean, inspections:Boolean })
const tasks = ref([])
const taskFailed = ref(false)
const taskBusy = ref(false)
let sequence = 0
async function loadTasks() {
  if (!props.inspections) return
  const id = ++sequence
  taskBusy.value = true
  try {
    const { data } = await http.get('/alerts/tasks')
    if (sequence !== id) return
    tasks.value = data.items.map(row => ({ ...row,
      message:readableAlertMessage(row.message), date:diagnosticTime(row.at) || formatStamp(row.at) }))
    taskFailed.value = false
  } catch {
    if (sequence === id) { tasks.value = []; taskFailed.value = true }
  } finally { if (sequence === id) taskBusy.value = false }
}
const stageLabels = { replace_owner:'待重新指派', replace_reviewer:'待改选复核人', handling:'待我处理', returned:'退回补充', review:'待我复核' }
const describeTask = row => ({id:row.id, label:row.message, category:stageLabels[row.stage],
  detail:[row.actor,row.date,'编号 '+row.id].join(' · ')})
const rows = ref([])
const busy = ref(false)
const failed = ref(false)
async function refresh() {
  if (busy.value) return
  busy.value = true
  failed.value = false
  try {
    const { data } = await http.get('/operations/incidents')
    if (!Array.isArray(data?.incidents)) throw new Error()
    rows.value = data.incidents
  } catch {
    rows.value = []
    failed.value = true
  } finally {
    busy.value = false
  }
}
function describeIssue(row) {
  return { id: row.id, label: row.recovered_at ? row.message.replace(/持续异常$/, '') : row.message,
    detail: [row.created_at?.slice(0,16), row.assignee || '管理员跟进'].join(' · '),
    category: row.recovered_at ? '恢复待复核' : '仍有异常' }
}
const reviews = ref([])
const reviewFailed = ref(false)
const reviewBusy = ref(false)
const describeReview = row => ({ id: row.event_id, label: row.title, category: row.actor,
  detail: diagnosticTime(row.created_at) + ' · 尾号 ' + row.event_id.slice(-8), keywords: row.event_id })
let latestRead = 0
async function refreshReviews() {
  const id = ++latestRead
  reviewBusy.value = true
  try {
    const { data } = await http.get('/audit/reviews')
    if (!Array.isArray(data.items)) throw Error()
    if (id === latestRead) {
      reviews.value = data.items
      reviewFailed.value = false
    }
  } catch {
    if (id === latestRead) { reviews.value = []; reviewFailed.value = true }
  } finally {
    if (id === latestRead) reviewBusy.value = false
  }
}
onMounted(() => {
  loadTasks()
  window.addEventListener('focus', loadTasks)
  if (props.inspectionsOnly) return
  refresh()
  refreshReviews()
  window.addEventListener('focus', refreshReviews)
  window.addEventListener('audit-review-changed', refreshReviews)
})
onUnmounted(() => {
  window.removeEventListener('focus', loadTasks)
  window.removeEventListener('focus', refreshReviews)
  window.removeEventListener('audit-review-changed', refreshReviews)
})
defineExpose({ refresh })
</script>

<template>
  <section v-if="taskFailed || tasks.length" class="service-followup" data-testid="inspection-tasks">
    <div class="heading">
      <strong>{{taskFailed?'暂时读不到巡检待办':'我的巡检待办（'+tasks.length+'）'}}</strong>
      <UiButton size="sm" variant="ghost" type="button" :disabled="taskBusy" @click="loadTasks"><template #icon><RefreshCw :size="15" /></template>{{taskBusy?'更新中':'更新'}}</UiButton>
    </div>
    <RecordFinder v-slot="{rows:found}" :items="tasks" :describe="describeTask" chronological
      label="查找巡检待办" placeholder="异常名称、人员、编号或日期">
      <div class="issues">
        <RouterLink v-for="row in found" :key="row.id" :to="{name:'insights',query:{alert:row.id,from:'todo'}}">
          <TriangleAlert :size="16" class="warning" />
          <span>{{row.message}}<small>{{[row.date, row.actor].filter(Boolean).join(' · ')}}</small></span>
          <b>{{stageLabels[row.stage]}}</b><ChevronRight :size="16" />
        </RouterLink>
      </div>
    </RecordFinder>
  </section>
  <section v-if="reviewFailed || reviews.length" class="service-followup" data-testid="review-followup">
    <div class="heading">
      <strong>{{ reviewFailed ? '暂时读不到核实待办' : '操作待核实（' + reviews.length + '）' }}</strong>
      <UiButton size="sm" variant="ghost" type="button" :disabled="reviewBusy" @click="refreshReviews"><template #icon><RefreshCw :size="15" /></template>{{ reviewBusy ? '更新中' : '更新' }}</UiButton>
    </div>
    <RecordFinder v-slot="{rows: found}" :items="reviews" :describe="describeReview" chronological label="查找核实待办" placeholder="操作、账号、日期或记录编号">
      <div class="issues">
        <RouterLink v-for="row in found" :key="row.event_id" :to="{name:'audit-events',query:{review:row.event_id}}">
          <TriangleAlert :size="18" class="warning" />
          <span>{{ row.title }}<small>{{ row.actor }} · {{ diagnosticTime(row.created_at) }} · 尾号 {{ row.event_id.slice(-8) }}</small></span>
          <b>查看操作</b><ChevronRight :size="16" />
        </RouterLink>
      </div>
    </RecordFinder>
  </section>
  <section v-if="failed || rows.length" class="service-followup" data-testid="service-followup">
    <div class="heading">
      <strong>{{ failed ? '暂时读不到系统待办' : '需要跟进的系统问题（' + rows.length + '）' }}</strong>
      <UiButton size="sm" variant="ghost" type="button" :disabled="busy" @click="refresh">
        <template #icon><RefreshCw :size="15" /></template>{{ busy ? '更新中' : failed ? '重试' : '更新' }}
      </UiButton>
    </div>
    <RecordFinder v-slot="{ rows: found }" :items="rows" :describe="describeIssue" chronological
      label="查找系统待办" placeholder="问题、负责人或日期">
    <div class="issues">
      <RouterLink v-for="row in found" :key="row.id" :to="{name:'insights', query:{alert:String(row.id)}}">
        <CircleCheck v-if="row.recovered_at" :size="18" class="ok" />
        <TriangleAlert v-else :size="18" class="warning" />
        <span>{{ row.recovered_at ? row.message.replace(/持续异常$/, '') : row.message }}<small>{{ row.created_at?.slice(0,16) }} · {{ row.assignee ? '交给我处理' : '管理员跟进' }}</small></span>
        <b>{{ row.recovered_at ? '恢复待复核' : '查看详情' }}</b>
        <ChevronRight :size="16" />
      </RouterLink>
    </div>
    </RecordFinder>
  </section>
</template>

<style scoped>
.service-followup { background:var(--surface-1,#fff); border:1px solid var(--border-1); border-radius:14px; padding:10px 16px; margin:0 0 12px; font-size:14px; }
.heading, button, a { display:flex; align-items:center; gap:8px; }
.heading { justify-content:space-between; }
button, a { color:var(--accent); cursor:pointer; text-decoration:none; }
button { background:none; border:none; min-height:40px; font-size:14px; }
.issues { max-height: min(38dvh,340px); overflow:auto; }
a { border-top:1px solid var(--border-1); min-height:48px; padding:10px 0; }
a:hover { background:var(--surface-3); }
span { overflow-wrap:anywhere; min-width:0; flex:1; color:var(--text-1); }
small { display:block; font-size:12px; margin-top:5px; color:var(--text-2); }
b { font-weight:500; font-size:13px; }
.warning { color:#bc5404; }
.ok { color:var(--success); }
@media (max-width:480px) { .service-followup { padding:6px 10px; } a { gap:4px; } b { max-width:5em; } }
</style>
