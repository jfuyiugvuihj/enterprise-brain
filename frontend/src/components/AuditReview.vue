<script setup>
import { computed, inject, nextTick, onBeforeUnmount, onMounted, onUnmounted, ref, watch } from 'vue'
import { ShieldCheck } from 'lucide-vue-next'
import { http } from '../lib/http'
import { diagnosticTime } from '../lib/diagnostic-time'
import { UiButton } from './ui'
import RecordFinder from './ui/RecordFinder.vue'

const props = defineProps({ item: Object, admin: Boolean })
const drafts = inject('auditReviewDrafts', new Map())
const id = props.item.eventId
const endpoint = '/audit/reviews/' + encodeURIComponent(props.item.eventId)
const record = ref(null)
const editor = ref(null)
const note = ref('')
const mode = ref('')
const checking = ref(false)
const busy = ref(false)
const blocked = ref(false)
const message = ref('')
const current = computed(() => record.value?.history[0])
const labels = { normal: '核实正常', pending: '转为待办', resolved: '完成处理' }
const describe = row => ({ id: row.revision, label: row.label, category: row.actor,
  detail: diagnosticTime(row.created_at), keywords: row.note })
let disposed = false
watch([mode, checking], async () => {
  if (!mode.value) return
  await nextTick()
  editor.value?.scrollIntoView({ block: 'nearest' })
})
onBeforeUnmount(() => {
  if (props.admin && record.value && mode.value && !busy.value && !blocked.value && note.value.trim()) {
    drafts.set(id, { mode: mode.value, note: note.value, revision: current.value?.revision })
  }
})
function reset() {
  drafts.delete(id)
  mode.value = ''
  checking.value = false
  note.value = ''
}
async function read() {
  busy.value = true
  message.value = ''
  try {
    const { data } = await http.get(endpoint)
    if (disposed) return
    const draft = drafts.get(id)
    record.value = data
    blocked.value = false
    reset()
    if (props.admin && draft) {
      if (draft.revision === current.value?.revision) {
        mode.value = draft.mode
        note.value = draft.note
        message.value = '已恢复这条操作的未提交说明。'
      } else message.value = '核实记录已更新，请按最新情况重新核实。'
    }
  } catch (err) {
    record.value = null
    if ([403,404].includes(err.response?.status)) reset()
    if (err.response?.status !== 404) message.value = '暂时无法读取核实记录。'
  } finally { busy.value = false }
}
async function save() {
  if (disposed || busy.value || !mode.value || !checking.value || !note.value.trim() || blocked.value) return
  busy.value = true
  try {
    const { data } = await http.post(endpoint, {
      revision: current.value?.revision || '', status: mode.value, note: note.value.trim(),
    })
    record.value = data
    reset()
    message.value = current.value.status === 'pending' ? '已加入管理员待办，可在通知中心查看。' : '已保存核实结果。'
    window.dispatchEvent(new Event('audit-review-changed'))
  } catch (err) {
    blocked.value = true
    checking.value = false
    message.value = err.response?.status === 409 ? '已有新处理记录，本次未提交。请查看最新结果。'
      : [403,404].includes(err.response?.status) ? '记录已不可用或操作权限已改变。'
      : '暂时无法确认提交结果，请先查看最新记录。'
    if ([403,404].includes(err.response?.status)) record.value = null
  } finally { busy.value = false }
}
function sync() {
  if (!disposed && !mode.value && !busy.value) read()
}
onMounted(() => { read(); window.addEventListener('focus', sync) })
onUnmounted(() => { disposed = true; window.removeEventListener('focus', sync) })
</script>

<template>
  <section v-if="record || busy || message" class="risk-review" data-testid="audit-review" aria-label="风险核实">
    <header><ShieldCheck :size="18" />操作核实 <strong v-if="record">{{ current?.label || '未核实' }}</strong></header>
    <p v-if="record">{{ record.title }}</p>
    <p v-if="busy || message" role="status">{{ busy ? (checking ? '正在保存…' : '正在读取…') : message }}</p>
    <UiButton v-if="(!record || blocked) && !busy" size="sm" label="查看最新记录" @click="read" />
    <template v-if="record">
      <p v-if="!current" class="muted">请对照业务用途和授权范围。这条提示不代表违规。</p>
      <div v-if="admin && !blocked && (!busy || checking)" class="review-actions">
        <template v-if="!mode">
          <UiButton v-if="!current || current.status!=='pending'" variant="secondary" label="转为待办" @click="mode='pending'; message=''" />
          <UiButton v-else variant="primary" label="完成处理" @click="mode='resolved'; message=''" />
          <UiButton variant="secondary" :label="current && current.status!=='pending' ? '补充更正' : '核实正常'"
            @click="mode=current?.status==='resolved' ? 'resolved' : 'normal'; message=''" />
        </template>
        <form v-else ref="editor" @submit.prevent="checking ? save() : checking = true">
          <label>{{ mode==='pending' ? '需要核实什么' : '核实依据和处理结果' }}
            <textarea v-model="note" required maxlength="300" rows="3" :readonly="checking" placeholder="请填写原因，勿填密码等敏感信息" />
          </label>
          <p v-if="checking">{{ mode==='pending' ? '所有管理员都能看到这条待办。' : '将追加本次结论，并结束相关待办。' }}原记录保留。</p>
          <div class="review-actions">
            <UiButton v-if="checking" label="返回修改" variant="ghost" :disabled="busy" @click="checking=false" />
            <UiButton label="取消" variant="ghost" :disabled="busy" @click="reset" />
            <UiButton type="submit" :label="checking ? '确认提交' : '下一步'" variant="primary" :disabled="busy || !note.trim()" />
          </div>
        </form>
      </div>
      <p v-else-if="!admin" class="muted">你可以查看核实经过，由管理员处理。</p>
      <template v-if="current">
        <h4>核实经过</h4>
        <RecordFinder v-slot="{rows}" :items="record.history" :describe="describe" chronological label="查找核实记录" placeholder="经办人、日期或说明">
          <article v-for="row in rows" :key="row.revision">
            <b>{{ row.label }}</b> · {{ row.actor }} <time>{{ diagnosticTime(row.created_at) }}</time>
            <p>{{ row.note }}</p>
          </article>
        </RecordFinder>
      </template>
    </template>
  </section>
</template>

<style scoped>
.risk-review { margin:16px 0; border:1px solid var(--border-1); border-radius:12px; padding:14px; background:var(--brand-soft,#f1f6ff); font-size:14px; line-height:1.55; color:var(--text-1); }
header,.review-actions { display:flex; gap:8px; align-items:center; flex-wrap:wrap; }
header { font-weight:650; font-size:16px; }
header svg { color:var(--accent); }
header strong { margin-left:auto; font-size:13px; color:var(--accent); }
h4,p { margin:8px 0; }
p { white-space:pre-wrap; overflow-wrap:anywhere; }
form { scroll-margin-block: 90px 108px; }
form,textarea { width:100%; min-width:0; }
textarea { margin:6px 0; padding:10px; font:inherit; border:1px solid var(--border-1); border-radius:9px; box-sizing:border-box; background:var(--surface-1); color:inherit; resize:vertical; }
article { margin-top:8px; border-top:1px solid var(--border-1); padding:10px 0 0; }
time,.muted { font-size:13px; color:var(--text-2); }
</style>
