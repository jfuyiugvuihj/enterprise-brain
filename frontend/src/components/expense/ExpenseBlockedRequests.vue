<script setup>
import RecordFinder from '../ui/RecordFinder.vue'
import { onMounted, reactive, shallowRef, watch } from 'vue'
import { errorDetail, http } from '../../lib/http'
import { UiButton, UiSelect } from '../ui'
import { reviewerOptions } from './reviewer-options'

const props = defineProps({
  grants: { type: Array, required: true }, accounts: { type: Array, required: true }, departments: { type: Array, required: true },
})
const requests = shallowRef([])
const loading = shallowRef(false)
const error = shallowRef('')
const receipt = shallowRef('')
let revision = 0
const drafts = reactive({})

function candidates(request) {
  const step = request.steps.find(item => item.sequence === request.current_step)
  const kind = step?.scope || (request.current_step === 1 ? 'department' : 'finance')
  const otherNames = new Set(request.steps.map(item => item.approver).concat(request.applicant))
  const granted = new Set(props.grants.filter(grant => grant.kind === kind && !otherNames.has(grant.username)
    && (kind !== 'department' || grant.department === request.department)).map(grant => grant.username))
  return props.accounts.filter(person => granted.has(person.username) && (kind !== 'department'
    || person.department === request.department || person.department_ids?.includes(request.department)))
}

function describeBlocked(row) {
  return { id: row.id, label: [row.applicant, row.expense_type, row.amount + ' 元'].join(' · '),
    detail: [row.department_name || row.department, row.expense_date, row.current_approver].join(' · '),
    category: row.current_step === 1 ? '部门一审' : '财务复核', keywords: [row.id, row.description].join(' ') }
}
async function reload() {
  const mine = ++revision
  loading.value = true
  error.value = ''
  try {
    const byId = new Map()
    let offset = 0
    do {
      const { data } = await http.get('/expense-workflows/requests', { params: { view: 'blocked', offset } })
      if (revision !== mine) return
      for (const row of data.requests) byId.set(row.id, row)
      if (data.next_offset == null) break
      if (!Number.isSafeInteger(data.next_offset) || data.next_offset <= offset) throw Error('暂停单据分页异常')
      offset = data.next_offset
    } while (true)
    const rows = [...byId.values()]
    requests.value = rows
    for (const request of rows) {
      const current = drafts[request.id]
      if (!current || current.step !== request.current_step || current.previous !== request.current_approver) {
        drafts[request.id] = { step: request.current_step, previous: request.current_approver,
          approver: '', note: '', busy: false, error: '' }
      }
    }
  } catch (failure) {
    if (revision === mine) error.value = errorDetail(failure, '暂时无法读取暂停单据。')
  } finally {
    if (revision === mine) loading.value = false
  }
}

async function reassign(request) {
  const draft = drafts[request.id]
  const note = draft.note.trim()
  if (draft.busy || !note || !candidates(request).some(row => row.username === draft.approver)) return
  draft.busy = true
  draft.error = ''
  receipt.value = ''
  try {
    await http.put(`/expense-workflows/requests/${encodeURIComponent(request.id)}/reassign`, {
      approver: draft.approver, expected_step: draft.step, expected_approver: draft.previous, note,
    })
    receipt.value = '单据已重新指派。'
    await reload()
  } catch (failure) {
    draft.error = errorDetail(failure, '重新指派未确认，请刷新核对。')
  } finally {
    draft.busy = false
  }
}

onMounted(reload)
watch(() => props.grants, () => reload())
</script>

<template>
  <section class="blocked-card" data-testid="expense-blocked-panel" aria-labelledby="expense-blocked-heading">
    <header class="blocked-card__row">
      <h2 id="expense-blocked-heading">需要重新指派的单据</h2>
      <UiButton size="sm" label="刷新暂停单据" :loading="loading" @click="reload()" />
    </header>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-else-if="loading" role="status">正在读取暂停单据…</p>
    <p v-else-if="!requests.length">暂无暂停单据。</p>
    <p v-if="receipt" role="status">{{ receipt }}</p>
    <RecordFinder v-slot="{ rows }" :items="requests" :describe="describeBlocked" label="查找暂停单据" placeholder="申请人、审批人、部门或单号">
    <article v-for="request in rows" :key="request.id" class="blocked-card__request"
      data-testid="expense-blocked-row" :data-expense-request-id="request.id">
      <h3>{{ request.expense_type }} · {{ request.amount }} 元</h3>
      <p>{{ request.applicant }} · {{ request.department_name || request.department }}</p>
      <p>{{ request.expense_date }} · {{ request.description }}</p>
      <small>单据编号 {{ request.id }}</small>
      <p>原审批人 {{ request.current_approver }}，{{ request.current_step === 1 ? '部门一审' : '财务复核' }}已暂停。</p>
      <form @submit.prevent="reassign(request)">
        <UiSelect v-model="drafts[request.id].approver" searchable label="接手审批人" placeholder="选择审批人"
          :options="reviewerOptions(candidates(request), departments)" :disabled="drafts[request.id].busy || !candidates(request).length"
          data-testid="expense-reassign-approver" />
        <p v-if="!candidates(request).length">请先为接手人员授予该步骤的审批资格。</p>
        <label>改派原因
          <textarea v-model="drafts[request.id].note" required maxlength="1000" rows="2" :disabled="drafts[request.id].busy"
            data-testid="expense-reassign-note" />
        </label>
        <p v-if="drafts[request.id].error" role="alert">{{ drafts[request.id].error }}</p>
        <UiButton type="submit" label="重新指派" variant="primary" data-testid="expense-reassign-save"
          :loading="drafts[request.id].busy"
          :disabled="!drafts[request.id].approver || !drafts[request.id].note.trim()" />
      </form>
    </article>
    </RecordFinder>
  </section>
</template>

<style scoped>
.blocked-card { display: grid; gap: .75rem; padding: 1rem; border: 1px solid var(--border-1); border-radius: .75rem; }
.blocked-card h2, .blocked-card h3, .blocked-card p { margin: 0; }
.blocked-card h2 { font-size: 1.125rem; }
.blocked-card h3 { font-size: 1rem; }
.blocked-card__row { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: .65rem; }
.blocked-card__request { display: grid; gap: .65rem; padding-top: .75rem; border-top: 1px solid var(--border-1); min-width: 0; overflow-wrap: anywhere; grid-template-columns: minmax(0,1fr); }
.blocked-card__request small { color: var(--text-2); }
.blocked-card__request form { grid-template-columns: minmax(0,1fr); }
.blocked-card__request textarea, .blocked-card__request :deep(.ui-select) { width: 100%; max-width: 28rem; min-width: 0; box-sizing: border-box; }
@media (max-width: 600px) {
  .blocked-card__request .ui-button { width: 100%; min-height: 44px; }
}
.blocked-card form { display: grid; gap: .65rem; justify-items: start; }
.blocked-card label { display: grid; gap: .35rem; width: min(100%, 28rem); }
.blocked-card select, .blocked-card textarea { min-height: 2.5rem; padding: .4rem .65rem; border: 1px solid var(--border-2); border-radius: .5rem; background: var(--surface-1); color: inherit; font: inherit; }
</style>
