<script setup>
import { useRoute, useRouter } from 'vue-router'
import RecordFinder from '../ui/RecordFinder.vue'
import { computed, onMounted, reactive, shallowRef, watch } from 'vue'
import { errorDetail, http, isPermissionDenied } from '../../lib/http'
import { UiButton, UiSelect } from '../ui'
import { reviewerOptions, departmentChoices } from './reviewer-options'
import ExpenseApprovalGrants from './ExpenseApprovalGrants.vue'
import ExpenseBlockedRequests from './ExpenseBlockedRequests.vue'

const route = useRoute()
const router = useRouter()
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
const departments = computed(() => departmentChoices(config.value?.departments))
const financeOptions = computed(() => reviewerOptions(availableForFinance.value, config.value?.departments))
const firstOptions = computed(() => reviewerOptions(availableForDepartment.value, config.value?.departments))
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
const assignedFinance = computed(() => savedFinanceEligible.value ? savedFinance.value : '')
const assignedReviewer = computed(() => availableForDepartment.value.some(person => person.username === savedReviewer.value?.approver)
  && hasGrant('department', savedReviewer.value.approver, reviewer.department) ? savedReviewer.value.approver : '')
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
const unfinishedDepartments = computed(() => departmentAssignments.value.length - configuredDepartments.value)

function hasGrant(kind, username, department = '') {
  return grants.value.some(grant => grant.kind === kind && grant.username === username && grant.department === department)
}

