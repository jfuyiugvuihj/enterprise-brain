<script setup>
import { computed, ref, onMounted } from 'vue'
import { UiButton, UiSelect } from './ui'
import RecordFinder from './ui/RecordFinder.vue'
import { diagnosticTime } from '../lib/diagnostic-time'
import { http } from '../lib/http'
import { fetchAlertAssignees } from '../lib/alerts'

const props = defineProps({ item: { type: Object, required: true } })
const emit = defineEmits(['saved','reload'])
const flow = computed(() => props.item.followup)
const can = action => flow.value.actions.includes(action)
const last = computed(() => flow.value.events.at(-1))
const replacement = computed(() => ['replace_owner', 'replace_reviewer'].find(can))
const isOwnerChange = computed(() => replacement.value === 'replace_owner')
const recoveryHint = computed(() => ({
  replace_owner:'原负责人已无法处理，请重新指定负责人。新负责人需要核对记录并提交复核。',
  owner_missing:'原负责人已无法处理，等待管理员重新指派。',
  replace_reviewer:'原复核人已无法处理，请改选复核人。已提交的处理结果会保留。',
  reviewer_missing:'原复核人已无法处理，等待负责人改选。'
})[flow.value.recovery])
const submitted = computed(() => history.value.find(event => event.action === 'submit'))
const labels = { request:'发起跟进', replace_owner:'重新指派', replace_reviewer:'改选复核人', claim:'认领', transfer:'转交', submit:'提交复核', return:'退回补充', close:'复核关闭' }
const note = ref('')
const target = ref('')
const transfer = ref(false)
const people = ref([])
const loading = ref(false)
const failed = ref(false)
const busy = ref('')
const error = ref('')
const stale = ref(false)
function edited() {
  if (!stale.value) error.value = ''
}
const history = computed(() => flow.value.events.slice().reverse())
function describe(row) {
  return { id:row.revision, label:row.actor + ' · ' + labels[row.action], category:labels[row.action],
    detail: [row.target, diagnosticTime(row.at), row.note].filter(Boolean).join(' ') }
}
async function loadPeople() {
  failed.value = false
  loading.value = true
  try {
    const names = await fetchAlertAssignees(props.item.id)
    if (!names) throw Error()
    people.value = names
    if (!names.includes(target.value)) target.value = ''
  } catch {
    people.value = []
    failed.value = true
  } finally { loading.value = false }
}
onMounted(() => { if (can('submit') || replacement.value) loadPeople() })
function switchMode() {
  transfer.value = !transfer.value
  target.value = ''
  error.value = ''
}
const handoff = ref('')
async function act(action) {
  if (busy.value || stale.value || !can(action)) return
  const text = (transfer.value ? handoff.value : note.value).trim()
  if (replacement.value && (!text || !target.value)) {
    error.value = !text ? '请填写改派原因。' : isOwnerChange.value ? '请选择新负责人。' : '请选择新复核人。'
    return
  }
  if (['submit','close','return'].includes(action) && !text) {
    error.value = action === 'submit' ? '请先填写处理结果。' : action === 'return' ? '请说明还需要补充什么。' : '请填写复核意见。'
    return
  }
  if (['submit','transfer'].includes(action) && !target.value) {
    error.value = transfer.value ? '请先选择接手人。' : '请先选择复核人。'
    return
  }
  busy.value = action
  error.value = ''
  try {
    const { data } = await http.post('/alerts/' + props.item.id + '/followup', {
      action, revision:flow.value.revision, note:text, target:target.value,
    })
    if (String(data?.alert?.id) !== props.item.id || !data.alert.followup) throw Error()
    emit('saved', data.alert)
    window.dispatchEvent(new Event('inspection-changed'))
  } catch (e) {
    const status = e.response?.status
    stale.value = [403,404,409].includes(status)
    error.value = status === 409 ? '记录已更新，本次未提交。请重新查看当前负责人和进度。'
      : stale.value ? '这条异常已不可查看，请返回列表。'
      : status === 400 ? '请重新核对填写内容和接收人权限。'
      : '暂时无法确认提交结果。可以重试，已办理的操作不会重复记入。'
    if (status === 400 && (can('submit') || replacement.value)) loadPeople()
  } finally { busy.value = '' }
}
</script>

