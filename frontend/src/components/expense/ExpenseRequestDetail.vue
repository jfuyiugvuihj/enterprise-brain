<script setup>
import { useWorkspaceAccess } from '../../composables/useWorkspaceAccess'
const access = useWorkspaceAccess()
import { computed, ref } from 'vue'
import { ArrowLeft, Check, ReceiptText, X } from 'lucide-vue-next'
import { expenseAmount, expenseStepLabel, expenseTime, handledStepLabel, stateLabel } from '../../lib/expense-workflow'
import { UiButton } from '../ui'
import BusinessReferences from '../project-graph/BusinessReferences.vue'
import ExpenseAttachments from './ExpenseAttachments.vue'

const props = defineProps({
  request: { type: Object, required: true },
  view: { type: String, required: true },
  decision: { type: Object, required: true },
  loading: Boolean,
  copyBlocked: Boolean,
  ownRejected: Boolean,
})
defineEmits(['back', 'note', 'refresh', 'decide', 'copy'])

const materials = ref(null)
const currentStep = computed(() => props.request.steps.find(step => step.sequence === props.request.current_step))
const handledStep = computed(() => props.request.steps.find(step => step.sequence === props.request.handled_step))
const reviewing = computed(() => props.view === 'assigned' && props.request.can_decide
  && !props.request.blocked && props.request.status === 'pending' && currentStep.value?.status === 'pending')
const withdrawing = computed(() => access.value.canUpload && props.view === 'own' && props.request.can_withdraw && props.request.status === 'pending')
const disabled = computed(() => props.loading || props.decision.saving || props.decision.conflict)
const nextStep = computed(() => props.request.steps.find(step => step.sequence > props.request.current_step && step.status === 'waiting'))
const previous = computed(() => props.request.steps.filter(step => step.note || step.decided_at))
const statusText = computed(() => {
  if (props.view === 'handled' && handledStep.value) return handledStepLabel(handledStep.value)
  if (props.request.blocked) return '审批暂停'
  if (props.view === 'read' && props.request.status === 'pending' && currentStep.value?.status === 'pending') {
    return '待' + expenseStepLabel(currentStep.value)
  }
  if (!reviewing.value) return stateLabel(props.request.status)
  return { department: '待你一审', finance: '待你复核' }[currentStep.value.scope] || '待你审批'
})
const instruction = computed(() => ({
  department: '请核对这笔费用的业务用途。',
  finance: '请对照票据和报销标准核实金额。',
}[currentStep.value?.scope] || '请核对费用用途和申请金额。'))
</script>

