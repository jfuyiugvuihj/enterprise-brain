<script setup>
import { computed, onMounted, reactive, shallowRef, watch } from 'vue'
import { errorDetail, http, isPermissionDenied } from '../../lib/http'
import { UiButton } from '../ui'
import ExpenseApprovalGrants from './ExpenseApprovalGrants.vue'
import ExpenseBlockedRequests from './ExpenseBlockedRequests.vue'

const config = shallowRef(null)
const loading = shallowRef(false)
const saving = shallowRef(false)
const error = shallowRef('')
const receipt = shallowRef('')
const conflict = shallowRef(false)
const denied = shallowRef(false)
const process = reactive({ approver: '', expected_revision: 0 })
const reviewer = reactive({ department: '', approver: '', expected_revision: 0 })

const grants = computed(() => config.value?.grants || [])
const accounts = computed(() => config.value?.eligible_accounts || [])
const reviewers = computed(() => config.value?.department_reviewers || [])
const savedFinance = computed(() => config.value?.process?.mode === 'department' ? config.value.process.approver : '')
const savedReviewer = computed(() => reviewers.value.find(row => row.department === reviewer.department))
const availableForFinance = computed(() => {
  const departmentReviewers = new Set(reviewers.value.map(row => row.approver))
  return accounts.value.filter(account => account.department && !departmentReviewers.has(account.username))
})
const availableForDepartment = computed(() => accounts.value.filter(account =>
  reviewer.department && account.username !== savedFinance.value
    && (account.department === reviewer.department || account.department_ids?.includes(reviewer.department))))
const financeSelection = computed(() => availableForFinance.value.some(account => account.username === process.approver))
const reviewerSelection = computed(() => availableForDepartment.value.some(account => account.username === reviewer.approver))
const savedFinanceEligible = computed(() => availableForFinance.value.some(account => account.username === savedFinance.value)
  && hasGrant('finance', savedFinance.value))
const needsFinanceGrant = computed(() => financeSelection.value && !hasGrant('finance', process.approver))
const needsDepartmentGrant = computed(() =>
  reviewerSelection.value && !hasGrant('department', reviewer.approver, reviewer.department))
const departmentAssignments = computed(() => {
  const assignments = new Map(reviewers.value.map(row => [row.department, row.approver]))
  const people = new Map(accounts.value.map(account => [account.username, account]))
  return (config.value?.departments || []).map(department => {
    const approver = assignments.get(department.key)
    const account = people.get(approver)
    const ready = approver && approver !== savedFinance.value && hasGrant('department', approver, department.key)
      && (account?.department === department.key || account?.department_ids?.includes(department.key))
    return { ...department, approver, status: ready ? '已配置' : approver ? '需重新指派' : '待配置', ready }
  })
})
const configuredDepartments = computed(() => departmentAssignments.value.filter(row => row.ready).length)

function hasGrant(kind, username, department = '') {
  return grants.value.some(grant => grant.kind === kind && grant.username === username && grant.department === department)
}

function loadReviewer() {
  const current = savedReviewer.value
  reviewer.approver = availableForDepartment.value.some(person => person.username === current?.approver)
    && hasGrant('department', current.approver, reviewer.department) ? current.approver : ''
  reviewer.expected_revision = current?.revision || 0
}

async function reload() {
  if (loading.value || saving.value) return
  loading.value = true
  error.value = ''
  receipt.value = ''
  try {
    const { data } = await http.get('/expense-workflows/config')
    if (![data?.departments, data?.eligible_accounts, data?.grants, data?.department_reviewers].every(Array.isArray)) {
      throw new Error('不完整的规则回包')
    }
    denied.value = false
    config.value = data
    process.expected_revision = data.process?.revision || 0
    process.approver = savedFinanceEligible.value ? savedFinance.value : ''
    loadReviewer()
    conflict.value = false
  } catch (failure) {
    if (isPermissionDenied(failure)) {
      denied.value = true
      config.value = null
    } else {
      error.value = errorDetail(failure, '暂时无法读取审批规则。')
    }
  } finally {
    loading.value = false
  }
}

