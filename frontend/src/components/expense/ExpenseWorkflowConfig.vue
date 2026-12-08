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
const process = reactive({ mode: 'department', approver: '', expected_revision: 0 })
const reviewer = reactive({ department: '', approver: '', expected_revision: 0 })

const grants = computed(() => config.value?.grants || [])
const availableForProcess = computed(() => grants.value.filter(grant =>
  grant.kind === (process.mode === 'central' ? 'central' : 'finance')))
const finance = computed(() => config.value?.process?.mode === 'department' ? config.value.process.approver : '')
const availableForDepartment = computed(() => grants.value.filter(grant =>
  grant.username !== finance.value && grant.kind === 'department' && grant.department === reviewer.department))

function loadReviewer() {
  const current = config.value?.department_reviewers.find(row => row.department === reviewer.department)
  reviewer.approver = availableForDepartment.value.some(person => person.username === current?.approver) ? current.approver : ''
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
    Object.assign(process, {
      mode: data.process?.mode || 'department',
      expected_revision: data.process?.revision || 0,
    })
    process.approver = availableForProcess.value.some(person => person.username === data.process?.approver)
      ? data.process.approver : ''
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
  saving.value = true
  error.value = ''
  receipt.value = ''
  const isProcess = section === 'process'
  try {
    const path = isProcess ? 'process' : 'department-reviewer'
    const { data } = await http.put(`/expense-workflows/config/${path}`, isProcess ? { ...process } : { ...reviewer })
    if (isProcess) {
      config.value = { ...config.value, process: data }
      process.expected_revision = data.revision
      receipt.value = '企业审批流程已保存。'
    } else {
      config.value = { ...config.value, department_reviewers: [
        ...config.value.department_reviewers.filter(row => row.department !== data.department), data,
      ] }
      reviewer.expected_revision = data.revision
      receipt.value = '部门一审人员已保存。'
    }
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
      <ExpenseApprovalGrants :departments="config.departments" :accounts="config.eligible_accounts" :grants="grants" @changed="reload" />
      <section class="workflow-config__card" data-testid="expense-workflow-config" aria-labelledby="expense-rules-heading">
      <h2 id="expense-rules-heading">审批流程</h2>
      <form class="workflow-config__form" @submit.prevent="save('process')">
        <fieldset class="workflow-config__fields" :disabled="loading || saving || conflict">
          <label>企业审批流程
            <select v-model="process.mode" data-testid="expense-process-mode" @change="process.approver = ''">
              <option value="department">部门一审，财务复核</option>
              <option value="central">公司统一审批</option>
            </select>
          </label>
          <label>{{ process.mode === 'department' ? '统一财务复核人' : '公司统一审批人' }}
            <select v-model="process.approver" required data-testid="expense-process-approver">
              <option value="" disabled>选择审批账号</option>
              <option v-for="person in availableForProcess" :key="person.username" :value="person.username">
                {{ person.username }}
              </option>
            </select>
          </label>
        </fieldset>
        <p v-if="config.process && !availableForProcess.some(person => person.username === config.process.approver)
          && config.process.mode === process.mode" role="status">
          当前审批人 {{ config.process.approver }} 已失去资格，请指定接手人员。
        </p>
        <p v-else-if="!availableForProcess.length">请先授予相应的审批资格。</p>
        <UiButton label="保存企业审批流程" type="submit" variant="primary" :disabled="!process.approver || loading || conflict"
          :loading="saving" data-testid="expense-process-save" />
      </form>
      <form v-if="process.mode === 'department'" class="workflow-config__form" @submit.prevent="save('department')">
        <fieldset class="workflow-config__fields" :disabled="loading || saving || conflict">
          <label>申请部门
            <select v-model="reviewer.department" required data-testid="expense-dept-reviewer-department">
              <option value="" disabled>选择部门</option>
              <option v-for="department in config.departments" :key="department.key" :value="department.key">
                {{ department.name }}
              </option>
            </select>
          </label>
          <label>部门第一审批人
            <select v-model="reviewer.approver" required :disabled="!reviewer.department"
              data-testid="expense-dept-reviewer-approver">
              <option value="" disabled>选择本部门审批账号</option>
              <option v-for="person in availableForDepartment" :key="person.username" :value="person.username">
                {{ person.username }}
              </option>
            </select>
          </label>
        </fieldset>
        <UiButton label="保存部门一审人员" type="submit" variant="primary"
          :disabled="!reviewer.department || !reviewer.approver || loading || conflict" :loading="saving"
          data-testid="expense-dept-reviewer-save" />
      </form>
      </section>
      <ExpenseBlockedRequests :grants="grants" />
    </template>
  </div>
</template>

<style scoped>
.workflow-config { display: grid; gap: 1rem; margin-block: 1rem; }
.workflow-config__card { display: grid; gap: 1rem; padding: 1rem; border: 1px solid var(--border-1); border-radius: .75rem; }
.workflow-config__card h2 { margin: 0; font-size: 1.125rem; }
.workflow-config__form { display: grid; justify-items: start; gap: .75rem; }
.workflow-config__form p { margin: 0; }
.workflow-config__fields { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 13rem), 1fr)); gap: .75rem; border: 0; padding: 0; }
.workflow-config__fields { width: 100%; }
.workflow-config label { display: grid; gap: .35rem; }
.workflow-config select { width: 100%; min-height: 2.5rem; padding: .4rem .65rem; border: 1px solid var(--border-2); border-radius: .5rem; background: var(--surface-1); color: inherit; font: inherit; }
</style>