<template>
  <article class="expense-detail" :class="{ 'expense-detail--review': reviewing }"
    data-testid="expense-request-detail" :aria-label="request.expense_type">
    <UiButton v-if="view !== 'read'" class="expense-detail__back" variant="ghost" label="返回单据列表"
      :disabled="decision.saving" @click="$emit('back')">
      <template #icon><ArrowLeft :size="18" /></template>
    </UiButton>
    <div class="expense-detail__document">
      <header>
        <div class="expense-detail__type">
          <ReceiptText class="expense-detail__icon" aria-hidden="true" />
          <h3>{{ request.expense_type }}</h3>
          <span class="expense-detail__status" :data-state="handledStep?.status || request.status" data-testid="expense-request-status">{{ statusText }}</span>
        </div>
        <div class="expense-detail__total">
          <small>申请金额</small>
          <strong>¥{{ expenseAmount(request.amount) }}</strong>
        </div>
      </header>
      <div v-for="step in previous" :key="step.sequence" class="expense-detail__opinion" :data-state="step.status">
        <div class="expense-detail__opinion-title">
          <strong>{{ step.status === 'withdrawn' ? '撤回记录' : expenseStepLabel(step) + '意见' }}</strong>
          <span>{{ stateLabel(step.status) }}</span>
        </div>
        <p v-if="step.note">{{ step.note }}</p>
        <p v-else-if="step.status !== 'withdrawn'">未填写意见</p>
        <small><span>{{ step.status === 'withdrawn' ? '申请人 ' + request.applicant : step.approver }}</span><time v-if="step.decided_at">{{ expenseTime(step.decided_at) }}</time></small>
      </div>
      <dl>
        <div><dt>申请人</dt><dd>{{ request.applicant }}</dd></div>
        <div><dt>所属部门</dt><dd>{{ request.department_name || request.department || '未填写' }}</dd></div>
        <div><dt>发生日期</dt><dd>{{ request.expense_date }}</dd></div>
        <div v-if="expenseTime(request.created_at)"><dt>提交时间</dt><dd>{{ expenseTime(request.created_at) }}</dd></div>
        <div class="expense-detail__purpose"><dt>费用用途</dt><dd>{{ request.description }}</dd></div>
      </dl>
      <BusinessReferences v-if="reviewing" :request="request" />
      <ExpenseAttachments v-if="view !== 'handled'" ref="materials" :request-id="request.id" />
      <section>
        <h4>{{ view === 'handled' ? '我的处理记录' : '审批进度' }}</h4>
        <p v-if="request.blocked && view !== 'handled'" role="status">审批已暂停，请等待管理员重新指派审批人。</p>
        <ol v-if="view !== 'handled'" class="expense-detail__timeline">
          <li data-state="approved">
            <span class="node"><Check :size="13" aria-hidden="true" /></span>
            <strong>提交申请</strong><small>已提交</small>
          </li>
          <li v-for="step in request.steps" :key="step.sequence" :data-state="step.status"
            :aria-current="step.status === 'pending' ? 'step' : undefined" data-testid="expense-request-step">
            <span class="node"><Check v-if="step.status === 'approved'" :size="13" aria-hidden="true" /><X v-else-if="step.status === 'rejected'" :size="13" aria-hidden="true" /></span>
            <strong>{{ expenseStepLabel(step) }}</strong>
            <small v-if="step.status === 'pending' && request.blocked">已暂停</small>
            <small v-else-if="step.status === 'pending' && request.current_approver" data-testid="expense-request-current-approver">{{ reviewing ? '待你处理' : '待 ' + request.current_approver + ' 处理' }}</small>
            <small v-else>{{ step.status === 'waiting' ? '未开始' : stateLabel(step.status) }}</small>
          </li>
        </ol>
      </section>
      <footer>
        <small :title="request.id">单据编号 {{ request.id }}</small>
        <template v-if="(view === 'own' || ownRejected) && access.canUpload && request.status === 'rejected'">
          <small v-if="copyBlocked">请先处理当前费用草稿或上次提交。</small>
          <UiButton v-else label="修改后重新申请" variant="secondary" data-testid="expense-request-copy" @click="$emit('copy')" />
        </template>
        <template v-if="withdrawing">
          <p v-if="decision.error" role="alert">{{ decision.error }}</p>
          <UiButton v-if="decision.conflict" label="刷新当前单据" :loading="loading" @click="$emit('refresh')" />
          <UiButton v-else label="撤回申请" :loading="decision.saving" :disabled="disabled" data-testid="expense-request-withdraw" @click="$emit('decide', 'withdraw')" />
        </template>
      </footer>
    </div>
    <section v-if="reviewing" class="expense-detail__decision">
      <h3>{{ expenseStepLabel(currentStep) }}</h3>
      <p>{{ instruction }}</p>
      <div class="expense-detail__materials" role="status">
        <p v-if="materials?.error">暂时无法核实附件，请在“票据和费用明细”中重新读取。</p>
        <p v-else-if="materials?.count == null">正在核对附件数量…</p>
        <p v-else-if="!materials.count" class="expense-detail__missing">本单未附材料，请先核实票据去向。</p>
        <p v-else>已附 {{ materials.count }} 份材料，请在“票据和费用明细”中核对原件。</p>
      </div>
      <label>
        <strong>审批意见</strong><small>驳回时必填</small>
        <textarea :value="decision.note" rows="5" maxlength="1000" data-testid="expense-request-note"
          :disabled="disabled" placeholder="填写你的意见" @input="$emit('note', $event.target.value)" />
      </label>
      <small>{{ nextStep ? '批准后转交' + expenseStepLabel(nextStep) : '批准后完成审批' }}</small>
      <p v-if="decision.error" role="alert">{{ decision.error }}</p>
      <UiButton v-if="decision.conflict" label="刷新当前单据" :loading="loading" @click="$emit('refresh')" />
      <div class="expense-detail__buttons">
        <UiButton label="驳回" variant="danger" :disabled="disabled" data-testid="expense-request-reject" @click="$emit('decide', 'reject')" />
        <UiButton label="批准" variant="primary" :disabled="disabled" data-testid="expense-request-approve" @click="$emit('decide', 'approve')" />
      </div>
      <small v-if="decision.saving" role="status">正在提交审批意见…</small>
    </section>
  </article>
</template>