async function save(section) {
  if (loading.value || saving.value || conflict.value) return
  const isProcess = section === 'process'
  if (!(isProcess ? financeSelection.value : reviewerSelection.value)) return
  const grantOnSave = isProcess ? needsFinanceGrant.value : needsDepartmentGrant.value
  const body = isProcess
    ? { ...process, mode: 'department', grant_on_save: grantOnSave }
    : { ...reviewer, grant_on_save: grantOnSave }
  saving.value = true
  error.value = ''
  receipt.value = ''
  try {
    const path = isProcess ? 'process' : 'department-reviewer'
    const { data } = await http.put(`/expense-workflows/config/${path}`, body)
    const updatedConfig = { ...config.value }
    if (grantOnSave) {
      const kind = isProcess ? 'finance' : 'department'
      updatedConfig.grants = [...grants.value, { username: body.approver, kind, department: body.department || '' }]
    }
    if (isProcess) {
      updatedConfig.process = data
      process.expected_revision = data.revision
      receipt.value = grantOnSave ? '已授权并设为财务复核人。' : '财务复核人已保存。'
    } else {
      updatedConfig.department_reviewers = [...reviewers.value.filter(row => row.department !== data.department), data]
      reviewer.expected_revision = data.revision
      receipt.value = grantOnSave ? '已授权并设为部门一审人。' : '部门一审人已保存。'
    }
    config.value = updatedConfig
  } catch (failure) {
    conflict.value = !failure.response || failure.response.status === 409
    error.value = errorDetail(failure, '保存结果未确认，请重新读取。')
  } finally {
    saving.value = false
  }
}

watch(() => reviewer.department, loadReviewer)
onMounted(reload)
</script>

<template>
  <div class="workflow-config">
    <p v-if="denied" role="alert">费用审批设置仅向系统管理员开放。</p>
    <p v-if="loading && !config" role="status">正在读取审批设置…</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-if="receipt" role="status">{{ receipt }}</p>
    <UiButton v-if="error && (!config || conflict)" label="重新读取规则" size="sm" @click="reload" />
    <template v-if="config && !denied">
      <section class="workflow-config__card" data-testid="expense-workflow-config" aria-labelledby="expense-rules-heading">
        <h2 id="expense-rules-heading">部门一审 → 财务复核</h2>
        <div class="workflow-config__stages">
          <div class="workflow-config__stage">
            <header class="workflow-config__stage-heading">
              <span class="workflow-config__step" aria-hidden="true">1</span>
              <div>
                <h3>部门一审</h3>
                <p>{{ configuredDepartments }} / {{ departmentAssignments.length }} 个部门已配置</p>
              </div>
            </header>
            <ul v-if="departmentAssignments.length" class="workflow-config__directory" aria-label="各部门一审配置">
              <li v-for="department in departmentAssignments" :key="department.key">
                <button type="button" :aria-pressed="reviewer.department === department.key" :disabled="loading || saving || conflict"
                  @click="reviewer.department = department.key">
                  <strong>{{ department.name }}</strong>
                  <span>{{ department.approver || '尚未指派' }}</span>
                  <small :class="{ 'workflow-config__unready': !department.ready }">{{ department.status }}</small>
                </button>
              </li>
            </ul>
            <form class="workflow-config__form" @submit.prevent="save('department')">
              <fieldset class="workflow-config__fields" :disabled="loading || saving || conflict">
                <label>申请部门
                  <select v-model="reviewer.department" required data-testid="expense-dept-reviewer-department">
                    <option value="" disabled>选择部门</option>
                    <option v-for="department in config.departments" :key="department.key" :value="department.key">
                      {{ department.name }}
                    </option>
                  </select>
                </label>
                <label>部门一审人
                  <select v-model="reviewer.approver" required :disabled="!availableForDepartment.length"
                    data-testid="expense-dept-reviewer-approver">
                    <option value="" disabled>选择本部门人员</option>
                    <option v-for="person in availableForDepartment" :key="person.username" :value="person.username">
                      {{ person.username }}
                    </option>
                  </select>
                </label>
              </fieldset>
              <p v-if="reviewer.department && !availableForDepartment.length">该部门暂无可选的一审人，请在「账号与角色」核对人员的部门归属和账号状态。</p>
              <p v-else-if="needsDepartmentGrant">保存时会授予该人员本部门的一审资格，并将其设为部门一审人。</p>
              <p v-else-if="savedReviewer && !reviewer.approver">当前一审人 {{ savedReviewer.approver }} 已失去资格，请选人重新指派。</p>
              <UiButton :label="needsDepartmentGrant ? '授权并设为部门一审人' : '保存部门一审人'" type="submit" variant="primary"
                :disabled="!reviewerSelection || loading || conflict" :loading="saving"
                data-testid="expense-dept-reviewer-save" />
            </form>
          </div>
          <div class="workflow-config__stage">
            <header class="workflow-config__stage-heading">
              <span class="workflow-config__step" aria-hidden="true">2</span>
              <div>
                <h3>财务复核</h3>
                <p v-if="savedFinanceEligible">{{ savedFinance }}</p>
                <p v-else class="workflow-config__unready">{{ savedFinance ? '需重新指派' : '待指派' }}</p>
              </div>
            </header>
            <form class="workflow-config__form" @submit.prevent="save('process')">
              <fieldset class="workflow-config__fields" :disabled="loading || saving || conflict">
                <label>统一财务复核人
                  <select v-model="process.approver" required :disabled="!availableForFinance.length" data-testid="expense-process-approver">
                    <option value="" disabled>选择财务复核人</option>
                    <option v-for="person in availableForFinance" :key="person.username" :value="person.username">
                      {{ person.username }}
                    </option>
                  </select>
                </label>
              </fieldset>
              <p v-if="!availableForFinance.length">暂无可选的财务复核人。请确认账号已有主部门，且未被设为部门一审人。</p>
              <p v-else-if="needsFinanceGrant">保存时会授予该人员财务复核资格，并将其设为全公司的财务复核人。</p>
              <p v-else-if="config.process?.mode === 'central' && !process.approver">请选择财务复核人，完成新流程设置。</p>
              <p v-else-if="savedFinance && !process.approver">当前财务复核人 {{ savedFinance }} 已失去资格，请选人重新指派。</p>
              <UiButton :label="needsFinanceGrant ? '授权并设为财务复核人' : '保存财务复核人'" type="submit" variant="primary"
                :disabled="!financeSelection || loading || conflict" :loading="saving" data-testid="expense-process-save" />
            </form>
          </div>
        </div>
      </section>
      <ExpenseBlockedRequests :grants="grants" />
      <details class="workflow-config__grants">
        <summary>管理审批资格</summary>
        <ExpenseApprovalGrants :departments="config.departments" :accounts="accounts" :grants="grants" @changed="reload" />
      </details>
    </template>
  </div>
