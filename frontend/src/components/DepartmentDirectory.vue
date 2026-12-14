<script setup>
import { computed, ref } from 'vue'
import { http } from '../lib/http'
import { UiButton, UiDialog, UiField, UiSelect } from './ui'

const props = defineProps({
  departments: { type: Array, required: true },
  status: { type: String, required: true },
})
const emit = defineEmits(['reload'])

const open = ref(false)
const original = ref(null)
const name = ref('')
const saving = ref(false)
const error = ref('')

const directoryRows = computed(() => {
  const byKey = new Map(props.departments.map((department, index) => [department.key, { department, index }]))
  return props.departments.map(department => {
    const trail = [byKey.get(department.key)]
    const visited = new Set([department.key])
    let parent = byKey.get(department.parent_key)
    while (parent && !visited.has(parent.department.key)) {
      trail.push(parent)
      visited.add(parent.department.key)
      parent = byKey.get(parent.department.parent_key)
    }
    const path = trail.reverse()
    return { department, path, label: path.map(entry => entry.department.name).join(' / ') }
  }).sort((a, b) => {
    for (let index = 0; index < Math.min(a.path.length, b.path.length); index += 1) {
      const difference = a.path[index].index - b.path[index].index
      if (difference) return difference
    }
    return a.path.length - b.path.length
  })
})

const parentOpen = ref(false)
const parentTarget = ref(null)
const parentKey = ref('')
const parentSaving = ref(false)
const parentError = ref('')
const parentRequiresReload = ref(false)
const parentOptions = computed(() => [
  { label: '顶级部门', value: '' },
  ...directoryRows.value
    .filter(row => !row.path.some(entry => entry.department.key === parentTarget.value?.key))
    .map(row => ({ label: row.label, value: row.department.key })),
])
const canSaveParent = computed(() => props.status === 'ready' && parentTarget.value
  && !parentSaving.value && !parentRequiresReload.value
  && (parentKey.value || null) !== parentTarget.value.expectedParentKey
  && parentOptions.value.some(option => option.value === parentKey.value))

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

function editParent(department) {
  parentTarget.value = {
    key: department.key,
    expectedParentKey: department.parent_key ?? null,
  }
  parentKey.value = department.parent_key ?? ''
  parentError.value = ''
  parentRequiresReload.value = false
  parentOpen.value = true
}

function reloadParentDirectory() {
  parentOpen.value = false
  emit('reload')
}

async function saveParent() {
  if (!canSaveParent.value) return
  parentSaving.value = true
  parentError.value = ''
  try {
    await http.put('/admin/departments/parent', {
      key: parentTarget.value.key,
      parent_key: parentKey.value || null,
      expected_parent_key: parentTarget.value.expectedParentKey,
    })
    reloadParentDirectory()
  } catch (failure) {
    const status = failure.response?.status
    if (status === 404 || status === 409) {
      parentRequiresReload.value = true
      parentError.value = '部门层级有变动，请重新读取后再调整。'
    } else {
      const detail = failure.response?.data?.detail
      parentError.value = typeof detail === 'string' ? detail : '上级部门保存失败，请重试。'
    }
  } finally {
    parentSaving.value = false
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
        <li v-for="{ department, label } in directoryRows" :key="department.key" :data-department-key="department.key">
          <span>{{ label }}</span>
          <div class="department-actions">
            <UiButton label="改名" variant="ghost" size="sm" :aria-label="`改名：${department.name}`" @click="edit(department)" />
            <UiButton label="调整上级" variant="ghost" size="sm" :aria-label="`调整上级：${department.name}`"
              data-testid="edit-department-parent" @click="editParent(department)" />
          </div>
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
    <UiDialog v-model="parentOpen" title="调整上级部门" :busy="parentSaving"
      :close-on-backdrop="!parentSaving" :close-on-esc="!parentSaving">
      <UiSelect v-model="parentKey" searchable label="上级部门" :options="parentOptions" :error="parentError"
        :disabled="parentSaving || parentRequiresReload || status !== 'ready'" data-testid="department-parent-select" />
      <template #footer="{ close }">
        <UiButton variant="ghost" label="取消" :disabled="parentSaving" @click="close" />
        <UiButton v-if="parentRequiresReload" variant="primary" label="重新读取" @click="reloadParentDirectory" />
        <UiButton v-else variant="primary" label="保存" :loading="parentSaving" :disabled="!canSaveParent"
          data-testid="save-department-parent" @click="saveParent" />
      </template>
    </UiDialog>
  </section>
</template>

<style scoped>
.department-list {
  display: grid;
  gap: 0.4rem 1rem;
  list-style: none;
  padding: 0;
  margin: 0;
}

.department-list li {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  flex-wrap: wrap;
  overflow-wrap: anywhere;
}

.department-actions {
  display: flex;
  flex-wrap: wrap;
}
</style>
