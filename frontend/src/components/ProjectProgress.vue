<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref } from 'vue'
import { ArrowLeft, ClipboardCheck, FileSpreadsheet, Info } from 'lucide-vue-next'
import { UiButton, UiDialog } from './ui'
import RecordFinder from './ui/RecordFinder.vue'
import ProjectRecordRows from './project-graph/ProjectRecordRows.vue'
import { http } from '../lib/http'
import { datasetVersionLabel } from '../lib/analysis-reuse'
import { usePageReturn } from '../composables/usePageReturn'
import { useVisibleAccessReview } from '../composables/useVisibleAccessReview'

const props = defineProps({code:{type:String, required:true}})
const emit = defineEmits(['close','ask'])
const opened = ref(false)
const items = ref([])
const busy = ref(false)
const message = ref('')
const partial = ref(false)
const recipient = ref('')
const selected = ref('')
const writing = ref(false)
const states = {pending:'未完成',unknown:'待核实',done:'已完成'}
const stages = {handling:'处理中',review:'待复核',closed:'已关闭',open:'待认领'}
const controller = new AbortController()
const { signal } = controller
const rank = row => ({pending:0,unknown:2,done:3}[row.state] + (row.state==='pending' && row.impact!=='是' ? 1 : 0))
const describe = row => ({id:row.key,label:row.title,category:states[row.state],
  detail:[row.owner,row.status,row.filename].filter(Boolean).join(' · '),keywords:[row.date,row.number,row.dependency,row.impact].join(' ')})
const first = computed(() => items.value[0])
const pending = computed(() => items.value.filter(row=>row.state==='pending'))
const affected = computed(() => pending.value.filter(row=>row.impact==='是').length)
function close() {
  if (!writing.value) {
    opened.value = false
    emit('close')
  }
}
async function read() {
  if (busy.value || writing.value) return
  busy.value = true
  try {
    let offset = 0, incomplete = false, manager = ''
    const list = new Map()
    do {
      const {data} = await http.get('/project-progress',{params:{project:props.code,offset},signal})
      for (const item of data.items) list.set(item.key,item)
      if (data.recipient) manager = data.recipient
      incomplete ||= data.partial
      offset = data.next_offset
    } while (offset != null && !signal.aborted)
    const current = list.get(selected.value)
    if (selected.value && (!current || current.receipt || recipient.value !== manager)) {
      selected.value = ''
      message.value = '跟进信息已变化，请查看最新记录。'
    }
    items.value = [...list.values()].sort((a,b)=>rank(a)-rank(b)||b.date.localeCompare(a.date))
    partial.value = incomplete
    recipient.value = manager
  } catch {
    items.value = []
    selected.value = recipient.value = ''
    message.value = '暂时无法核对项目资料，请重新读取。'
  } finally { busy.value = false }
}
function refresh() {
  message.value = ''
  read()
}
async function startFollowup(row) {
  if (writing.value || row.key !== selected.value || busy.value) return
  writing.value = true
  message.value = ''
  const {project,filename,version_id,key} = row
  try {
    const {data} = await http.post('/project-progress/follow',{project,filename,version_id,key,recipient:recipient.value},{signal})
    row.receipt = data
    selected.value = ''
  } catch (e) {
    selected.value = ''
    message.value = [403,409,404].includes(e.response?.status)
      ? '资料、权限或接收人有变化，未能发起跟进。请重新读取。'
      : '还没收到结果，请重新读取，核对是否已有跟进记录。'
    items.value = []
  } finally { writing.value = false }
}
async function select(row) {
  selected.value = row.key
  await nextTick()
  document.querySelector('.progress-confirm')?.scrollIntoView({block:'nearest'})
}
onMounted(() => {
  opened.value = true
  read()
})
onUnmounted(()=>controller.abort())
usePageReturn(read)
useVisibleAccessReview(()=>items.value.length>0,read)
</script>