</template>

<style scoped>
.workflow-config { display: grid; gap: 1rem; margin-block: 1rem; }
.workflow-config__card { display: grid; gap: 1rem; color: var(--text-1); }
.workflow-config__card h2 { margin: 0; font-size: clamp(1.2rem, 2.5vw, 1.55rem); }
.workflow-config__stages { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 21rem), 1fr)); gap: 12px; align-items: start; }
.workflow-config__stage { min-width: 0; display: grid; gap: 16px; padding: 16px; background: var(--surface-1); border: 1px solid var(--border-1); border-radius: var(--r-md); }
.workflow-config__stage-heading { display: flex; align-items: center; gap: 10px; }
.workflow-config__stage-heading h3, .workflow-config__stage-heading p { margin: 0; }
.workflow-config__stage-heading h3 { font-size: 1rem; }
.workflow-config__stage-heading p { font-size: .82rem; color: var(--text-2); overflow-wrap: anywhere; }
.workflow-config__step { width: 32px; height: 32px; flex: none; display: grid; place-items: center; font-weight: 650; color: var(--accent); background: color-mix(in srgb, var(--accent) 10%, var(--surface-1)); border-radius: 50%; }
.workflow-config__directory { list-style: none; margin: 0; padding: 0; max-height: 15rem; overflow-y: auto; border: 1px solid var(--border-1); border-radius: var(--r-sm); }
.workflow-config__directory li + li { border-top: 1px solid var(--border-1); }
.workflow-config__directory button { width: 100%; padding: 9px 10px; display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) auto; gap: 8px; align-items: center; border: 0; color: inherit; background: var(--surface-1); font: inherit; text-align: start; cursor: pointer; overflow-wrap: anywhere; }
.workflow-config__directory button:hover, .workflow-config__directory button[aria-pressed='true'] { background: var(--surface-2); }
.workflow-config__directory button:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; }
.workflow-config__directory span, .workflow-config__directory small { color: var(--text-2); font-size: .81rem; }
.workflow-config__directory .workflow-config__unready, .workflow-config__stage-heading .workflow-config__unready { color: var(--warning); }
.workflow-config__form { display: grid; justify-items: start; gap: .75rem; }
.workflow-config__form p { margin: 0; }
.workflow-config__grants summary { cursor: pointer; font-weight: 600; width: fit-content; margin-bottom: .5rem; }
.workflow-config__fields { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 13rem), 1fr)); gap: .75rem; border: 0; padding: 0; }
.workflow-config__fields { width: 100%; }
.workflow-config label { display: grid; gap: .35rem; }
.workflow-config select { width: 100%; min-height: 2.5rem; padding: .4rem .65rem; border: 1px solid var(--border-2); border-radius: .5rem; background: var(--surface-1); color: inherit; font: inherit; }
</style>