<style scoped>
.expense-detail {
  --sheet-padding: clamp(16px, 2vw, 28px);
  display: grid; gap: 14px 20px; min-width: 0; color: var(--text-1); overflow-wrap: anywhere;
}
.expense-detail--review { grid-template-columns: minmax(0, 1.6fr) minmax(18rem, 1fr); }
.expense-detail__back { grid-column: 1 / -1; justify-self: start; color: var(--accent); padding-inline: 0 8px; }
.expense-detail__document, .expense-detail__decision {
  min-width: 0; padding: var(--sheet-padding); background: var(--surface-1); border: 1px solid var(--border-1); border-radius: var(--r-md);
}
.expense-detail :is(header, footer), .expense-detail__type { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; justify-content: space-between; }
.expense-detail__type { justify-content: start; }
.expense-detail__icon { width: 48px; height: 48px; box-sizing: border-box; padding: 10px; border-radius: 14px; background: color-mix(in srgb,var(--accent) 11%,transparent); color: var(--accent); }
.expense-detail h3, .expense-detail h4, .expense-detail p { margin: 0; }
.expense-detail h3 { font-size: clamp(1.25rem, 1.75vw, 1.6rem); line-height: 1.4; }
.expense-detail h4 { font-size: 1.05rem; }
.expense-detail__document section + section { margin-top: 20px; border-top: 1px solid var(--border-1); padding-top: 16px; }
.expense-detail small, .expense-detail dt { color: var(--text-2); font-size: .85rem; }
.expense-detail__total { display: grid; gap: 4px; text-align: end; }
.expense-detail__total strong { font-size: clamp(1.45rem, 2.4vw, 2rem); font-variant-numeric: tabular-nums; line-height: 1.2; }
.expense-detail__status { color: var(--text-2); font-size: .8rem; font-weight: 600; background: color-mix(in srgb,currentColor 9%,transparent); border-radius: 7px; padding: 4px 9px; }
.expense-detail__status[data-state='pending'] { color: #995002; background: #fff2d6; }
.expense-detail__status[data-state='approved'] { color: var(--success); }
.expense-detail__status[data-state='rejected'], .expense-detail [role='alert'] { color: var(--danger); }
.expense-detail dl { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 18px 14px; border-block: 1px solid var(--border-1); padding-block: 20px; margin-block: 20px; }
.expense-detail dd { margin: 4px 0 0; font-size: 1.03rem; line-height: 1.5; }
.expense-detail__purpose, .expense-detail__opinion p { grid-column: 1 / -1; white-space: pre-wrap; }
.expense-detail__timeline { display: flex; list-style: none; margin: 20px 0 0; padding: 0; }
.expense-detail__timeline li { flex: 1; position: relative; display: grid; justify-items: center; align-content: start; gap: 5px; text-align: center; font-size: .93rem; }
.expense-detail__timeline li:not(:last-child)::before { content: ''; position: absolute; left: 50%; top: 10px; height: 2px; width: 100%; background: var(--border-2); }
.expense-detail__timeline li[data-state='approved']::before { background: #26965b; }
.node { display: grid; place-items: center; position: relative; width: 21px; height: 21px; box-sizing: border-box; border: 3px solid var(--border-2); color: white; background: var(--surface-1); border-radius: 50%; margin-bottom: 4px; }
[data-state='pending'] .node { border: 5px solid var(--accent); }
[data-state='approved'] .node { border-color: #26965b; background: #26965b; }
[data-state='rejected'] .node { border-color: var(--danger); background: var(--danger); }
.expense-detail__opinion { margin-top: 12px; padding: 12px 14px; background: var(--surface-0); border-radius: var(--r-sm); }
.expense-detail__opinion-title, .expense-detail__opinion small { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 3px 10px; }
.expense-detail__opinion-title span { font-size: .83rem; font-weight: 600; }
.expense-detail__opinion[data-state="approved"] .expense-detail__opinion-title span { color: var(--success); }
.expense-detail__opinion[data-state="rejected"] .expense-detail__opinion-title span { color: var(--danger); }
.expense-detail__opinion small { margin-top: 6px; }
.expense-detail__opinion p { margin-top: 5px; line-height: 1.55; }
.expense-detail footer { margin-top: 20px; }
.expense-detail footer small { font-size: .77rem; }
.expense-detail__decision { display: grid; align-content: start; gap: 16px; border-top: 5px solid var(--accent); }
.expense-detail__materials { padding: 10px 12px; border-radius: var(--r-sm); background: var(--surface-0); line-height: 1.5; }
.expense-detail__missing { font-weight: 600; border-inline-start: 3px solid var(--danger); padding-inline-start: 8px; }
.expense-detail__decision label { margin-top: 8px; }
.expense-detail__decision label small { margin-inline-start: 10px; }
.expense-detail textarea { display: block; margin-top: 10px; width: 100%; box-sizing: border-box; resize: vertical; padding: 12px; border-radius: 10px; border: 1px solid var(--border-2); font: inherit; line-height: 1.55; color: inherit; background: var(--surface-1); }
.expense-detail__buttons { display: flex; gap: 12px; }
.expense-detail__buttons .ui-button { flex: 1; min-height: 44px; font-size: 1rem; }
@container expenses (width < 49rem) { .expense-detail--review { grid-template-columns: minmax(0,1fr); } }
@media (max-width: 600px) {
  .expense-detail__total { text-align: start; display: flex; flex-wrap: wrap; align-items: center; gap: 10px; }
  .expense-detail dl { padding-block: 14px; margin-block: 14px; gap: 12px 8px; }
  .expense-detail dd { font-size: .92rem; }
  .expense-detail__timeline small { font-size: .78rem; }
  .expense-detail__icon { width: 36px; height: 36px; padding: 7px; border-radius: 10px; }
  .expense-detail__decision { gap: 12px; }
  .expense-detail__timeline { flex-direction: column; margin-top: 12px; }
  .expense-detail__timeline li { grid-template-columns: 22px minmax(0, 1fr); gap: 2px 10px; text-align: start; justify-items: start; padding-bottom: 12px; }
  .expense-detail__timeline li:not(:last-child)::before { top: 10px; left: 10px; height: 100%; width: 2px; }
  .expense-detail__timeline .node { grid-row: span 2; }
  .expense-detail__timeline small { grid-column: 2; }
  .expense-detail :is(button,textarea) { scroll-margin-block: 16px calc(90px + env(safe-area-inset-bottom)); }
  .expense-detail textarea { height: 6.5em; }
}
</style>
