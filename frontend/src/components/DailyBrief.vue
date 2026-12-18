<script setup>
import { computed, inject, nextTick, onUnmounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { noticeTime } from '../lib/notifications'
import { CalendarDays, ChevronRight, ClipboardList, FileText, ReceiptText, ChartNoAxesCombined, FileSearch } from 'lucide-vue-next'
import { http } from '../lib/http'
import { readableAlertMessage } from '../lib/alerts'
import { UiButton, UiDialog } from './ui'
import RecordFinder from './ui/RecordFinder.vue'
import { usePageReturn } from '../composables/usePageReturn'
import { useVisibleAccessReview } from '../composables/useVisibleAccessReview'

const router = useRouter()
const tabs = {todo:'待我处理',overdue:'已逾期',today:'今日变化'}
const tab = computed(() => router.currentRoute.value.query.brief)
const opened = computed(() => router.currentRoute.value.name==='overview' && Object.hasOwn(tabs,tab.value))
const report = ref(null)
const loading = ref(false)
const warning = ref('')
const checking = ref('')
const list = ref(null)
const filters = ref({})
const back = inject('briefReturn',ref(null))
const plain = value => readableAlertMessage(value).replace(/【(?:验收补样|澄川验收|澄川演练)】\s*/g,'')
const now = computed(() => report.value?.day?.slice(5).replace('-', ' 月 ') + ' 日')
const items = computed(() => report.value?.items || [])
const matches = key => items.value.filter(item => item[key])
const describe = row => ({id:row.id,label:row.title,detail:row.detail,keywords:row.at})
const stamp = row => noticeTime(row.at).slice(5,16).replace('T',' ').replace('-', '月').replace(' ', '日 ')
function icon(ref) {
  if (ref.alert_id) return ChartNoAxesCombined
  if (ref.filename) return FileText
  if (ref.expense_request_id || ref.expense_result_id) return ReceiptText
  return ClipboardList
}
function target(ref) {
  if (ref.result_artifact) return {name:'artifacts',query:{artifact:ref.result_artifact}}
  if (ref.result_session) return {name:'chat',query:{session:ref.result_session}}
  if (ref.alert_id) return {name:'insights',query:{alert:String(ref.alert_id),from:'brief',group:tab.value}}
  if (ref.expense_request_id) return {name:'approval',query:{tab:'expense-review',expense:ref.expense_request_id}}
  if (ref.expense_result_id) return {name:'expense-approval',query:{request:ref.expense_result_id}}
  if (ref.review_id) return {name:'audit-events',query:{review:ref.review_id}}
  if (ref.filename) return {name:'docs',query:{document:ref.filename,version:String(ref.version)}}
  if (ref.approval_id) return {name:'approval',query:{session:ref.session_id,approval:ref.approval_id}}
}
let active
function clear() {
  active?.abort()
  loading.value = false
  report.value = null
  checking.value = warning.value = ''
  filters.value = {}
}
async function read(selected) {
  if (!opened.value || checking.value) return
  active?.abort()
  active = new AbortController()
  const { signal } = active
  const group = tab.value
  checking.value = selected?.id || ''
  loading.value = true
  warning.value = ''
  try {
    const {data} = await http.get('/notifications/daily-brief',{signal})
    if (signal.aborted) return
    data.items = data.items.map(row=>({...row,detail:plain(row.detail)}))
    if (filters.value.exact && !data.items.some(row=>row[group] && row.id===filters.value.exact)) {
      filters.value = {}
      warning.value = '上次选择的事项已变化，请核对最新简报。'
    }
    report.value = data
    if (!selected || group !== tab.value) return
    const current = data.items.find(row => row.id===selected.id && row[group])
    const link = current && target(current.reference)
    if (!link || current.title!==selected.title || current.detail!==selected.detail) {
      warning.value = '事项或查看权限已经变化，请核对最新简报。'
      return
    }
    back.value = {group, state:{...filters.value},top:list.value?.scrollTop || 0}
    await router.push(link)
  } catch {
    if (signal.aborted) return
    report.value = null
    warning.value = '暂时无法核对简报，请刷新后再试。'
  } finally {
    if (!signal.aborted) { loading.value = false; checking.value = '' }
  }
}
function close() {
  back.value = null
  const {brief, ...query} = router.currentRoute.value.query
  router.replace({name:'overview',query})
}
function change(key) {
  if (key!==tab.value) router.replace({name:'overview',query:{...router.currentRoute.value.query,brief:key}})
}
watch(tab,()=>{ filters.value = {}; if(list.value) list.value.scrollTop=0 })
watch(opened, async value => {
  clear()
  if (!value) return
  const saved = back.value
  back.value = null
  if (saved?.group===tab.value) filters.value = saved.state
  await read()
  await nextTick()
  if (list.value && saved?.group===tab.value) list.value.scrollTop = saved.top
}, {immediate:true})
onUnmounted(clear)
usePageReturn(()=>{if(opened.value && !loading.value) read()})
useVisibleAccessReview(()=>opened.value && !!report.value && !loading.value,()=>read())
</script>

<template>
  <UiDialog :model-value="opened" layout="daily-brief" title="今日简报" size="lg" @update:model-value="close">
    <template #icon><CalendarDays :size="26" color="var(--accent)"/></template>
    <template #description><p class="explain">按你当前能查看的工作整理<span v-if="report"> · {{now}}</span></p></template>
    <section class="brief" data-testid="daily-brief">
      <nav aria-label="简报分类">
        <UiButton custom-layout v-for="(label,key) in tabs" :key="key" type="button" :aria-pressed="tab===key"
          :disabled="!!checking" @click="change(key)">{{label}} {{ report ? matches(key).length : '–' }}</UiButton>
      </nav>
      <div v-if="warning || report?.partial" role="alert">{{warning || '部分记录暂时无法核对，以下仅列出已读取的事项。'}}</div>
      <div v-if="loading && !report" class="blank" role="status">正在整理今日工作…</div>
      <div v-else-if="report && !matches(tab).length" class="blank">
        <FileSearch :size="44" aria-hidden="true"/>
        <strong>{{report.partial?'当前未读到相关记录':'暂无记录'}}</strong>
        <span>{{tab==='overdue'?'只列出明确逾期的事项，未设期限的不计入。':tab==='todo'?'暂时没有需要你处理的事项。':'今天暂时没有收到新的变化。'}}</span>
      </div>
      <div v-else-if="report" ref="list" class="brief-rows">
        <RecordFinder :key="tab + (warning ? '-changed' : '')" v-model:state="filters" v-slot="{rows}" :items="matches(tab)" :describe="describe"
          label="查找简报事项" placeholder="查找事项、人员或文件" :page-size="8" chronological>
          <UiButton custom-layout v-for="row in rows" :key="row.id" class="brief-row" type="button" :disabled="!!checking || !!row.reference.result_unavailable" @click="read(row)">
            <span class="symbol"><component :is="icon(row.reference)" :size="21"/></span>
            <span class="copy"><strong>{{row.title}}</strong><small>{{row.detail}}</small></span>
            <time>{{checking===row.id?'核对中…':stamp(row)}}</time>
            <ChevronRight v-if="!row.reference.result_unavailable" :size="17" aria-hidden="true"/>
          </UiButton>
        </RecordFinder>
      </div>
    </section>
    <template #footer>
      <UiButton variant="ghost" @click="close">返回工作台</UiButton>
      <UiButton variant="primary" :disabled="loading" :loading="loading && !checking" @click="read()">刷新简报</UiButton>
    </template>
  </UiDialog>
</template>

<style scoped>
.explain {font-size:14px;margin:5px 0 0;color:var(--text-2)}
.brief {display:flex;flex-direction:column;gap:12px;min-height:0;height:100%;color:var(--ink)}
.brief-rows {overflow:auto;min-height:0;padding-inline:3px}
.brief-rows :deep(.finder) {margin:4px 0 8px}
nav {display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px}
.brief nav button,.brief .brief-row {padding:0;border:0;background:transparent;font:inherit;color:inherit;cursor:pointer}
.brief nav button {min-height:44px;border-radius:24px;font-weight:600;font-size:16px}
.brief button:hover,.brief button[aria-pressed=true] {background:var(--surface-3);color:var(--accent)}
.brief button:focus-visible {outline:2px solid var(--accent);outline-offset:-2px}
.brief button.brief-row {width:100%;display:grid;align-items:center;grid-template-columns:auto 1fr auto auto;gap:14px;padding:18px 4px;text-align:left;border-bottom:1px solid var(--line)}
.symbol {display:grid;place-items:center;background:var(--surface-3);color:var(--accent);width:38px;height:38px;border-radius:10px}
.copy {min-width:0;overflow-wrap:anywhere;display:grid;gap:5px;font-size:16px}
time,small,.blank {font-size:14px;color:var(--ink-soft);line-height:1.55}
.blank {flex:1;display:flex;align-items:center;justify-content:center;flex-direction:column;text-align:center;gap:12px}
.blank svg {color:var(--line-strong)}
.blank strong {font-size:18px;color:var(--ink)}
[role=alert] {color:var(--warning)}
@media(max-width:600px){
  .brief nav button {font-size:14px}
  .brief button.brief-row {grid-template-columns:auto 1fr auto;gap:6px 10px;padding:14px 2px}
  .brief-row>svg {grid-column:3;grid-row:1/3}
  time {grid-column:2;font-size:13px}
  .copy {font-size:15px}
}
</style>
<style>
.ui-dialog[data-layout="daily-brief"] .ui-dialog__panel {max-width:780px;height:min(660px,92dvh);padding:24px 28px;gap:18px}
.ui-dialog[data-layout="daily-brief"] .ui-dialog__head {align-items:center}
.ui-dialog[data-layout="daily-brief"] .ui-dialog__title {display:flex;align-items:center;gap:12px;font-size:23px}
.ui-dialog[data-layout="daily-brief"] .ui-dialog__body {flex:1;min-height:0;overflow:hidden}
.ui-dialog[data-layout="daily-brief"] .ui-dialog__foot {justify-content:space-between;border-top:1px solid var(--line);padding-top:16px}
@media(max-width:600px){
  .ui-dialog[data-layout="daily-brief"] {padding:0}
  .ui-dialog[data-layout="daily-brief"] .ui-dialog__panel {padding:14px 15px calc(12px + env(safe-area-inset-bottom));height:100dvh;max-height:100dvh;border-radius:0;gap:12px}
  .ui-dialog[data-layout="daily-brief"] .ui-dialog__title {font-size:19px}
}
</style>