function loadReviewer() {
  const current = savedReviewer.value
  reviewer.approver = assignedReviewer.value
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
    if (!config.value && data.departments.some(item => item.key === route?.query?.department)) {
      reviewer.department = route.query.department
    }
    config.value = data
    process.expected_revision = data.process?.revision || 0
    process.approver = assignedFinance.value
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

watch(() => reviewer.department, department => {
  loadReviewer()
  // Keep the configured department on browser Back too. Never store an unsaved approver in the URL.
  if (route?.name === 'expense-approval-settings' && route.query.department !== department) {
    router.replace({ name: route.name, query: { ...route.query, department: department || undefined } })
  }
})
onMounted(reload)

function describeAssignment(row) {
  return { id: row.key, label: row.name, category: row.status, detail: row.approver || '尚未指派' }
}
</script>

<template>
  <div class="workflow-config admin-workspace">
    <header class="admin-page-intro">
      <div>
        <h2>设置费用审批人</h2>
        <p>按部门分配一审人员，再为全公司指定一位财务复核人。新申请会按已保存的规则派单。</p>
      </div>
      <UiButton v-if="!denied" label="刷新配置" size="sm" variant="secondary" :disabled="saving"
        :loading="loading" @click="reload" />
    </header>

    <p v-if="denied" class="workflow-config__feedback" role="alert">费用审批设置仅向系统管理员开放。</p>
    <p v-if="loading && !config" class="workflow-config__feedback" role="status">正在读取审批设置…</p>
    <p v-if="error" class="workflow-config__feedback workflow-config__feedback--error" role="alert">
      {{ error }}<span v-if="conflict"> 请刷新配置后再保存。</span>
    </p>
    <p v-if="receipt" class="workflow-config__feedback workflow-config__feedback--success" role="status">{{ receipt }}</p>

    <template v-if="config && !denied">
      <section class="workflow-config__card" data-testid="expense-workflow-config" aria-labelledby="expense-rules-heading">
        <h2 id="expense-rules-heading">部门一审 → 财务复核</h2>

        <div class="workflow-config__stages">
          <section class="workflow-config__stage" aria-labelledby="department-review-heading">
            <header class="workflow-config__stage-heading">
              <span class="workflow-config__step" aria-hidden="true">1</span>
              <div>
                <h3 id="department-review-heading">部门一审</h3>
                <p>本部门指定人员先核对费用用途和金额。</p>
              </div>
            </header>

            <p v-if="!departmentAssignments.length" class="workflow-config__hint">
              暂无部门。请先到 <RouterLink :to="{ name: 'admin', query: { section: 'departments' } }">部门管理</RouterLink> 建立部门。
            </p>
            <form v-else class="workflow-config__form" @submit.prevent="save('department')">
              <fieldset class="workflow-config__fields" :disabled="loading || saving || conflict">
                <UiSelect v-model="reviewer.department" searchable label="申请部门" placeholder="选择部门"
                  :options="departments" data-testid="expense-dept-reviewer-department" />
                <UiSelect v-model="reviewer.approver" searchable label="部门一审人" placeholder="选择本部门人员"
                  :options="firstOptions" :disabled="!availableForDepartment.length" data-testid="expense-dept-reviewer-approver" />
              </fieldset>
              <p v-if="!reviewer.department" class="workflow-config__hint">先选择部门，再指定该部门的一审人员。</p>
              <p v-else-if="!availableForDepartment.length" class="workflow-config__hint">
                该部门暂无可选人员。请在 <RouterLink :to="{ name: 'admin', query: { expenseDepartment: reviewer.department } }">员工账号</RouterLink> 核对部门归属和账号状态。
              </p>
              <p v-else-if="needsDepartmentGrant" class="workflow-config__hint">保存时同时授予本部门的一审资格。</p>
              <p v-else-if="savedReviewer && !reviewer.approver" class="workflow-config__hint">
                当前一审人 {{ savedReviewer.approver }} 已失去资格，请重新指派。
              </p>
              <div class="workflow-config__form-actions">
                <UiButton :label="needsDepartmentGrant ? '授权并设为部门一审人' : '保存部门一审人'" type="submit" variant="primary"
                  :disabled="!reviewerSelection || loading || conflict" :loading="saving"
                  data-testid="expense-dept-reviewer-save" />
                <UiButton v-if="reviewer.approver !== assignedReviewer" type="button" label="取消修改" variant="ghost"
                  :disabled="saving" data-testid="expense-dept-reviewer-cancel" @click="loadReviewer" />
              </div>
            </form>

            <div v-if="departmentAssignments.length" class="workflow-config__coverage">
              <div class="workflow-config__coverage-heading">
                <h4>各部门配置</h4>
                <span>{{ configuredDepartments }} 个已配置<span v-if="unfinishedDepartments"> · {{ unfinishedDepartments }} 个需处理</span></span>
              </div>
              <RecordFinder v-slot="{ rows }" :items="departmentAssignments" :describe="describeAssignment"
                label="查找部门一审配置" placeholder="搜索部门或审批人">
                <ul class="workflow-config__directory" aria-label="各部门一审配置">
                  <li v-for="department in rows" :key="department.key">
                    <UiButton custom-layout type="button" :aria-pressed="reviewer.department === department.key" :disabled="loading || saving || conflict"
                      @click="reviewer.department = department.key">
                      <strong>{{ department.name }}</strong>
                      <span>{{ department.approver || '尚未指派' }}</span>
                      <small class="workflow-config__badge" :data-ready="Boolean(department.ready)">{{ department.status }}</small>
                    </UiButton>
                  </li>
                </ul>
              </RecordFinder>
            </div>
          </section>

          <section class="workflow-config__stage" aria-labelledby="finance-review-heading">
            <header class="workflow-config__stage-heading">
              <span class="workflow-config__step" aria-hidden="true">2</span>
              <div>
                <h3 id="finance-review-heading">财务复核</h3>
                <p>部门一审通过后，转交统一的财务复核人。</p>
              </div>
            </header>

            <div class="workflow-config__assignment">
              <span>当前财务复核人</span>
              <strong v-if="savedFinanceEligible">{{ savedFinance }}</strong>
              <div v-else>
                <strong v-if="savedFinance">{{ savedFinance }}</strong>
                <span class="workflow-config__badge" data-ready="false">{{ savedFinance ? '需重新指派' : '待指派' }}</span>
              </div>
            </div>

            <form class="workflow-config__form" @submit.prevent="save('process')">
              <fieldset class="workflow-config__fields" :disabled="loading || saving || conflict">
                <UiSelect v-model="process.approver" searchable label="统一财务复核人" placeholder="选择财务复核人"
                  :options="financeOptions" :disabled="!availableForFinance.length" data-testid="expense-process-approver" />
              </fieldset>
              <p v-if="!availableForFinance.length" class="workflow-config__hint">
                暂无可选人员。财务复核人需有主部门，且未被设为部门一审人。
              </p>
              <p v-else-if="needsFinanceGrant" class="workflow-config__hint">保存时同时授予全公司的财务复核资格。</p>
              <p v-else-if="config.process?.mode === 'central' && !process.approver" class="workflow-config__hint">
                请选择财务复核人，完成新流程设置。
              </p>
              <p v-else-if="savedFinance && !process.approver" class="workflow-config__hint">
                请选择有资格的人接手财务复核。
              </p>
              <div class="workflow-config__form-actions">
                <UiButton :label="needsFinanceGrant ? '授权并设为财务复核人' : '保存财务复核人'" type="submit" variant="primary"
                  :disabled="!financeSelection || loading || conflict" :loading="saving" data-testid="expense-process-save" />
                <UiButton v-if="process.approver !== assignedFinance" type="button" label="取消修改" variant="ghost"
                  :disabled="saving" data-testid="expense-process-cancel" @click="process.approver = assignedFinance" />
              </div>
            </form>
          </section>
        </div>
      </section>

      <ExpenseBlockedRequests :grants="grants" :accounts="accounts" :departments="config.departments" />
      <details class="workflow-config__grants">
        <summary>管理审批资格</summary>
        <ExpenseApprovalGrants :departments="config.departments" :accounts="accounts" :grants="grants" @changed="reload" />
      </details>
    </template>
  </div>
</template>

<style scoped>
.workflow-config { display: grid; gap: 1rem; margin-block: 1rem; }
.workflow-config__card { display: grid; gap: .75rem; min-width: 0; color: var(--text-1); }
.workflow-config__card h2 { margin: 0; font-size: 1.05rem; }
.workflow-config__stages { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 21rem), 1fr)); gap: 12px; align-items: start; }
.workflow-config__stage {
  min-width: 0;
  display: grid;
  gap: 1rem;
  padding: clamp(.9rem, 2vw, 1.2rem);
  background: var(--surface-1);
  border: 1px solid var(--border-1);
  border-radius: var(--r-md);
}
.workflow-config__stage-heading { display: flex; gap: .7rem; align-items: center; }
.workflow-config__stage-heading h3, .workflow-config__stage-heading p { margin: 0; }
.workflow-config__stage-heading h3 { font-size: 1rem; }
.workflow-config__stage-heading p { margin-top: .2rem; font-size: .82rem; color: var(--text-2); }
.workflow-config__step {
  width: 2.15rem;
  height: 2.15rem;
  flex: none;
  display: grid;
  place-items: center;
  font-weight: 650;
  color: var(--accent);
  background: color-mix(in srgb, var(--accent) 10%, var(--surface-1));
  border-radius: var(--r-sm);
}
.workflow-config__form { display: grid; justify-items: start; gap: .75rem; }
.workflow-config__form-actions { display: flex; flex-wrap: wrap; gap: .5rem; }
.workflow-config__fields { display: grid; width: 100%; min-width: 0; grid-template-columns: repeat(auto-fit, minmax(min(100%, 12rem), 1fr)); gap: .7rem; border: 0; padding: 0; margin: 0; }
.workflow-config label { display: grid; min-width: 0; gap: .35rem; color: var(--text-1); font-size: .84rem; font-weight: 600; }
.workflow-config select { width: 100%; min-height: 2.6rem; padding: .4rem .65rem; border: 1px solid var(--border-2); border-radius: var(--r-sm); background: var(--surface-1); color: inherit; font: inherit; }
.workflow-config select:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.workflow-config__hint { margin: 0; color: var(--text-2); font-size: .84rem; overflow-wrap: anywhere; }
.workflow-config__hint a { color: var(--accent); text-underline-offset: .15em; }
.workflow-config__coverage { display: grid; gap: .5rem; border-top: 1px solid var(--border-1); padding-top: .85rem; }
.workflow-config__coverage-heading, .workflow-config__assignment { display: flex; flex-wrap: wrap; justify-content: space-between; gap: .4rem .75rem; align-items: center; }
.workflow-config__coverage-heading h4 { margin: 0; font-size: .9rem; }
.workflow-config__coverage-heading > span, .workflow-config__assignment > span { color: var(--text-2); font-size: .82rem; }
.workflow-config__assignment { background: var(--surface-3); padding: .65rem .75rem; border-radius: var(--r-sm); overflow-wrap: anywhere; }
.workflow-config__assignment > div { display: flex; align-items: center; flex-wrap: wrap; gap: .45rem; }
.workflow-config__directory { list-style: none; margin: 0; padding: 0; max-height: 14rem; overflow-y: auto; border: 1px solid var(--border-1); border-radius: var(--r-sm); }
.workflow-config__directory li + li { border-top: 1px solid var(--border-1); }
.workflow-config__directory button { width: 100%; padding: .55rem .65rem; display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) auto; gap: .35rem; align-items: center; border: 0; color: inherit; background: var(--surface-1); font: inherit; font-size: .83rem; text-align: start; cursor: pointer; overflow-wrap: anywhere; }
.workflow-config__directory button:hover, .workflow-config__directory button[aria-pressed='true'] { background: var(--surface-3); }
.workflow-config__directory button[aria-pressed='true'] { box-shadow: inset 3px 0 var(--accent); }
.workflow-config__directory button:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; }
.workflow-config__directory button:disabled { cursor: default; }
.workflow-config__directory span { color: var(--text-2); }
.workflow-config__badge { width: max-content; max-width: 100%; padding: .17rem .45rem; background: var(--surface-1); border: 1px solid var(--border-1); color: var(--text-2); border-radius: 999px; font-size: .76rem; }
.workflow-config__badge[data-ready='true'] { color: var(--success); border-color: color-mix(in srgb, var(--success) 28%, var(--border-1)); }
.workflow-config__feedback { padding: .75rem 1rem; margin: 0; background: var(--surface-1); border: 1px solid var(--border-1); border-radius: var(--r-sm); }
.workflow-config__feedback--error { border-inline-start: 3px solid var(--danger); }
.workflow-config__feedback--success { border-inline-start: 3px solid var(--success); }
.workflow-config__grants { border: 1px solid var(--border-1); background: var(--surface-1); border-radius: var(--r-md); padding: .85rem 1rem; }
.workflow-config__grants summary { cursor: pointer; font-weight: 650; width: fit-content; }
.workflow-config__grants[open] summary { margin-bottom: .65rem; }
</style>
