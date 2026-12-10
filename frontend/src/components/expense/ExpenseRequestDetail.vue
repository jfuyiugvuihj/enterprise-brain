<script setup>
import { computed } from 'vue'
import { expenseAmount, expenseStepLabel, expenseTime, stateLabel } from '../../lib/expense-workflow'
import { UiButton } from '../ui'

const props = defineProps({
  request: { type: Object, required: true },
  view: { type: String, required: true },
  decision: { type: Object, required: true },
  loading: Boolean,
})
defineEmits(['back', 'note', 'refresh', 'decide'])

const currentStep = computed(() => props.request.steps.find(step => step.sequence === props.request.current_step))
const handledStep = computed(() => props.request.steps.find(step => step.sequence === props.request.handled_step))
const reviewing = computed(() => props.view === 'assigned' && props.request.can_decide)
const withdrawing = computed(() => props.view === 'own' && props.request.can_withdraw)
const disabled = computed(() => props.loading || props.decision.saving || props.decision.conflict)
</script>

<template>
  <article class="expense-detail" data-testid="expense-request-detail" :aria-label="request.expense_type">
    <UiButton v-if="view !== 'read'" class="expense-detail__back" variant="ghost" label="返回单据列表" @click="$emit('back')" />
    <header class="expense-detail__header">
      <div>
        <p class="expense-detail__label">费用单据</p>
        <h3>{{ request.expense_type }}</h3>
        <p class="expense-detail__id" :title="request.id">{{ request.id }}</p>
      </div>
      <div class="expense-detail__total">
        <span class="expense-detail__label">申请金额</span>
        <strong><span>¥</span>{{ expenseAmount(request.amount) }}</strong>
        <span class="expense-detail__status" :data-status="request.blocked ? 'pending' : request.status" data-testid="expense-request-status">
          {{ request.blocked ? '审批暂停' : stateLabel(request.status) }}
        </span>
      </div>
    </header>
    <dl class="expense-detail__facts">
      <div><dt>申请人</dt><dd>{{ request.applicant }}</dd></div>
      <div><dt>所属部门</dt><dd>{{ request.department_name || request.department }}</dd></div>
      <div><dt>发生日期</dt><dd>{{ request.expense_date }}</dd></div>
      <div v-if="expenseTime(request.created_at)"><dt>提交时间</dt><dd>{{ expenseTime(request.created_at) }}</dd></div>
    </dl>
    <section class="expense-detail__section">
      <h4>费用用途</h4>
      <p class="expense-detail__note">{{ request.description }}</p>
    </section>
    <section class="expense-detail__section">
      <h4>{{ view === 'handled' ? '我的处理记录' : '审批进度' }}</h4>
      <p v-if="request.blocked && view !== 'handled'" class="expense-detail__paused">等待管理员重新指派审批人。</p>
      <p v-else-if="handledStep" class="expense-detail__summary">
        {{ expenseStepLabel(handledStep) }} · {{ stateLabel(handledStep.status) }}
      </p>
      <p v-else-if="request.current_approver" class="expense-detail__summary" data-testid="expense-request-current-approver">
        当前审批人 {{ request.current_approver }}<template v-if="currentStep"> · {{ expenseStepLabel(currentStep) }}</template>
      </p>
      <ol class="expense-detail__timeline">
        <li v-for="step in request.steps" :key="step.sequence" :data-status="step.status"
          :aria-current="view !== 'handled' && step.status === 'pending' ? 'step' : undefined" data-testid="expense-request-step">
          <div class="expense-detail__step">
            <strong>{{ expenseStepLabel(step) }}</strong><span>{{ stateLabel(step.status) }}</span>
          </div>
          <p v-if="step.approver || expenseTime(step.decided_at)" class="expense-detail__stamp">
            <span v-if="step.approver">{{ step.approver }}</span><time v-if="expenseTime(step.decided_at)" :datetime="step.decided_at">{{ expenseTime(step.decided_at) }}</time>
          </p>
          <p v-if="step.note" class="expense-detail__note expense-detail__opinion">{{ step.note }}</p>
        </li>
      </ol>
    </section>
    <footer v-if="request.status === 'pending' && (reviewing || withdrawing)" class="expense-detail__actions">
      <label v-if="reviewing" class="expense-detail__comment">
        <span>审批意见 <small>驳回时必填</small></span>
        <textarea :value="decision.note" rows="3" maxlength="1000" data-testid="expense-request-note" :disabled="disabled"
          @input="$emit('note', $event.target.value)" />
      </label>
      <p v-if="decision.error" role="alert">{{ decision.error }}</p>
      <div class="expense-detail__buttons">
        <UiButton v-if="decision.conflict" label="刷新当前单据" :loading="loading" @click="$emit('refresh')" />
        <template v-if="reviewing">
          <UiButton label="驳回" variant="danger" :disabled="disabled" data-testid="expense-request-reject" @click="$emit('decide', 'reject')" />
          <UiButton label="批准" variant="primary" :loading="decision.saving" :disabled="disabled" data-testid="expense-request-approve" @click="$emit('decide', 'approve')" />
        </template>
        <UiButton v-else label="撤回申请" :loading="decision.saving" :disabled="disabled" data-testid="expense-request-withdraw" @click="$emit('decide', 'withdraw')" />
      </div>
    </footer>
  </article>
