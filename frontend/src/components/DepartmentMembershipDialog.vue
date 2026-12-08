<script setup>
import { computed, ref, watch } from 'vue'
import { http } from '../lib/http'
import { UiButton, UiDialog } from './ui'

const props = defineProps({ username: { type: String, default: '' }, departments: { type: Array, required: true } })
const emit = defineEmits(['close', 'saved'])
const account = ref(null)
const departmentIds = ref([])
const loading = ref(false)
const saving = ref(false)
const conflicted = ref(false)
const error = ref('')
let reads = 0

const available = computed(() => props.departments.filter(item => item.key !== account.value?.department))
const primaryName = computed(() => props.departments.find(item => item.key === account.value?.department)?.name
  || account.value?.department || '未分配')

async function load(username) {
  const token = ++reads
  account.value = null
  departmentIds.value = []
  error.value = ''
  conflicted.value = false
  loading.value = Boolean(username)
  if (!username) return
  try {
    const { data } = await http.get('/admin/department-memberships')
    if (token !== reads) return
    account.value = data.assignments?.find(row => row.username === username) || null
    if (!account.value) {
      error.value = '未查到该账号，请重新读取名册。'
      return
    }
    departmentIds.value = [...account.value.department_ids]
  } catch (_) {
    if (token === reads) error.value = '暂时无法读取部门归属。'
  } finally {
    if (token === reads) loading.value = false
  }
}

async function save() {
  if (!account.value || saving.value || loading.value || conflicted.value) return
  const username = props.username
  saving.value = true
  error.value = ''
  try {
    await http.put('/users/department-memberships', {
      username, expected_auth_version: account.value.auth_version, department_ids: departmentIds.value,
    })
    emit('saved')
    emit('close')
  } catch (failure) {
    const detail = failure.response?.data?.detail
    error.value = typeof detail === 'string' ? detail : '保存结果暂时无法确认，请重新读取。'
    conflicted.value = !failure.response || failure.response.status === 409
  } finally {
    saving.value = false
  }
}

watch(() => props.username, load, { immediate: true })
</script>

<template>
  <UiDialog :model-value="Boolean(username)" title="分配兼任部门" :description="username" :busy="saving"
    @update:model-value="value => { if (!value && !saving) emit('close') }">
    <div class="membership-form" data-testid="department-membership-dialog">
      <p v-if="loading" role="status">正在读取部门归属…</p>
      <p v-if="error" role="alert">{{ error }}</p>
      <UiButton v-if="error && (!account || conflicted)" label="重新读取" size="sm" @click="load(username)" />
      <template v-if="account">
        <p>主部门：{{ primaryName }}</p>
        <p v-if="!account.department">请先为该账号分配主部门。</p>
        <fieldset :disabled="saving || conflicted || (!account.department && !departmentIds.length)">
          <legend>兼任部门</legend>
          <label v-for="department in available" :key="department.key" :data-membership-key="department.key">
            <input v-model="departmentIds" type="checkbox" :value="department.key" />
            {{ department.name }}
          </label>
          <label v-for="key in departmentIds.filter(id => !available.some(dept => dept.key === id))" :key="key">
            <input v-model="departmentIds" type="checkbox" :value="key" />
            {{ key }}（当前目录里无该项）
          </label>
        </fieldset>
      </template>
    </div>
    <template #footer>
      <UiButton label="取消" variant="ghost" :disabled="saving" @click="emit('close')" />
      <UiButton label="保存部门归属" variant="primary" :loading="saving" :disabled="!account || loading || conflicted"
        data-testid="save-department-memberships" @click="save" />
    </template>
  </UiDialog>
</template>

<style scoped>
.membership-form fieldset {
  display: grid;
  gap: 0.5rem;
}

.membership-form label {
  display: flex;
  align-items: baseline;
  gap: 0.5rem;
}
</style>
