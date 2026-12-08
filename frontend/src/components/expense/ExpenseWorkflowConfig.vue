<script setup>
import { computed, reactive, shallowRef, watch } from 'vue'
import { errorDetail, http } from '../../lib/http'
import { UiButton } from '../ui'

const config = shallowRef(null)
const loading = shallowRef(false)
const saving = shallowRef(false)
const error = shallowRef('')
const receipt = shallowRef('')
const conflict = shallowRef(false)
const process = reactive({ mode: 'department', approver: '', expected_revision: 0 })
const reviewer = reactive({ department: '', approver: '', expected_revision: 0 })

const availableForProcess = computed(() => (config.value?.approvers || []).filter(person =>
  process.mode === 'central' || person.department))
const finance = computed(() => config.value?.process?.mode === 'department' ? config.value.process.approver : '')
const availableForDepartment = computed(() => (config.value?.approvers || []).filter(person =>
  person.username !== finance.value
  && (person.department === reviewer.department || person.department_ids?.includes(reviewer.department))))

function loadReviewer() {
  const current = config.value?.department_reviewers.find(row => row.department === reviewer.department)
  reviewer.approver = current?.approver || ''
  reviewer.expected_revision = current?.revision || 0
}

async function reload() {
  if (loading.value || saving.value) return
  loading.value = true
  error.value = ''
  receipt.value = ''
  try {
    const { data } = await http.get('/expense-workflows/config')
    if (![data?.departments, data?.approvers, data?.department_reviewers].every(Array.isArray)) {
      throw new Error('不完整的规则回包')
    }
    config.value = data
    Object.assign(process, {
      mode: data.process?.mode || 'department', approver: data.process?.approver || '',
      expected_revision: data.process?.revision || 0,
    })
    loadReviewer()
    conflict.value = false
  } catch (failure) {
    error.value = errorDetail(failure, '暂时无法读取审批规则。')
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
</script>

<template>
  <details class="workflow-config" data-testid="expense-workflow-config"
    @toggle="event => { if (event.target.open && !config) reload() }">
    <summary>部门审批规则</summary>
    <p v-if="loading" role="status">正在读取审批规则…</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-if="receipt" role="status">{{ receipt }}</p>
    <UiButton v-if="error && (!config || conflict)" label="重新读取规则" size="sm" @click="reload" />
    <template v-if="config">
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
        <p v-if="process.mode === 'department'">每张单据先由所属部门一审，通过后转给财务复核。启用前可先配置各部门一审人员。</p>
        <p v-else>新单据由公司指定的同一位审批人处理。</p>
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
    </template>
  </details>
</template>

<style scoped>
.workflow-config { border-block-end: 1px solid var(--border-1); padding-block: 0.75rem; }
.workflow-config summary { cursor: pointer; font-weight: 600; }
.workflow-config__form { margin-block: 0.75rem; }
.workflow-config__fields { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 13rem), 1fr)); gap: .75rem; border: 0; padding: 0; }
.workflow-config label { display: grid; gap: .35rem; }
</style>
