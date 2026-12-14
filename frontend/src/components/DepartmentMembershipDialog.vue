<script setup>
import { computed, ref, watch } from 'vue'
import { http } from '../lib/http'
import { UiButton, UiDialog, UiField } from './ui'

const props = defineProps({ username: { type: String, default: '' }, departments: { type: Array, required: true } })
const emit = defineEmits(['close', 'saved'])
const account = ref(null)
const departmentIds = ref([])
const departmentSearch = ref('')
const loading = ref(false)
const saving = ref(false)
const conflicted = ref(false)
const error = ref('')
let reads = 0

const available = computed(() => props.departments.filter(item => item.key !== account.value?.department))
const searchTerm = computed(() => departmentSearch.value.normalize('NFKC').trim().toLowerCase())
const shownDepartments = computed(() => available.value.filter(item =>
  item.name.normalize('NFKC').toLowerCase().includes(searchTerm.value)))
const missingDepartments = computed(() => departmentIds.value.filter(key =>
  !available.value.some(department => department.key === key)))
const primaryName = computed(() => props.departments.find(item => item.key === account.value?.department)?.name
  || account.value?.department || '未分配')

async function load(username) {
  const token = ++reads
  account.value = null
  departmentIds.value = []
  departmentSearch.value = ''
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
          <div v-if="available.length" class="membership-search">
            <UiField v-model="departmentSearch" label="搜索兼任部门" placeholder="输入部门名称"
              type="search" autocomplete="off" :maxlength="100" />
            <UiButton v-if="searchTerm" label="清除搜索" type="button" variant="secondary" size="sm"
              @click="departmentSearch = ''" />
          </div>
          <p class="membership-summary" aria-live="polite" data-testid="membership-search-summary">
            已选 {{ departmentIds.length }} 个部门<span v-if="searchTerm">，当前匹配 {{ shownDepartments.length }} 个</span>。
          </p>
          <p v-if="searchTerm && !shownDepartments.length" class="membership-summary">
            没有匹配的部门。可以换个名称或清除搜索。
          </p>
          <p v-else-if="!available.length" class="membership-summary">没有其他部门可选。</p>
          <label v-for="department in shownDepartments" :key="department.key" :data-membership-key="department.key">
            <input v-model="departmentIds" type="checkbox" :value="department.key" />
            {{ department.name }}
          </label>
          <label v-for="key in missingDepartments" :key="key">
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
  min-width: 0;
  margin: 0;
  padding: 0.75rem;
  border: 1px solid var(--line);
  border-radius: 0.75rem;
}

.membership-form legend { padding: 0 0.25rem; font-weight: 600; }

.membership-search {
  display: flex;
  align-items: end;
  gap: 0.5rem;
}

.membership-search > :first-child {
  flex: 1;
  min-width: 0;
}

.membership-summary {
  margin: 0;
  color: var(--ink-soft);
}

.membership-form label {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  min-height: 44px;
  padding: 0.4rem 0.5rem;
  border-radius: 0.5rem;
  overflow-wrap: anywhere;
  cursor: pointer;
}

.membership-form label:has(input:checked) { background: var(--brand-soft); }

.membership-form input[type='checkbox'] {
  flex: none;
  inline-size: 18px;
  block-size: 18px;
  accent-color: var(--accent);
}
</style>
