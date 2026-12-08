<script setup>
import { computed, onMounted, reactive, shallowRef } from 'vue'
import { ROLE_KEY, USER_KEY, errorDetail, http } from '../../lib/http'
import { expenseFormBody, requestDecisionBody, stateLabel } from '../../lib/expense-workflow'
import { UiButton } from '../ui'
import ExpenseWorkflowConfig from './ExpenseWorkflowConfig.vue'

const requests = shallowRef([])
const loading = shallowRef(false)
const listLoaded = shallowRef(false)
const listError = shallowRef('')
const nextOffset = shallowRef(null)
const creating = shallowRef(false)
const createError = shallowRef('')
const receipt = shallowRef('')
const form = reactive({ amount: '', expense_type: '', expense_date: '', description: '' })
const decisions = reactive({})
const submissionStorageKey = 'eb_expense_pending_' + (localStorage.getItem(USER_KEY) || '')
let pendingKey = null
try { pendingKey = sessionStorage.getItem(submissionStorageKey) } catch {}

const isAdministrator = computed(() => {
  try { return localStorage.getItem(ROLE_KEY) === 'admin' } catch (_) { return false }
})
const canSubmit = computed(() => Boolean(expenseFormBody(form, '')))
const stepLabels = { department: '部门一审', finance: '财务复核', central: '公司统一审批' }

function stateFor(id) {
  if (!decisions[id]) decisions[id] = { note: '', saving: false, conflict: false, error: '' }
  return decisions[id]
}

function readRequests(data) {
  if (!Array.isArray(data?.requests)) throw new Error('单据列表返回不完整')
  requests.value = data.requests
  const current = new Set(data.requests.map(row => row.id))
  for (const id of Object.keys(decisions)) {
    if (!current.has(id)) delete decisions[id]
    else decisions[id].conflict = false
  }
}

async function reload(offset = 0) {
  if (loading.value) return
  listError.value = ''
  loading.value = true
  try {
    const { data } = await http.get('/expense-workflows/requests', { params: { offset } })
    if (offset) {
      const combined = new Map([...requests.value, ...data.requests].map(row => [row.id, row]))
      readRequests({ requests: [...combined.values()] })
    } else {
      readRequests(data)
    }
    nextOffset.value = data.next_offset
    listLoaded.value = true
  } catch (failure) {
    listError.value = errorDetail(failure, '暂时无法读取费用单据。')
  } finally {
    loading.value = false
  }
}

function showReceipt(data) {
  if (!data?.id) throw new Error('单据回执缺少编号')
  const seen = requests.value.some(row => row.id === data.id)
  requests.value = seen ? requests.value.map(row => row.id === data.id ? data : row) : [data, ...requests.value]
}

function savePendingKey(key) {
  pendingKey = key
  try {
    if (key) sessionStorage.setItem(submissionStorageKey, key)
    else sessionStorage.removeItem(submissionStorageKey)
  } catch {}
}

async function reconcileSubmission() {
  if (!pendingKey) return false
  try {
    const { data } = await http.get(`/expense-workflows/requests/submissions/${encodeURIComponent(pendingKey)}`)
    showReceipt(data)
    savePendingKey(null)
    createError.value = ''
    receipt.value = '已找到上次提交的费用申请，请核对单据。'
    return true
  } catch (failure) {
    if (failure.response?.status !== 404) createError.value = '暂时无法核对上次提交，请重试。'
    return false
  }
}

async function submit() {
  if (creating.value || !canSubmit.value) return
  createError.value = ''
  receipt.value = ''
  creating.value = true
  try {
    if (!pendingKey) {
      const bytes = globalThis.crypto.getRandomValues(new Uint8Array(16))
      savePendingKey(Array.from(bytes, byte => byte.toString(16).padStart(2, '0')).join(''))
    }
    const { data } = await http.post('/expense-workflows/requests', expenseFormBody(form, pendingKey))
    showReceipt(data)
    receipt.value = '费用申请已提交。'
    savePendingKey(null)
    Object.assign(form, { amount: '', expense_type: '', expense_date: '', description: '' })
    await reload()
  } catch (failure) {
    createError.value = errorDetail(failure, '申请结果未确认，请刷新单据后核对。')
    if (!failure.response || failure.response.status >= 500 || failure.response.status === 409) {
      await reconcileSubmission()
    }
  } finally {
    creating.value = false
  }
}

async function decide(request, decision) {
  const state = stateFor(request.id)
  if (state.saving || state.conflict || loading.value) return
  const body = requestDecisionBody(request, decision, state.note)
  if (!body) {
    state.error = decision === 'reject' ? '请填写驳回理由。' : '单据状态有变化，请重新读取。'
    return
  }
  state.error = ''
  state.saving = true
  const action = decision === 'withdraw' ? 'withdraw' : 'decision'
  try {
    const { data } = await http.put(`/expense-workflows/requests/${encodeURIComponent(request.id)}/${action}`, body)
    showReceipt(data)
    state.note = ''
  } catch (failure) {
    state.conflict = !failure.response || [403, 404, 409].includes(failure.response.status)
    state.error = errorDetail(failure, '处理结果未确认，请刷新单据。')
  } finally {
    state.saving = false
  }
}

async function refresh() {
  await reload()
  if (!creating.value) await reconcileSubmission()
}

onMounted(() => {
  if (location.hash === '#expense-workflow-title') {
    document.getElementById('expense-workflow-title')?.scrollIntoView({ block: 'start' })
  }
  void refresh()
})
</script>

