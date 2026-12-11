<script setup>
import { computed, nextTick, onMounted, reactive, shallowRef } from 'vue'
import { USER_KEY, errorDetail, http } from '../../lib/http'
import {
  expenseAmount, expenseFormBody, expenseStepLabel, readPendingExpense, requestDecisionBody, savePendingExpense, stateLabel,
} from '../../lib/expense-workflow'
import { UiButton } from '../ui'
import ExpenseRequestDetail from './ExpenseRequestDetail.vue'

const props = defineProps({ view: { type: String, default: 'own' } })
const reviewer = computed(() => props.view === 'assigned')
const listView = shallowRef(props.view)

const requests = shallowRef([])
const loading = shallowRef(false)
const listLoaded = shallowRef(false)
const listError = shallowRef('')
const nextOffset = shallowRef(null)
const creating = shallowRef(false)
const checkingSubmission = shallowRef(false)
const createError = shallowRef('')
const receipt = shallowRef('')
const selectedId = shallowRef('')
const username = globalThis.localStorage?.getItem(USER_KEY) || ''
const pendingSubmission = shallowRef(!reviewer.value && username ? readPendingExpense(username) : null)
const formOpen = shallowRef(Boolean(pendingSubmission.value?.fields))
const filter = shallowRef('all')
const requestList = shallowRef(null)
const formElement = shallowRef(null)
const formTrigger = shallowRef(null)
const detailRegion = shallowRef(null)
const emptyForm = { amount: '', expense_type: '', expense_date: '', description: '' }
const form = reactive({ ...emptyForm, ...pendingSubmission.value?.fields })
const decisions = reactive({})
const blankDecision = { note: '', saving: false, conflict: false, error: '' }
let listRevision = 0

const canSubmit = computed(() => !checkingSubmission.value && Boolean(expenseFormBody(form, '')))
const submissionUncertain = '暂时无法确认是否提交成功。可以先核对结果，或用原内容重试。'
const visibleRequests = computed(() => requests.value.filter(row => filter.value === 'all'
  || (filter.value === 'pending') === (row.status === 'pending')))
const selected = computed(() => visibleRequests.value.find(row => row.id === selectedId.value))
const acting = computed(() => Object.values(decisions).some(item => item.saving))
const ownFilters = [{ id: 'all', label: '全部' }, { id: 'pending', label: '审批中' }, { id: 'closed', label: '已结束' }]

function stateFor(id) {
  if (!decisions[id]) decisions[id] = { ...blankDecision }
  return decisions[id]
}

function selectRequest(id) {
  selectedId.value = id
  nextTick(() => detailRegion.value?.focus())
}

function returnToList() {
  const id = selectedId.value
  selectedId.value = ''
  nextTick(() => {
    const options = requestList.value?.querySelectorAll('[data-expense-request-id]') || []
    const previous = Array.from(options).find(button => button.dataset.expenseRequestId === id)
    const target = previous || requestList.value
    target?.focus()
  })
}

function openForm() {
  formOpen.value = true
  selectedId.value = ''
  nextTick(() => formElement.value?.querySelector('input')?.focus())
}

function closeForm() {
  formOpen.value = false
  nextTick(() => formTrigger.value?.querySelector('button')?.focus())
}

function editNote(id, note) {
  const state = stateFor(id)
  state.note = note
  if (!state.conflict) state.error = ''
}

function changeView(view) {
  if (view === listView.value || acting.value) return
  listView.value = view
  selectedId.value = ''
  requests.value = []
  listLoaded.value = false
  nextOffset.value = null
  reload()
}

function listStatus(row) {
  if (listView.value === 'handled') {
    const step = row.steps.find(item => item.sequence === row.handled_step)
    if (step) return stateLabel(step.status)
  }
  if (row.blocked) return '审批暂停'
  if (row.status === 'pending') {
    const step = row.steps.find(item => item.sequence === row.current_step)
    if (step) return `待${expenseStepLabel(step)}`
  }
  return stateLabel(row.status)
}
function readRequests(rows, append = false) {
  if (!Array.isArray(rows)) throw new Error('单据列表返回不完整')
  const refreshed = new Map(rows.map(row => [row.id, row]))
  requests.value = append ? [...new Map([...requests.value.map(row => [row.id, row]), ...refreshed]).values()] : rows
  for (const id of Object.keys(decisions)) {
    if (!append && !refreshed.has(id)) delete decisions[id]
    else if (refreshed.has(id) && decisions[id].conflict) Object.assign(decisions[id], { conflict: false, error: '' })
  }
}