<template>
  <div class="follow" data-testid="inspection-followup">
    <div class="head">
      <strong>{{ item.evidence?.kind==='project' ? '项目跟进' : '异常处理' }}</strong>
      <span class="stage" :class="stale ? 'returned' : flow.stage">{{ stale ? '状态已变更' : item.statusLabel }}</span>
      <span v-if="!stale && flow.owner">{{item.evidence?.kind==='project' ? '跟进人' : '负责人'}} {{flow.owner}}</span>
      <span v-if="!stale && flow.reviewer">复核人 {{flow.reviewer}}</span>
    </div>
    <p v-if="!stale && recoveryHint" class="summary attention">{{ recoveryHint }}</p>
    <p v-if="last?.action==='replace_reviewer' && submitted" class="summary"><b>处理结果</b>{{submitted.note}}</p>
    <p v-if="last?.note" class="summary"><b>{{ {request:'跟进要求',replace_owner:'改派原因',replace_reviewer:'改派原因',submit:'处理结果',return:'退回原因',close:'复核意见',transfer:'转交说明'}[last.action] }}</b> {{last.note}}</p>
    <p v-if="error" role="alert">{{error}}</p>
    <div v-if="stale" class="actions">
      <UiButton size="sm" label="重新查看" @click="emit('reload')" />
    </div>
    <div v-else-if="can('claim')" class="actions">
      <span>{{item.recoveredAt?'最新数据已恢复。如需核实此前的异常，可以认领并提交复核。':'认领后由你跟进，处理结果需交给另一人复核。'}}</span>
      <UiButton size="sm" variant="primary" :label="item.recoveredAt?'核实恢复情况':'我来处理'" :loading="!!busy" @click="act('claim')" />
    </div>
    <template v-else-if="can('submit') || can('close') || replacement">
      <textarea v-if="replacement" v-model="note" @input="edited" aria-label="改派原因" placeholder="填写改派原因" :disabled="!!busy" rows="2" maxlength="300" />
      <textarea v-else-if="transfer" v-model="handoff" @input="edited" aria-label="转交说明" placeholder="转交说明（选填）" :disabled="!!busy" rows="2" maxlength="300" />
      <textarea v-else v-model="note" @input="edited" :aria-label="can('submit')?'处理结果':'复核意见'" :disabled="!!busy"
        :placeholder="can('submit')?'填写处理结果':'写下复核意见，退回时请说明需要补充什么'" rows="3" maxlength="300" />
      <div v-if="can('submit') || replacement" class="actions">
        <span v-if="loading" role="status">正在核对人员权限…</span>
        <span v-else-if="failed || !people.length" class="empty">
          {{failed?'暂时读不到可选人员。':'暂无其他人能查看并处理这条异常，请联系管理员核对数据权限。'}}
          <UiButton variant="ghost" size="sm" @click="loadPeople">重新查找</UiButton>
        </span>
        <UiSelect v-else v-model="target" @change="edited" searchable size="sm" class="picker" :disabled="!!busy" :options="people"
          :placeholder="isOwnerChange?'选择新负责人':transfer?'选择接手人':'选择复核人'" />
        <div v-if="replacement" class="buttons">
          <UiButton variant="primary" size="sm" :label="isOwnerChange?'确认重新指派':'确认改选复核人'" :disabled="!people.length || loading" :loading="!!busy" @click="act(replacement)" />
        </div>
        <div v-else class="buttons">
          <UiButton variant="secondary" size="sm" :label="transfer?'取消转交':'转交'" :disabled="!!busy" @click="switchMode" />
          <UiButton variant="primary" size="sm" :label="transfer?'确认转交':'提交复核'" :disabled="!people.length || loading"
            :loading="!!busy" @click="act(transfer?'transfer':'submit')" />
        </div>
      </div>
      <div v-else class="buttons">
        <UiButton size="sm" variant="secondary" label="退回补充" :loading="busy==='return'" :disabled="!!busy" @click="act('return')" />
        <UiButton size="sm" variant="primary" label="复核关闭" :loading="busy==='close'" :disabled="!!busy" @click="act('close')" />
      </div>
    </template>
    <p v-else-if="!recoveryHint && flow.stage !== 'closed'">{{ flow.stage === 'review' ? '已提交，等待复核人确认。' : '已交给负责人处理。' }}</p>
    <p v-if="busy" role="status">正在提交，请稍候…</p>
  </div>
  <details v-if="history.length" class="journal">
    <summary>处理记录（{{history.length}}）</summary>
    <RecordFinder v-slot="{rows}" :items="history" :describe="describe" chronological label="查找处理记录" placeholder="人员、意见或日期">
      <div v-for="event in rows" :key="event.revision" class="entry">
        <b>{{event.actor}} · {{labels[event.action]}} {{event.target}}</b>
        <time>{{ diagnosticTime(event.at) }}</time>
        <p v-if="event.note">{{event.note}}</p>
      </div>
    </RecordFinder>
  </details>
</template>

<style scoped>
.follow { margin:12px 0; padding:16px; border:1px solid #bed4fa; border-radius:10px; background:linear-gradient(105deg,#edf4ff,#f4f8ff); font-size:14px; line-height:1.6; overflow-wrap:anywhere }
.head,.actions,.buttons { display:flex; gap:10px; align-items:center; flex-wrap:wrap }
.actions { justify-content:space-between }
.buttons { justify-content:flex-end; margin-left:auto }
.head { margin-bottom:8px }
.stage { padding:2px 10px; color:#1652ac; background:#ddeaff; border-radius:20px; font-weight:600; font-size:13px }
.attention { padding:8px 12px; border-radius:8px }
.attention,.returned { color:#8c4900; background:#ffe4b3 }
.closed { color:#126243; background:#d3f6e5 }
p { margin:6px 0 }
.summary { white-space:pre-wrap }
.summary b { margin-right:10px }
[role=alert] { color:#aa2739 }
.follow textarea { background:#fff; display:block; width:100%; box-sizing:border-box; border:1px solid #c0d2ea; border-radius:8px; padding:10px; font:inherit; color:inherit; resize:vertical; margin:10px 0 12px }
textarea:focus { outline:2px solid var(--primary,#2264e9) }
.picker { flex:1 1 230px; min-width:0; max-width:340px }
.empty { flex:1 1 230px }
.empty button { color:#1652ac; background:none; border:0; cursor:pointer }
.journal { font-size:14px; margin-block:12px; overflow-wrap:anywhere }
summary { font-weight:600; cursor:pointer; padding-block:6px }
.entry { border-top:1px solid var(--line); padding:10px 0 }
time { display:inline-block; font-size:12px; color:var(--muted); margin-left:8px }
@media(max-width:600px) {
  .follow { padding:12px }
  .head { gap:6px }
  .buttons { width:100% }
  .buttons :deep(button) { min-height:42px; flex:1 }
  .picker { max-width:none; flex:1 1 100% }
}
</style>
