<script setup>
import { computed, reactive, shallowRef, watch } from 'vue'
import { errorDetail, http } from '../../lib/http'
import { decimalAmount } from '../../lib/expense-workflow'
import { UiButton } from '../ui'

const config = shallowRef(null)
const loading = shallowRef(false)
const saving = shallowRef(false)
const error = shallowRef('')
const receipt = shallowRef('')
const conflict = shallowRef(false)
const form = reactive({ department: '', first_approver: '', second_approver: '', threshold: '', expected_revision: 0 })

const firstApprovers = computed(() => (config.value?.approvers || []).filter(person =>
  person.department === form.department || person.department_ids?.includes(form.department)))
const secondApprovers = computed(() => (config.value?.approvers || []).filter(person =>
  person.department && person.username !== form.first_approver))
const canSave = computed(() => !!form.department && !!form.first_approver && !!form.second_approver
  && form.first_approver !== form.second_approver && !!decimalAmount(form.threshold, { allowZero: true }) && !conflict.value)

function loadRule() {
  const current = config.value?.rules.find(rule => rule.department === form.department)
  Object.assign(form, { first_approver: current?.first_approver || '', second_approver: current?.second_approver || '',
    threshold: current?.threshold == null ? '' : String(current.threshold), expected_revision: current?.revision || 0 })
  receipt.value = ''
}

async function reload() {
  if (loading.value || saving.value) return
  error.value = ''
  loading.value = true
  try {
    const { data } = await http.get('/expense-workflows/config')
    if (![data?.departments, data?.approvers, data?.rules].every(Array.isArray)) throw new Error('不完整的规则回包')
    config.value = data
    conflict.value = false
    loadRule()
  } catch (failure) {
    error.value = errorDetail(failure, '暂时无法读取审批规则。')
  } finally {
    loading.value = false
  }
}

async function save() {
  if (saving.value || loading.value || !canSave.value) return
  saving.value = true
  error.value = ''
  receipt.value = ''
  try {
    const { data } = await http.put('/expense-workflows/config', { ...form, threshold: decimalAmount(form.threshold, { allowZero: true }) })
    config.value = { ...config.value, rules: [...config.value.rules.filter(rule => rule.department !== data.department), data] }
    loadRule()
    receipt.value = '审批规则已保存。'
  } catch (failure) {
    conflict.value = !failure.response || failure.response.status === 409
    error.value = errorDetail(failure, '保存结果未确认，请重新读取。')
  } finally {
    saving.value = false
  }
}

watch(() => form.department, loadRule)
</script>

<template>
  <details class="workflow-config" data-testid="expense-workflow-config"
    @toggle="event => { if (event.target.open && !config) reload() }">
    <summary>部门审批规则</summary>
    <p v-if="loading" role="status">正在读取审批规则…</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <UiButton v-if="error && (!config || conflict)" label="重新读取规则" size="sm" @click="reload" />
    <form v-if="config" class="workflow-config__form" @submit.prevent="save">
      <fieldset class="workflow-config__fields" :disabled="loading || saving || conflict">
        <label>申请部门
          <select v-model="form.department" required data-testid="expense-rule-department">
            <option value="" disabled>选择部门</option>
            <option v-for="department in config.departments" :key="department.key" :value="department.key">{{ department.name }}</option>
          </select>
        </label>
        <label>第一审批人
          <select v-model="form.first_approver" :disabled="!form.department" required data-testid="expense-rule-first-approver"
            @change="() => { if (form.first_approver === form.second_approver) form.second_approver = '' }">
            <option value="" disabled>选择本部门审批人</option>
            <option v-for="person in firstApprovers" :key="person.username" :value="person.username">{{ person.username }}</option>
          </select>
        </label>
        <label>第二审批人
          <select v-model="form.second_approver" :disabled="!form.department" required data-testid="expense-rule-second-approver">
            <option value="" disabled>选择第二审批人</option>
            <option v-for="person in secondApprovers" :key="person.username" :value="person.username">{{ person.username }}</option>
          </select>
        </label>
        <label>二审金额门槛（元）
          <input v-model="form.threshold" inputmode="decimal" required data-testid="expense-rule-threshold" />
        </label>
      </fieldset>
      <p>达到金额门槛的申请在一审批准后进入二审。</p>
      <UiButton label="保存审批规则" type="submit" variant="primary" :disabled="!canSave || loading" :loading="saving"
        data-testid="expense-rule-save" />
      <p v-if="receipt" role="status">{{ receipt }}</p>
    </form>
  </details>
</template>

<style scoped>
.workflow-config { border-block-end: 1px solid var(--border-1); padding-block: 0.75rem; }
.workflow-config summary { cursor: pointer; font-weight: 600; }
.workflow-config__form { margin-block: 0.75rem; }
.workflow-config__fields { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 13rem), 1fr)); gap: .75rem; border: 0; padding: 0; }
.workflow-config label { display: grid; gap: .35rem; }
.workflow-config select, .workflow-config input { inline-size: 100%; min-inline-size: 0; padding: .65rem; border-radius: .5rem; border: 1px solid var(--border-2); color: inherit; background: var(--surface-1); font: inherit; }
</style>