async function reload(offset = 0) {
  if (offset && loading.value) return
  const revision = ++listRevision
  listError.value = ''
  loading.value = true
  try {
    const { data } = await http.get('/expense-workflows/requests', { params: { offset, view: listView.value } })
    if (revision !== listRevision) return
    readRequests(data?.requests, offset > 0)
    nextOffset.value = data.next_offset
    listLoaded.value = true
  } catch (failure) {
    if (revision !== listRevision) return
    if ([401, 403].includes(failure.response?.status)) {
      readRequests([])
      nextOffset.value = null
      selectedId.value = ''
    }
    listError.value = errorDetail(failure, '暂时无法读取费用单据。')
  } finally {
    if (revision === listRevision) loading.value = false
  }
}

function showReceipt(data) {
  if (!data?.id) throw new Error('单据回执缺少编号')
  const seen = requests.value.some(row => row.id === data.id)
  requests.value = seen ? requests.value.map(row => row.id === data.id ? data : row) : [data, ...requests.value]
}

function setPendingSubmission(value) {
  pendingSubmission.value = value
  if (username) savePendingExpense(username, value)
}

function finishSubmission(data, message) {
  showReceipt(data)
  setPendingSubmission(null)
  createError.value = ''
  Object.assign(form, emptyForm)
  formOpen.value = false
  filter.value = 'all'
  selectRequest(data.id)
  receipt.value = message
}

async function reconcileSubmission() {
  const pending = pendingSubmission.value
  if (!pending || checkingSubmission.value) return
  checkingSubmission.value = true
  try {
    const { data } = await http.get(`/expense-workflows/requests/submissions/${encodeURIComponent(pending.key)}`)
    finishSubmission(data, '已找到上次提交的费用申请，请核对单据。')
  } catch (failure) {
    createError.value = failure.response?.status === 404 ? submissionUncertain : '暂时无法核对上次提交，请稍后重试。'
  } finally {
    checkingSubmission.value = false
  }
}

async function submit() {
  if (creating.value || !canSubmit.value) return
  createError.value = ''
  receipt.value = ''
  creating.value = true
  try {
    if (!pendingSubmission.value?.fields) {
      const bytes = globalThis.crypto.getRandomValues(new Uint8Array(16))
      const key = pendingSubmission.value?.key || Array.from(bytes, byte => byte.toString(16).padStart(2, '0')).join('')
      setPendingSubmission({ key, fields: { ...form } })
    }
    const { key, fields } = pendingSubmission.value
    const { data } = await http.post('/expense-workflows/requests', expenseFormBody(fields, key))
    finishSubmission(data, '费用申请已提交。')
    await reload()
  } catch (failure) {
    const status = failure.response?.status
    if ([400, 422].includes(status)) {
      setPendingSubmission(null)
      createError.value = errorDetail(failure, '请核对费用申请后重新提交。')
    } else {
      createError.value = submissionUncertain
      if (status !== 401 && status !== 403) await reconcileSubmission()
    }
  } finally {
    creating.value = false
  }
}

async function decide(request, decision) {
  const requiredView = decision === 'withdraw' ? 'own' : 'assigned'
  if (listView.value !== requiredView) return
  const state = stateFor(request.id)
  if (state.saving || state.conflict || loading.value) return
  const body = requestDecisionBody(request, decision, state.note)
  if (!body) {
    state.error = decision === 'reject' ? '请填写驳回理由。' : '单据状态有变化，请重新读取。'
    return
  }
  state.error = ''
  state.saving = true
  receipt.value = ''
  const action = decision === 'withdraw' ? 'withdraw' : 'decision'
  try {
    const { data } = await http.put(`/expense-workflows/requests/${encodeURIComponent(request.id)}/${action}`, body)
    if (requiredView === 'assigned' && !data.can_decide) {
      requests.value = requests.value.filter(row => row.id !== data.id)
      returnToList()
      const stage = expenseStepLabel(request.steps.find(step => step.sequence === request.current_step))
      const nextStage = expenseStepLabel(data.steps.find(step => step.sequence === data.current_step))
      receipt.value = decision === 'approve' && data.status === 'pending' && nextStage
        ? `已批准${stage}，单据已转${nextStage}。`
        : decision === 'approve' ? '已批准该单据。' : '已驳回该单据。'
      await reload()
    } else {
      showReceipt(data)
      if (decision === 'withdraw') {
        filter.value = 'all'
        receipt.value = '费用申请已撤回。'
      }
    }
    state.note = ''
  } catch (failure) {
    const status = failure.response?.status
    state.conflict = !status || status >= 500 || [403, 404, 409].includes(status)
    state.error = errorDetail(failure, '处理结果未确认，请刷新单据。')
  } finally {
    state.saving = false
  }
}

