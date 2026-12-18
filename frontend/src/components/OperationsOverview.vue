<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Users, ClipboardList, CircleCheck, TriangleAlert, ChevronRight, RefreshCw, Box, Database, Folder, ListOrdered, Settings, Cpu, MemoryStick, HardDrive, Monitor } from 'lucide-vue-next'
import { http } from '../lib/http'
import { durationText } from '../lib/traces'
import { UiButton, UiLoadingState } from './ui'

import ServiceFollowup from './ServiceFollowup.vue'
const followup = ref(null)
const route = useRoute()
const router = useRouter()
const periods = [1, 7, 30]
const days = computed(() => periods.includes(Number(route?.query.days)) ? Number(route.query.days) : 1)
const chosen = computed(() => route?.query.show === 'longest' ? 'longest' : 'issues')
const results = ref(null)
const system = ref(null)
const activityState = ref('loading')
const systemState = ref('loading')
const activity = computed(() => results.value?.activity)
const busy = computed(() => [activityState.value, systemState.value].includes('loading'))
const rows = computed(() => activity.value?.[chosen.value] || [])
const comparison = computed(() => {
  const a = activity.value
  if (!a?.timed) return ''
  const prior = a.previous
  if (!prior?.timed) return '上一时段没有可比较的耗时。'
  const period = days.value === 1 ? '昨天同期' : '前' + days.value + '天同一时段'
  const diff = a.mean_ms - prior.mean_ms
  const change = diff === 0 ? '持平' : (diff > 0 ? '多用 ' : '少用 ') + durationText(Math.abs(diff))
  return '比' + period + '（' + prior.timed + '次）平均' + change + '。任务类型不同也会影响用时。'
})
const lanes = { resumed: '确认后继续执行', qa: '知识问答', chat: '日常对话', analysis: '数据分析', report: '生成报告' }
const states = { completed: '已完成', failed: '失败', timeout: '超时' }
const readings = [['cpu','处理器',Cpu], ['memory','内存',MemoryStick], ['disk','存储空间',HardDrive], ['gpu','显卡内存',Monitor]]
const cards = computed(() => {
  const a = activity.value
  return a ? [['使用人数', a.users, Users], ['任务总数', a.total, ClipboardList],
    ['已完成', a.completed, CircleCheck], ['失败或超时', a.failed + a.timeout, TriangleAlert]] : []
})
const services = computed(() => {
  const s = system.value?.services
  if (!s) return []
  function status(key, name, icon, ok) {
    const labels = { unavailable:'无法连接', degraded:'部分功能异常', not_configured:'尚未设置', full:'排队已满', missing:'暂不可用' }
    const state = s[key]
    return [name, icon, state === 'ok' ? ok : labels[state] || '暂无数据', state]
  }
  return [status('model','智能助手',Box,'已连接'), status('database','数据存储',Database,'已连接'),
    status('files','数据文件',Folder,'可以读取'), status('queue','等待处理',ListOrdered,s.waiting == null ? '暂无数据' : s.waiting + ' 个任务'),
    ['正在处理', Settings, s.processing == null ? '暂无数据' : s.processing + ' 个任务', 'neutral']]
})
const date = value => value ? new Date(value).toLocaleString('zh-CN', { timeZone:'Asia/Shanghai', hour12:false }) : '未记录'
let lastRead = 0
async function readActivity() {
  const serial = ++lastRead
  activityState.value = 'loading'
  results.value = null
  try {
    const { data } = await http.get('/operations/activity', { params:{ days:days.value } })
    if (serial !== lastRead) return
    results.value = data
    activityState.value = data.activity ? 'ok' : 'missing'
  } catch {
    if (serial === lastRead) activityState.value = 'error'
  }
}
async function readSystem() {
  systemState.value = 'loading'
  system.value = null
  try {
    const { data } = await http.get('/operations/current')
    if (!data?.services) throw new Error()
    system.value = data
    systemState.value = 'ok'
  } catch { systemState.value = 'error' }
}
watch(days, readActivity, { immediate: true })
readSystem()
function change(params) {
  router.replace({ query: { days:days.value, show:chosen.value, ...params } })
}
function destination(row) {
  return { name:'traces', query:{ from:'slo', days:days.value, show:chosen.value, trace:row?.trace_id } }
}
</script>

