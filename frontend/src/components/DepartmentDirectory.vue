<script setup>
import { ref } from 'vue'
import { http } from '../lib/http'
import { UiButton, UiDialog, UiField } from './ui'

defineProps({
  departments: { type: Array, required: true },
  status: { type: String, required: true },
})
const emit = defineEmits(['reload'])

const open = ref(false)
const original = ref(null)
const name = ref('')
const saving = ref(false)
const error = ref('')

function edit(department = null) {
  original.value = department
  name.value = department?.name ?? ''
  error.value = ''
  open.value = true
}

async function save() {
  const displayName = name.value.trim()
  if (!displayName || displayName.length > 100 || saving.value) return
  saving.value = true
  error.value = ''
  try {
    if (original.value) {
      await http.put('/admin/departments', {
        key: original.value.key,
        expected_name: original.value.name,
        name: displayName,
      })
    } else {
      await http.post('/admin/departments', { name: displayName })
    }
    open.value = false
    emit('reload')
  } catch (failure) {
    const detail = failure.response?.data?.detail
    error.value = typeof detail === 'string' ? detail : '保存失败，请重试。'
    if ([404, 409].includes(failure.response?.status)) emit('reload')
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <section v-if="status !== 'legacy'" class="panel-shell" data-testid="admin-department-directory">
    <header class="panel-head">
      <h2>部门管理</h2>
      <UiButton v-if="status === 'ready'" label="新增部门" size="sm" data-testid="new-department" @click="edit()" />
    </header>
    <p v-if="status === 'loading'" role="status">正在读取部门目录…</p>
    <div v-else-if="status === 'unavailable'" role="alert">
      <p>部门目录暂时不可用。</p>
      <UiButton label="重试" size="sm" @click="emit('reload')" />
    </div>
    <template v-else>
      <p v-if="!departments.length">还没有部门。新增后即可给账号分配部门。</p>
      <ul v-else class="department-list">
        <li v-for="department in departments" :key="department.key" :data-department-key="department.key">
          <span>{{ department.name }}</span>
          <UiButton label="改名" variant="ghost" size="sm" :aria-label="`改名：${department.name}`" @click="edit(department)" />
        </li>
      </ul>
    </template>
    <UiDialog v-model="open" :title="original ? '修改部门名称' : '新增部门'" :busy="saving">
      <UiField v-model="name" label="部门名称" required :error="error" data-testid="directory-department-name" />
      <template #footer="{ close }">
        <UiButton variant="ghost" label="取消" :disabled="saving" @click="close" />
        <UiButton variant="primary" label="保存" :loading="saving" :disabled="!name.trim() || name.trim().length > 100"
          data-testid="directory-save-department" @click="save" />
      </template>
    </UiDialog>
  </section>
</template>

<style scoped>
.department-list {
  display: grid;
  gap: 0.4rem 1rem;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 15rem), 1fr));
  list-style: none;
  padding: 0;
  margin: 0;
}

.department-list li {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  overflow-wrap: anywhere;
}
</style>