</template>

<style scoped>
.expense-detail { background: var(--surface-1); color: var(--text-1); border-radius: var(--r-md); min-width: 0; overflow: hidden; }
.expense-detail__header, .expense-detail__facts, .expense-detail__section, .expense-detail__actions { padding: clamp(14px, 2.5vw, 22px); }
.expense-detail__header { display: flex; align-items: start; justify-content: space-between; gap: 12px 24px; flex-wrap: wrap; background: color-mix(in srgb, var(--accent) 5%, var(--surface-2)); }
.expense-detail__header > div { min-width: 0; }
.expense-detail h3 { font-size: clamp(1.35rem, 2.8vw, 1.85rem); line-height: 1.25; margin: 5px 0 6px; overflow-wrap: anywhere; }
.expense-detail h4 { font-size: .95rem; margin: 0 0 12px; }
.expense-detail__id, .expense-detail__label, .expense-detail dt, .expense-detail__stamp { color: var(--text-2); font-size: .8rem; }
.expense-detail p { margin: 0; }
.expense-detail__id { overflow-wrap: anywhere; font-variant-numeric: tabular-nums; }
.expense-detail__total { display: grid; justify-items: start; gap: 3px; }
.expense-detail__total strong { font-size: clamp(1.25rem, 4vw, 2.1rem); letter-spacing: -.025em; font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
.expense-detail__total strong span { color: var(--text-2); font-size: .7em; margin-inline-end: .15em; }
.expense-detail__status { font-size: .78rem; color: var(--text-2); border: 1px solid var(--border-2); border-radius: var(--r-pill); padding: 3px 9px; }
.expense-detail__status[data-status='pending'], .expense-detail__paused { color: var(--warning); }
.expense-detail__status[data-status='approved'] { color: var(--success); }
.expense-detail__status[data-status='rejected'] { color: var(--danger); }
.expense-detail__facts { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px 24px; margin: 0; }
.expense-detail dd { margin: 4px 0 0; overflow-wrap: anywhere; font-size: .91rem; }
.expense-detail__section, .expense-detail__actions { border-top: 1px solid var(--border-1); }
.expense-detail__note { white-space: pre-wrap; overflow-wrap: anywhere; line-height: 1.55; }
.expense-detail__summary { font-size: .85rem; color: var(--text-2); }
.expense-detail__timeline { list-style: none; padding: 0 0 0 6px; margin: 14px 0 0; }
.expense-detail__timeline li { position: relative; margin: 0; padding: 0 0 18px 17px; border-left: 1px solid var(--border-2); }
.expense-detail__timeline li:last-child { border-color: transparent; padding-bottom: 0; }
.expense-detail__timeline li::before { content: ''; position: absolute; inset: .36rem auto auto -5px; width: 9px; height: 9px; border: 1px solid var(--text-3); background: var(--surface-1); border-radius: 50%; }
.expense-detail__timeline li[data-status='pending']::before { background: var(--accent); border-color: var(--accent); }
.expense-detail__timeline li[data-status='approved']::before { background: var(--success); border-color: var(--success); }
.expense-detail__timeline li[data-status='rejected']::before { background: var(--danger); border-color: var(--danger); }
.expense-detail__step, .expense-detail__stamp { display: flex; align-items: baseline; flex-wrap: wrap; gap: 4px 10px; }
.expense-detail__step span { color: var(--text-2); font-size: .8rem; }
.expense-detail__timeline .expense-detail__stamp { margin-top: 4px; }
.expense-detail__timeline .expense-detail__opinion { margin-top: 8px; padding: 8px 12px; background: var(--surface-2); border-radius: var(--r-sm); }
.expense-detail__actions, .expense-detail__comment { display: grid; gap: 10px; }
.expense-detail__comment small { color: var(--text-2); margin-inline-start: 6px; }
.expense-detail textarea { width: 100%; min-width: 0; resize: vertical; border: 1px solid var(--border-2); border-radius: var(--r-sm); padding: 10px 12px; color: inherit; background: var(--surface-2); font: inherit; }
.expense-detail__actions [role='alert'] { color: var(--danger); }
.expense-detail__buttons { display: flex; justify-content: flex-end; flex-wrap: wrap; gap: 8px; }
.expense-detail__back { display: none; }
@container expenses (width < 43rem) {
  .expense-detail__back { display: inline-flex; margin: 8px 12px; }
}
</style>
