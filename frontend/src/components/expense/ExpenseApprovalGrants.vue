<script setup>
import { computed, reactive, shallowRef, watch } from 'vue'
import { errorDetail, http } from '../../lib/http'
import { UiButton } from '../ui'

const props = defineProps({
  departments: { type: Array, required: true },
  accounts: { type: Array, required: true },
  grants: { type: Array, required: true },
})
const emit = defineEmits(['changed'])
const form = reactive({ kind: 'department', department: '', username: '' })
const saving = shallowRef(false)
const error = shallowRef('')
const receipt = shallowRef('')
const labels = { department: '部门一审', finance: '财务复核', central: '统一审批' }
const grantKinds = ['department', 'finance']
const departmentNames = computed(() => new Map(props.departments.map(row => [row.key, row.name])))
const visibleAccounts = computed(() => props.accounts.filter(person => {
  if (form.kind !== 'department') return form.kind !== 'finance' || Boolean(person.department)
  return Boolean(form.department)
    && (person.department === form.department || person.department_ids?.includes(form.department))
}))
const alreadyGranted = computed(() => props.grants.some(grant =>
  grant.kind === form.kind && grant.department === form.department && grant.username === form.username))

watch(() => form.kind, () => { form.department = ''; form.username = '' })
watch(() => form.department, () => { form.username = '' })

async function save(grant, enabled) {
  if (saving.value || !grant.username) return
  saving.value = true
  error.value = ''
  receipt.value = ''
  try {
    await http.put('/expense-workflows/config/grants', {
      username: grant.username, kind: grant.kind, department: grant.department || '', enabled,
    })
    receipt.value = enabled ? '审批资格已授予。' : '审批资格已撤销。'
    form.username = ''
    emit('changed')
  } catch (failure) {
    error.value = errorDetail(failure, '审批资格保存失败，请重试。')
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <section class="grant-card" aria-labelledby="expense-grants-heading">
    <h2 id="expense-grants-heading">审批资格</h2>
    <p>可为备用审批人增加资格，或撤销已有资格。</p>
    <form @submit.prevent="save(form, true)">
      <fieldset class="grant-card__fields" :disabled="saving">
        <label>审批职责
          <select v-model="form.kind" data-testid="expense-grant-kind">
            <option v-for="kind in grantKinds" :key="kind" :value="kind">{{ labels[kind] }}</option>
          </select>
        </label>
        <label v-if="form.kind === 'department'">授权部门
          <select v-model="form.department" required data-testid="expense-grant-department">
            <option value="" disabled>选择部门</option>
            <option v-for="department in departments" :key="department.key" :value="department.key">{{ department.name }}</option>
          </select>
        </label>
        <label>授权账号
          <select v-model="form.username" required :disabled="!visibleAccounts.length" data-testid="expense-grant-username">
            <option value="" disabled>选择账号</option>
            <option v-for="person in visibleAccounts" :key="person.username" :value="person.username">{{ person.username }}</option>
          </select>
        </label>
      </fieldset>
      <UiButton type="submit" variant="primary" label="授予审批资格" data-testid="expense-grant-save"
        :disabled="!form.username || alreadyGranted" :loading="saving" />
    </form>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-if="receipt" role="status">{{ receipt }}</p>
    <p v-if="!grants.length">暂无费用审批授权。</p>
    <ul v-else class="grant-card__list">
      <li v-for="grant in grants" :key="JSON.stringify([grant.kind, grant.department, grant.username])"
        data-testid="expense-grant-row">
        <span>{{ grant.username }} · {{ labels[grant.kind] }}<template v-if="grant.department">
          · {{ departmentNames.get(grant.department) || grant.department }}</template></span>
        <UiButton variant="ghost" size="sm" label="撤销资格" :aria-label="`撤销 ${grant.username} 的${labels[grant.kind]}资格`"
          data-testid="expense-grant-revoke" :disabled="saving" @click="save(grant, false)" />
      </li>
    </ul>
  </section>
</template>

<style scoped>
.grant-card { display: grid; gap: .75rem; padding: 1rem; border: 1px solid var(--border-1); border-radius: .75rem; }
.grant-card h2, .grant-card p { margin: 0; }
.grant-card h2 { font-size: 1.125rem; }
.grant-card form { display: grid; justify-items: start; gap: .75rem; }
.grant-card__fields { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 14rem), 1fr)); gap: .75rem; width: 100%; border: 0; padding: 0; }
.grant-card label { display: grid; gap: .35rem; }
.grant-card select { width: 100%; min-height: 2.5rem; padding: .4rem .65rem; border: 1px solid var(--border-2); border-radius: .5rem; background: var(--surface-1); color: inherit; font: inherit; }
.grant-card__list { display: grid; gap: .35rem; margin: 0; padding: 0; list-style: none; }
.grant-card__list li { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: .4rem; padding-block: .35rem; border-top: 1px solid var(--border-1); overflow-wrap: anywhere; }
</style>