async function refresh() {
  await reload()
  if (!reviewer.value && !creating.value) await reconcileSubmission()
}

onMounted(refresh)
</script>

<template>
  <section class="expense-workspace" :data-testid="reviewer ? 'expense-review-panel' : 'expense-workflow-panel'"
    :aria-label="reviewer ? '费用审批' : '费用申请'">
    <header v-if="!reviewer" class="workspace-toolbar">
      <h2>我的费用申请</h2>
      <div v-if="!formOpen" ref="formTrigger" class="workspace-actions">
        <UiButton :label="pendingSubmission ? '继续核对上次提交' : '新建费用申请'" variant="primary" @click="openForm" />
      </div>
    </header>
    <form v-if="!reviewer" v-show="formOpen" ref="formElement" class="expense-form" data-testid="expense-request-form" @submit.prevent="submit">
      <header class="workspace-toolbar">
        <h3>{{ pendingSubmission ? '核对费用申请' : '新建费用申请' }}</h3>
        <UiButton label="收起表单" variant="ghost" :disabled="creating" @click="closeForm" />
      </header>
      <fieldset class="expense-form__fields" :disabled="creating || Boolean(pendingSubmission?.fields)">
        <label>金额（元）<input v-model="form.amount" inputmode="decimal" required data-testid="expense-request-amount" /></label>
        <label>费用类型<input v-model="form.expense_type" maxlength="80" required data-testid="expense-request-type" /></label>
        <label>发生日期<input v-model="form.expense_date" type="date" required data-testid="expense-request-date" /></label>
        <label class="expense-form__full">费用用途<textarea v-model="form.description" rows="3" maxlength="1000" required data-testid="expense-request-description" /></label>
      </fieldset>
      <p>提交后依次由部门一审和财务复核。</p>
      <p v-if="createError" role="alert">{{ createError }}</p>
      <div class="workspace-actions">
        <UiButton v-if="pendingSubmission" label="核对上次提交" variant="secondary"
          :loading="checkingSubmission" :disabled="creating" @click="reconcileSubmission" />
        <UiButton type="submit" :label="pendingSubmission?.fields ? '用原内容重试' : '提交费用申请'"
          variant="primary" :loading="creating" :disabled="!canSubmit"
          data-testid="expense-request-submit" />
      </div>
    </form>

    <p v-if="receipt" class="workspace-message" role="status">{{ receipt }}</p>
    <div class="workspace-panes" :class="{ 'workspace-panes--detail': selected }">
      <section ref="requestList" class="expense-list" tabindex="-1" aria-label="费用单据列表" data-testid="expense-request-list">
        <header class="expense-list__toolbar">
          <div v-if="reviewer" role="group" aria-label="审批列表">
            <UiButton label="待我审批" size="sm" :variant="listView === 'assigned' ? 'secondary' : 'ghost'"
              :aria-pressed="listView === 'assigned'" :disabled="acting" @click="changeView('assigned')" />
            <UiButton label="已处理" size="sm" :variant="listView === 'handled' ? 'secondary' : 'ghost'"
              :aria-pressed="listView === 'handled'" :disabled="acting" @click="changeView('handled')" />
          </div>
          <div v-else role="group" aria-label="申请状态">
            <UiButton v-for="item in ownFilters" :key="item.id" :label="item.label" size="sm"
              :variant="filter === item.id ? 'secondary' : 'ghost'" :aria-pressed="filter === item.id" @click="filter = item.id" />
          </div>
          <UiButton label="刷新" variant="ghost" size="sm" :loading="loading" :disabled="acting" data-testid="expense-request-refresh" @click="refresh" />
        </header>
        <p v-if="listError" class="expense-list__empty" role="alert">{{ listError }}</p>
        <p v-else-if="loading && !visibleRequests.length" class="expense-list__empty" role="status">正在读取费用单据…</p>
        <p v-else-if="listLoaded && !visibleRequests.length" class="expense-list__empty">
          {{ listView === 'assigned' ? '暂无分配给你的待审批单据。' : listView === 'handled' ? '暂无已处理的费用单据。'
            : filter === 'all' ? '暂无费用申请。' : '当前已加载的单据中没有符合此状态的申请。' }}
        </p>
        <ul v-if="visibleRequests.length" class="expense-list__rows">
          <li v-for="request in visibleRequests" :key="request.id">
            <button type="button" class="expense-list__row" data-testid="expense-request-row"
              :aria-pressed="selectedId === request.id" :data-expense-request-id="request.id" @click="selectRequest(request.id)">
              <span class="expense-list__name">{{ request.expense_type }}</span>
              <strong class="expense-list__amount">¥{{ expenseAmount(request.amount) }}</strong>
              <span class="expense-list__context">
                {{ reviewer ? request.applicant + ' · ' : '' }}{{ request.department_name || request.department }} · {{ request.expense_date }}
              </span>
              <span class="expense-list__status">{{ listStatus(request) }}</span>
            </button>
          </li>
        </ul>
        <UiButton v-if="nextOffset != null" class="expense-list__more" label="加载更多单据" :loading="loading" @click="reload(nextOffset)" />
      </section>
      <div v-if="selected" ref="detailRegion" tabindex="-1" class="expense-workspace__detail">
        <ExpenseRequestDetail :request="selected" :view="listView" :decision="decisions[selected.id] || blankDecision"
          :loading="loading" @back="returnToList" @note="editNote(selected.id, $event)"
          @refresh="refresh" @decide="decide(selected, $event)" />
      </div>
      <p v-else-if="visibleRequests.length" class="expense-workspace__placeholder">选择左侧单据，查看详情和审批进度。</p>
    </div>
  </section>
