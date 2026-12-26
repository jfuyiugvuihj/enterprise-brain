<script setup>
import { UiButton } from './ui'
import { computed, inject, nextTick, onActivated, ref, watch } from 'vue'
import WorkShortcuts from './WorkShortcuts.vue'
import { useRouter } from 'vue-router'
import { ArrowRight, BriefcaseBusiness, ChartNoAxesColumnIncreasing, FileText, Search, X } from 'lucide-vue-next'
import { useWorkspaceAccess } from '../composables/useWorkspaceAccess'
import { expenseDraft, storedExpenseDraft } from '../lib/expense-intake'
import { expenseAmount, expenseStepLabel, stateLabel } from '../lib/expense-workflow'
import { USER_KEY, http } from '../lib/http'

const props = defineProps({ session: String, text: String, busy: Boolean })
const emit = defineEmits(['search', 'templates', 'report', 'clear', 'business', 'analyze'])
const router = useRouter()
const access = useWorkspaceAccess()
const handoff = inject('assistantExpense', null)
const username = globalThis.localStorage?.getItem(USER_KEY)
const business = ref(false)
const saved = ref(false)
function refreshDraft() {
  saved.value = Boolean(storedExpenseDraft(username))
}
watch([business, () => handoff?.value], refreshDraft, { immediate: true })
onActivated(refreshDraft)
function browse(id = '') {
  if (!handoff || !access.value.canUpload) return
  handoff.value = { session: props.session, browse: true, target: id, request: current.value }
  router.push({ name: 'expense-approval', query: { from: 'chat' } })
}
const panel = ref(null)
const businessButton = ref(null)
const ticket = computed(() => handoff?.value?.session === props.session ? handoff.value : null)
const checking = ref(false)
const recent = ref(null)
const checked = ref(false)
const error = ref('')
const current = computed(() => ticket.value?.request)
const progress = computed(() => {
  const row = current.value
  if (!row) return ''
  const step = row.steps?.find(item => item.sequence === row.current_step)
  if (row.blocked) return '审批暂停，请查看详情'
  return row.status === 'pending' && step ? '等待' + expenseStepLabel(step) : stateLabel(row.status)
})
watch(() => props.session, () => { business.value = false; error.value = '' })
function toggle() {
  business.value = !business.value
  if (business.value) emit('business')
  nextTick(() => (business.value ? panel : businessButton).value?.focus({ preventScroll: !business.value }))
}
function draft() {
  if (!handoff || props.busy || !props.session || !access.value.canUpload) return
  handoff.value = { session: props.session, fields: expenseDraft(props.text), source: props.text, open: true,
    request: current.value }
  router.push({ name: 'expense-approval', query: { from: 'chat' } })
}
async function check() {
  const task = ticket.value
  if (!task?.request?.id) return router.push({ name: 'expense-approval' })
  if (checking.value) return
  checking.value = true
  business.value = false
  checked.value = false
  nextTick(() => recent.value?.scrollIntoView({ block: 'nearest' }))
  error.value = ''
  try {
    const id = task.request.id
    const { data } = await http.get('/expense-workflows/requests/' + encodeURIComponent(id))
    if (task !== ticket.value) return
    if (data.id !== id) throw new Error()
    handoff.value = { ...task, request: data }
    checked.value = true
  } catch (e) {
    if (task !== ticket.value) return
    error.value = [403, 404].includes(e.response?.status) ? '已无法查看这张申请，请到费用申请核对。' : '暂时无法查询，请重试。'
  } finally {
    checking.value = false
  }
}
watch(() => ticket.value?.request?.id, id => {
  error.value = ''
  if (!id) return
  business.value = false
  checked.value = false
  if (props.text === ticket.value?.source) emit('clear')
}, { immediate: true })
defineExpose({ check })
</script>