<template>
  <div class="operations" data-testid="operations">
    <header>
      <div><h2>系统运行概览</h2><small v-if="results?.end">统计截至 {{ date(results.end) }} · 北京时间</small>
        <small v-else>{{ activityState === 'loading' ? '正在读取任务统计…' : '暂时没有可用的统计时间' }}</small></div>
      <div class="range">
        <div class="switch">
          <UiButton custom-layout v-for="d in periods" :key="d" :aria-pressed="days === d" @click="change({days:d})">{{ d === 1 ? '今天' : '近' + d + '天' }}</UiButton>
        </div>
        <UiButton custom-layout class="refresh" aria-label="刷新概览" :disabled="busy" @click="readActivity();readSystem();followup?.refresh()"><RefreshCw :size="18" /></UiButton>
      </div>
    </header>
    <UiLoadingState v-if="activityState === 'loading'" label="正在统计任务" :rows="1" />
    <div v-else-if="!activity" class="box" role="alert">
      {{ activityState === 'missing' ? '未启用历史记录，不能按时段统计。' : '暂时无法加载任务记录。' }}
      <UiButton label="重试" size="sm" @click="readActivity" />
    </div>
    <template v-else>
      <div class="metrics" data-testid="operation-totals">
        <div v-for="[name, value, icon] in cards" :key="name" class="box metric">
          <span><component :is="icon" /></span>
          <div>{{ name }}<strong>{{ value }}</strong></div>
        </div>
      </div>
      <p class="scope">按任务执行次数统计。确认后继续执行，会再计一次。失败 {{ activity.failed }} 次，超时 {{ activity.timeout }} 次，取消 {{ activity.cancelled }} 次，拒绝 {{ activity.rejected }} 次，暂无结果 {{ activity.pending }} 次。</p>
    </template>

    <ServiceFollowup ref="followup" />
    <div class="columns">
      <section class="box attention">
        <header>
          <h3>需要关注的任务</h3>
          <div class="switch">
            <UiButton custom-layout :aria-pressed="chosen === 'issues'" @click="change({show:'issues'})">异常任务</UiButton>
            <UiButton custom-layout :aria-pressed="chosen === 'longest'" @click="change({show:'longest'})">用时较长</UiButton>
          </div>
        </header>
        <template v-if="activity">
          <small v-if="chosen === 'longest'">{{ activity.timed ? '有耗时记录的 ' + activity.timed + ' 次完成任务，平均 ' + durationText(activity.mean_ms) + '。按耗时取前 5 条。' + comparison : '暂无已完成任务的耗时记录。' }}</small>
          <small v-else>最近 5 条失败或超时记录，点击查看处理经过。</small>
          <div v-if="rows.length" class="records" data-testid="operation-tasks">
            <div class="line caption"><span>任务</span><span>开始时间</span><span>耗时</span><span>结果</span></div>
            <RouterLink v-for="row in rows" :key="row.trace_id" class="line" :to="destination(row)">
              <strong>{{ lanes[row.lane] || '任务记录' }}</strong>
              <time>{{ date(row.started_at) }}</time>
              <span class="elapsed">{{ row.elapsed == null ? '未记录' : durationText(row.elapsed) }}</span>
              <b :class="row.outcome">{{ states[row.outcome] }}</b><ChevronRight :size="16" />
            </RouterLink>
          </div>
          <p v-else class="quiet">{{ !activity.total ? '这段时间没有任务记录。' : chosen === 'issues' ? '这段时间未发现失败或超时记录。' : '没有可以比较的记录。' }}</p>
        </template>
        <p v-else class="quiet">{{ activityState === 'loading' ? '正在读取…' : '暂时无法列出任务。' }}</p>
        <RouterLink class="all" :to="destination()">查看近期任务记录 →</RouterLink>
      </section>
      <section class="box services">
        <h3>当前服务</h3>
        <p v-if="systemState === 'loading'">正在检查服务…</p>
        <div v-else-if="!system" role="alert">服务状态读取失败 <UiButton size="sm" label="重试" @click="readSystem" /></div>
        <div v-for="[name,icon,value,state] in services" :key="name" class="service">
          <component :is="icon" :size="19" />{{ name }}<span :class="state">{{ value }}</span>
        </div>
        <small v-if="system">检查时间 {{ date(system.at) }}</small>
      </section>
    </div>
    <section v-if="system" class="box">
      <h3>设备使用情况</h3>
      <div class="metrics devices">
        <div v-for="[key,name,icon] in readings" :key="key">
          <component :is="icon" :size="18" />{{ name }}
          <strong>{{ system.devices[key] == null ? '暂无数据' : system.devices[key] + '%' }}</strong>
          <progress v-if="system.devices[key] != null" :aria-label="name" max="100" :value="system.devices[key]" />
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.operations { display:grid; gap:16px; min-width:0; color:var(--text-1); font-size:14px; }
.operations header,.range,.switch,.metric,.service { display:flex; align-items:center; gap:12px; }
.operations header { justify-content:space-between; flex-wrap:wrap; }
.operations h2,.operations h3 { margin:0; letter-spacing:0; }
.operations h2 { font-size:28px; }
.operations h3 { font-size:18px; }
.operations small,.scope,.quiet { color:#536782; font-size:13px; line-height:1.65; }
.scope { margin:-5px 0 0; }
.operations button { cursor:pointer; color:inherit; border:1px solid #d6e0f2; background:white; border-radius:8px; font:inherit; font-weight:600; min-height:36px; padding:0 14px; }
.operations .refresh { display:grid; place-items:center; padding:0 10px; }
.switch { gap:0; }
.switch button { border-radius:0; margin-left:-1px; }
.switch button:first-child { border-radius:8px 0 0 8px; }
.switch button:last-child { border-radius:0 8px 8px 0; }
.switch button[aria-pressed=true] { color:var(--accent); background:#eff5ff; border-color:#8ab3ff; position:relative; }
.range button[aria-pressed=true] { background:var(--accent); color:white; }
.metrics,.columns { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:14px; }
.columns { grid-template-columns:minmax(0,2.1fr) minmax(270px,1fr); }
.box { background:white; padding:18px 20px; border:1px solid #dce5f3; border-radius:14px; min-width:0; }
.metric span { width:44px; height:44px; display:grid; place-items:center; color:var(--accent); background:#edf4ff; border-radius:12px; }
.metric:last-child span { color:#ca3345; background:#fff1f1; }
.metric strong { display:block; margin-top:4px; font-size:26px; }
.attention header,.services h3 { margin-bottom:10px; }
.line { display:grid; grid-template-columns:minmax(78px,1fr) minmax(135px,1.4fr) 1fr 72px 16px; align-items:center; padding:10px; gap:6px; color:inherit; text-decoration:none; border-bottom:1px solid #edf1f7; }
.caption { background:#f3f7fc; border-radius:7px; }
.records { margin:10px 0; }
a.line:hover { background:#f7faff; color:var(--accent); }
.line b { justify-self:start; padding:3px 7px; border-radius:6px; font-size:13px; background:#e8f7f1; color:#187552; }
.line .failed { color:#b82341; background:#ffedf1; }
.line .timeout { color:#965008; background:#fff2dd; }
.all { display:inline-block; color:var(--accent); text-decoration:none; font-weight:600; margin-top:10px; }
.quiet { padding:32px 0; text-align:center; }
.service { padding:15px 0; border-bottom:1px solid #edf1f7; }
.service span,.devices strong { margin-left:auto; }
.service span:before { content:''; display:inline-block; width:8px; height:8px; border-radius:50%; background:#98a7bc; margin-right:8px; }
.service .ok:before { background:#23b775; }
.service :is(.unavailable,.degraded,.missing,.full):before { background:#dd5b45; }
.devices { margin-top:18px; }
.devices div { display:grid; grid-template-columns:auto 1fr auto; align-items:center; gap:8px; }
.devices progress { grid-column:2/-1; width:100%; height:10px; accent-color:var(--accent); }
@media(max-width:1100px) {
  .columns { grid-template-columns:1fr; }
  .metrics { grid-template-columns:repeat(2,minmax(0,1fr)); }
}
@media(max-width:740px) {
  .operations { gap:10px; }
  .operations h2 { display:none; }
  .box { padding:14px; }
  .metrics { gap:8px; }
  .metric { padding:10px; font-size:13px; gap:7px; }
  .metric span { width:30px; height:32px; }
  .metric svg { width:19px; }
  .metric strong { font-size:21px; }
  .operations button { padding:0 10px; min-height:40px; }
  .operations .range { width:100%; justify-content:space-between; gap:5px; }
  .caption { display:none; }
  .line { grid-template-columns:1fr auto 16px; padding:12px 0; gap:3px; }
  .line b,.line svg { grid-row:1/4; align-self:center; }
  .line b { grid-column:2; }
  .line svg { grid-column:3; }
  .line time,.elapsed { font-size:13px; color:#536782; }
  .devices { grid-template-columns:1fr; }
  .operations .range .switch { flex:1; }
  .operations .range .switch button { flex:1; }
}
</style>