</template>

<style scoped>
.expense-workspace { display: grid; gap: 16px; min-width: 0; margin-block: 16px; color: var(--text-1); container: expenses / inline-size; }
.workspace-toolbar, .workspace-actions { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px 16px; }
.workspace-toolbar h2, .workspace-toolbar h3 { margin: 0; }
.workspace-toolbar h2 { font-size: clamp(1.25rem, 2.5vw, 1.65rem); }
.workspace-toolbar h3 { font-size: 1.125rem; }
.workspace-actions { justify-content: flex-end; }
.workspace-panes { display: grid; grid-template-columns: minmax(17rem, 2fr) minmax(0, 3fr); gap: 12px; align-items: start; }
.expense-list, .expense-workspace__detail, .expense-workspace__placeholder { min-width: 0; border: 1px solid var(--border-1); border-radius: var(--r-md); background: var(--surface-1); }
.expense-workspace__placeholder { margin: 0; padding: 24px; color: var(--text-2); }
.expense-list__toolbar { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 6px; padding: 8px; border-bottom: 1px solid var(--border-1); }
.expense-list__toolbar [role='group'] { display: flex; flex-wrap: wrap; gap: 2px; }
.expense-list__rows { list-style: none; margin: 0; padding: 0; }
.expense-list__rows li + li { border-top: 1px solid var(--border-1); }
.expense-list__row { width: 100%; display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: start; gap: 6px 8px; background: transparent; border: 0; border-inline-start: 3px solid transparent; padding: 14px 12px; font: inherit; color: inherit; text-align: start; cursor: pointer; }
.expense-list__row:hover { background: var(--surface-2); }
.expense-list__row[aria-pressed='true'] { background: color-mix(in srgb, var(--accent) 8%, var(--surface-2)); border-inline-start-color: var(--accent); }
.expense-list__row:focus-visible, .expense-workspace__detail:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; }
.expense-list__name { font-weight: 650; overflow-wrap: anywhere; }
.expense-list__amount { font-size: .92rem; font-variant-numeric: tabular-nums; }
.expense-list__context, .expense-list__status { font-size: .78rem; color: var(--text-2); overflow-wrap: anywhere; }
.expense-list__status { text-align: end; }
.expense-list__empty { margin: 0; padding: 18px 12px; color: var(--text-2); }
.expense-list__more { margin: 10px 12px; }
.expense-form { display: grid; gap: 16px; padding: clamp(16px, 3vw, 24px); border-radius: var(--r-md); border: 1px solid var(--border-1); background: var(--surface-1); }
.expense-form__fields { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 10rem), 1fr)); gap: 12px; border: 0; padding: 0; margin: 0; min-width: 0; }
.expense-form__full { grid-column: 1 / -1; }
.expense-form label { display: grid; gap: 5px; min-width: 0; }
.expense-form input, .expense-form textarea { inline-size: 100%; min-inline-size: 0; padding: 10px 12px; border-radius: var(--r-sm); border: 1px solid var(--border-2); color: inherit; background: var(--surface-2); font: inherit; }
.expense-form textarea { resize: vertical; }
.expense-form p { margin: 0; color: var(--text-2); }
.expense-form [role='alert'], .expense-list__empty[role='alert'] { color: var(--danger); }
.workspace-message { margin: 0; padding: 10px 14px; color: var(--text-1); background: var(--surface-2); border-inline-start: 3px solid var(--success); border-radius: var(--r-sm); }
@container expenses (width < 43rem) {
  .workspace-panes { grid-template-columns: minmax(0, 1fr); }
  .workspace-panes--detail .expense-list, .expense-workspace__placeholder { display: none; }
}
</style>