<template>
  <div class="quick-start">
    <WorkShortcuts v-if="access.canAnalyze" :session="session" :busy="busy" @analyze="emit('analyze', $event)" />
    <div class="quick-actions">
      <UiButton custom-layout :disabled="busy" @click="emit('search')"><Search /><span>查找资料<small>搜文件和记录</small></span></UiButton>
      <UiButton custom-layout v-if="access.canAnalyze" :disabled="busy" @click="business = false; emit('templates')"><ChartNoAxesColumnIncreasing /><span>分析数据<small>选择分析模板</small></span></UiButton>
      <UiButton custom-layout v-if="access.canAnalyze" :disabled="busy" @click="emit('report')"><FileText /><span>生成报告<small>从数据开始</small></span></UiButton>
      <UiButton custom-layout v-if="access.canUpload" ref="businessButton" :disabled="busy" :aria-expanded="business" @click="toggle">
        <BriefcaseBusiness /><span>办理业务<small>报销和进度</small></span>
      </UiButton>
    </div>
    <section v-if="access.canUpload && business" ref="panel" class="expense-launch" tabindex="-1" @keydown.esc.stop="toggle">
      <header><h3>费用报销</h3><UiButton custom-layout aria-label="收起费用报销" @click="toggle"><X :size="18" /></UiButton></header>
      <p>在上方输入日期、费用类型和金额，也可以直接填表。</p>
      <footer>
        <UiButton custom-layout @click="browse()">查申请进度</UiButton>
        <UiButton custom-layout data-testid="expense-selfcheck-entry" @click="router.push({ name: 'expense-selfcheck', query: { from: 'chat' } })">核对报销标准</UiButton>
        <UiButton custom-layout class="primary" :disabled="busy" @click="draft">{{ saved ? '继续填写草稿' : '起草费用申请' }} <ArrowRight :size="17" /></UiButton>
      </footer>
    </section>
    <div v-if="access.canUpload && current" ref="recent" class="recent-request" role="status">
      <div><strong>{{ current.expense_date }} · {{ current.expense_type }} · {{ expenseAmount(current.amount) }} 元</strong>
        <p>{{ checking ? '正在核对进度…' : error || (checked ? '刚刚核对，' : '已提交，') + progress }}</p>
      </div>
      <UiButton custom-layout :disabled="checking" @click="check">{{ error ? '重试' : '查最新进度' }}</UiButton>
      <UiButton custom-layout @click="browse(current.id)">查看申请</UiButton>
    </div>
  </div>
</template>

<style scoped>
.quick-start { container-type: inline-size; color: var(--text-1); }
.quick-actions { display: grid; grid-template-columns: repeat(4,minmax(0,1fr)); gap: 12px; }
.quick-start button { font: inherit; border: 0; background: none; cursor: pointer; color: inherit; min-height: 40px; display: inline-flex; gap: 8px; align-items: center; }
.quick-start button:disabled { opacity: .6; cursor: default; }
.quick-start button:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.quick-start .quick-actions button { text-align: left; padding: 16px; gap: 12px; background: white; border: 1px solid #dae4f2; border-radius: 10px; font-size: 16px; font-weight: 650; box-shadow: 0 3px 9px #23489006; }
.quick-actions svg { color: var(--accent); flex: none; }
.quick-actions small { display: block; color: #546886; font-size: 13px; font-weight: 400; margin-top: 4px; }
.quick-start button:hover { color: var(--accent); }
.quick-start .quick-actions button:is(:hover,[aria-expanded=true]) { border-color: #8cb9ff; background: #edf5ff; }
.expense-launch, .recent-request { margin-top: 24px; padding: 18px 22px; border: 1px solid #88abff; border-radius: 12px; background: white; box-shadow: 0 4px 16px #15428a08; outline: none; font-size: 15px; }
.expense-launch header, .expense-launch footer, .recent-request { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
.expense-launch header { justify-content: space-between; }
.quick-start p { margin: 5px 0; color: #536783; line-height: 1.6; }
.expense-launch footer { border-top: 1px solid #e3eaf5; margin-top: 18px; padding-top: 15px; }
.expense-launch button.primary { margin-left: auto; background: var(--accent); color: white; padding: 0 16px; border-radius: 8px; justify-content: center; }
.recent-request div { margin-right: auto; }
.recent-request button { color: var(--accent); }
@container (max-width: 700px) {
  .quick-actions { grid-template-columns: repeat(2,minmax(0,1fr)); gap: 9px; }
  .quick-start .quick-actions button { font-size: 14px; padding: 11px 8px; gap: 8px; }
  .quick-actions svg { width: 20px; }
  .quick-actions small { font-size: 12px; }
  .expense-launch, .recent-request { margin-top: 16px; padding: 12px 14px; font-size: 14px; }
  .recent-request { display: grid; grid-template-columns: 1fr 1fr; gap: 4px; }
  .recent-request div { grid-column: 1 / -1; }
  .recent-request button { justify-content: center; border-top: 1px solid #e1eafe; }
  .expense-launch footer { gap: 5px; margin-top: 10px; padding-top: 6px; }
  .expense-launch button.primary { width: 100%; min-height: 44px; }
}
@container (max-width: 315px) { .quick-actions small { display: none; } }
</style>