<template>
  <UiDialog :model-value="opened" :title="code+' · 项目进度'" size="lg" layout="project-progress"
    :busy="writing" @update:model-value="close">
    <template #icon><ClipboardCheck color="#1765ed" :size="26"/></template>
    <section class="progress-list" data-testid="project-progress">
      <div v-if="busy && !items.length" role="status">正在核对项目资料…</div>
      <div v-else-if="message || partial || !items.length" class="notice" role="status">
        {{ message || (partial ? '有部分资料未能读取，以下仅显示核实过的事项。' : '可见资料中没有找到这个编号的项目事项。请核对编号和资料范围。') }}
        <UiButton v-if="message || partial" size="sm" :disabled="busy" @click="refresh">重新读取</UiButton>
      </div>
      <div v-if="items.length" class="overview">
        <span>可见记录中有 <b>{{pending.length}}</b> 项未完成，其中 <b>{{affected}}</b> 项明确影响验收</span>
        <small v-if="items.some(row=>row.state==='unknown')">另有状态待核实的记录</small>
      </div>
      <RecordFinder v-if="items.length" v-slot="{ rows }" :items="items" :describe="describe"
        label="查找项目事项" placeholder="查找事项、负责人或资料" group-label="状态">
        <article v-for="row in rows" :key="row.key" :data-state="row.state">
          <div class="main">
            <h3><span>{{row.status || '待核实'}}</span>{{row.title}}</h3>
            <p v-if="row.owner || row.state !== 'done'"><b>负责人</b>{{ row.owner || '未注明' }}</p>
            <p v-if="row.state !== 'done'"><b>影响验收</b>{{row.impact || '资料中未说明'}}</p>
            <p v-if="row.dependency"><b>前置条件</b>{{row.dependency}}</p>
            <p v-if="row.state==='unknown'">无法确定当前进度，请查看明细核实。</p>
          </div>
          <div v-if="row.state==='pending'" class="action">
            <div v-if="row.receipt" role="status"><strong>跟进单 #{{row.receipt.id}} · {{stages[row.receipt.stage]}}</strong>
              <small v-if="row.receipt.stage==='closed'">跟进已结束，事项进度以原表为准。</small>
            </div>
            <UiButton v-else-if="recipient && selected!==row.key" variant="primary" :disabled="writing" @click="select(row)">发起跟进</UiButton>
            <small v-else-if="!recipient">暂时无法确定部门接收人，请联系部门负责人。</small>
          </div>
          <div class="source">
            <FileSpreadsheet :size="17"/> {{row.filename}} · {{datasetVersionLabel(row.version_id) || '版次未记录'}}
            <time v-if="row.date">{{row.date.slice(0,10)}}</time>
          </div>
          <div class="records">
            <ProjectRecordRows :filename="row.filename" :version="row.version_id" :project="code"/>
          </div>
          <div v-if="selected===row.key" class="progress-confirm">
            <b><Info :size="18"/>确认交给部门负责人跟进？</b>
            <p>{{recipient}} 将在待办事项中收到「{{row.title}}」。</p>
            <div><UiButton :disabled="writing" @click="selected=''">取消</UiButton>
              <UiButton variant="primary" :loading="writing" :disabled="busy || writing" @click="startFollowup(row)">确认发起</UiButton></div>
          </div>
        </article>
      </RecordFinder>
    </section>
    <template #footer>
      <UiButton variant="ghost" :disabled="writing" @click="close"><ArrowLeft :size="18"/>返回对话</UiButton>
      <UiButton v-if="first" variant="primary" :disabled="writing" @click="emit('ask')">继续追问</UiButton>
    </template>
  </UiDialog>
</template>

<style scoped>
.progress-list {display:grid;gap:14px;grid-template-columns:minmax(0,1fr);color:#152947;overflow-wrap:anywhere}
.overview {font-size:15px;display:flex;gap:8px;flex-wrap:wrap}
.overview b {color:var(--accent)}
.progress-list :deep(.finder) {margin:0 0 4px}
article {display:grid;grid-template-columns:minmax(0,1fr) auto;gap:8px 14px;border:1px solid #cedbf0;border-radius:12px;padding:18px 20px}
h3,.source,.progress-confirm b,.progress-confirm div {display:flex;align-items:center;gap:10px;flex-wrap:wrap}
h3 {font-size:18px;margin:0 0 5px}
h3 span {font-size:14px;border-radius:6px;padding:4px 9px;color:#944900;background:#fff0d5}
[data-state=done] h3 span {background:#def7ea;color:#09663e}
[data-state=unknown] h3 span {background:#edf2f9;color:#455775}
p {margin:4px 0;line-height:1.55;font-size:15px}
p b {display:inline-block;width:82px}
.source,.records,.progress-confirm {grid-column:1/-1;min-width:0}
.source {color:#536884;font-size:14px;gap:6px}
.source time {margin-left:auto}
.action {color:#09663e;max-width:210px}
.action small {display:block;color:var(--muted);margin-top:4px}
.progress-confirm,.notice {border-radius:10px;border:1px solid #c9dffe;background:#f0f6ff;padding:14px}
.progress-confirm div {justify-content:flex-end;margin-top:8px}
@media(max-width:600px){
  article {grid-template-columns:minmax(0,1fr);padding:13px;gap:6px}
  .action {grid-row:4;max-width:none;justify-self:end}
  h3 {font-size:17px}
  .source time {margin-left:0}
  .progress-confirm {padding:10px}
}
</style>
<style>
.ui-dialog[data-layout="project-progress"] .ui-dialog__panel {max-width:800px;gap:16px;padding:22px 24px}
.ui-dialog[data-layout="project-progress"] .ui-dialog__title {display:flex;align-items:center;gap:12px;font-size:22px}
.ui-dialog[data-layout="project-progress"] .ui-dialog__foot {justify-content:space-between;border-top:1px solid #dce6f5;padding-top:14px}
.ui-dialog[data-layout="project-progress"] .ui-dialog__body {overflow:auto;min-height:0}
@media(max-width:600px){
  .ui-dialog[data-layout="project-progress"] {padding:0}
  .ui-dialog[data-layout="project-progress"] .ui-dialog__panel {height:100dvh;max-height:100dvh;border-radius:0;padding:12px 14px calc(10px + env(safe-area-inset-bottom));gap:10px}
  .ui-dialog[data-layout="project-progress"] .ui-dialog__body {flex:1 1 auto}
  .ui-dialog[data-layout="project-progress"] .ui-dialog__title {font-size:19px;gap:6px}
}
</style>