<template>
  <section class="workflow" data-testid="expense-workflow-panel" aria-labelledby="expense-workflow-title">
    <header class="workflow__header">
      <h4 id="expense-workflow-title">费用审批</h4>
      <UiButton label="刷新单据" size="sm" :loading="loading" data-testid="expense-request-refresh" @click="refresh" />
    </header>
    <ExpenseWorkflowConfig v-if="isAdministrator" />

    <form class="workflow__form" data-testid="expense-request-form" @submit.prevent="submit">
      <fieldset class="workflow__fields" :disabled="creating">
        <legend>申请报销</legend>
        <label>金额（元）<input v-model="form.amount" inputmode="decimal" required data-testid="expense-request-amount" /></label>
        <label>费用类型<input v-model="form.expense_type" maxlength="80" required data-testid="expense-request-type" /></label>
        <label>发生日期<input v-model="form.expense_date" type="date" required data-testid="expense-request-date" /></label>
        <label class="workflow__full">费用用途<textarea v-model="form.description" rows="3" maxlength="1000" required data-testid="expense-request-description" /></label>
      </fieldset>
      <p>系统按企业审批规则分配审批人。审批通过后由企业办理后续报销。</p>
      <p v-if="createError" role="alert">{{ createError }}</p>
      <UiButton type="submit" label="提交费用申请" variant="primary" :loading="creating" :disabled="!canSubmit"
        data-testid="expense-request-submit" />
      <p v-if="receipt" role="status">{{ receipt }}</p>
    </form>

    <div class="workflow__list" data-testid="expense-request-list">
      <h5>单据进度</h5>
      <p v-if="listError" role="alert">{{ listError }}</p>
      <p v-else-if="loading" role="status">正在读取费用单据…</p>
      <p v-else-if="listLoaded && !requests.length">暂无费用单据。</p>
      <article v-for="request in requests" :key="request.id" class="workflow__request" data-testid="expense-request-row"
        :data-expense-request-id="request.id">
        <header class="workflow__header">
          <h6>{{ request.expense_type }} · {{ request.amount }} 元</h6>
          <strong data-testid="expense-request-status">{{ stateLabel(request.status) }}</strong>
        </header>
        <p>{{ request.expense_date }} · {{ request.department_name || request.department }} · {{ request.applicant }}</p>
        <p v-if="request.current_approver" data-testid="expense-request-current-approver">
          当前审批人 {{ request.current_approver }}
        </p>
        <p class="workflow__note">{{ request.description }}</p>
        <ol>
          <li v-for="step in request.steps" :key="step.sequence" data-testid="expense-request-step">
            {{ stepLabels[step.scope] || `第${step.sequence}级` }} ·
            {{ step.approver ? step.approver + ' · ' : '' }}{{ stateLabel(step.status) }}
            <div v-if="step.note" class="workflow__note">{{ step.note }}</div>
          </li>
        </ol>
        <div v-if="(request.can_decide || request.can_withdraw) && request.status === 'pending'" class="workflow__actions">
          <label>审批意见<textarea :value="decisions[request.id]?.note || ''" rows="2" maxlength="1000" data-testid="expense-request-note"
            :disabled="decisions[request.id]?.saving || decisions[request.id]?.conflict"
            @input="event => { stateFor(request.id).note = event.target.value }" /></label>
          <p v-if="decisions[request.id]?.error" role="alert">{{ decisions[request.id].error }}</p>
          <UiButton v-if="request.can_decide" label="批准" variant="primary" :loading="decisions[request.id]?.saving"
            :disabled="loading || decisions[request.id]?.conflict" data-testid="expense-request-approve" @click="decide(request, 'approve')" />
          <UiButton v-if="request.can_decide" label="驳回" variant="danger" :disabled="loading || decisions[request.id]?.saving || decisions[request.id]?.conflict"
            data-testid="expense-request-reject" @click="decide(request, 'reject')" />
          <UiButton v-if="request.can_withdraw" label="撤回申请" :disabled="loading || decisions[request.id]?.saving || decisions[request.id]?.conflict"
            data-testid="expense-request-withdraw" @click="decide(request, 'withdraw')" />
        </div>
      </article>
      <UiButton v-if="nextOffset != null" label="加载更多单据" :loading="loading" @click="reload(nextOffset)" />
    </div>
  </section>
</template>

<style scoped>
.workflow { display: grid; gap: 1rem; margin-block: 1rem; }
.workflow__header { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: .5rem; }
.workflow__header h4, .workflow__header h6 { margin: 0; }
.workflow__header h6 { font-size: 1rem; }
.workflow__form, .workflow__request { padding: 1rem; border: 1px solid var(--border-1); border-radius: .75rem; }
.workflow__fields { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 13rem), 1fr)); gap: .75rem; border: 0; padding: 0; }
.workflow__fields legend { margin-block-end: .35rem; font-weight: 600; }
.workflow__full { grid-column: 1 / -1; }
.workflow label { display: grid; gap: .35rem; }
.workflow input, .workflow textarea { inline-size: 100%; min-inline-size: 0; padding: .65rem; border-radius: .5rem; border: 1px solid var(--border-2); color: inherit; background: var(--surface-1); font: inherit; }
.workflow__list, .workflow__request { display: grid; gap: .75rem; }
.workflow__list p, .workflow__list h5, .workflow__list ol { margin-block: 0; }
.workflow__note { white-space: pre-wrap; overflow-wrap: anywhere; }
.workflow__actions { display: flex; flex-wrap: wrap; gap: .5rem; }
.workflow__actions label, .workflow__actions p { flex: 1 0 100%; }
</style>
