<script setup>
import { computed, shallowRef } from 'vue'
import { errorDetail, http } from '../lib/http'
import { USER_CREATABLE_ROLES, userRoleLabel } from '../lib/users'
import { UiButton, UiDialog, UiField, UiSelect } from './ui'

defineProps({
  status: { type: String, required: true },
  jobRoles: { type: Array, required: true },
})
const emit = defineEmits(['reload'])
const open = shallowRef(false)
const original = shallowRef(null)
const name = shallowRef('')
const role = shallowRef('staff')
const saving = shallowRef(false)
const error = shallowRef('')
const requiresReload = shallowRef(false)
const canSave = computed(() => Boolean(name.value.trim()) && name.value.trim().length <= 100
  && !requiresReload.value && !saving.value)
const roleOptions = USER_CREATABLE_ROLES.map(value => ({ value, label: userRoleLabel(value) }))

function edit(jobRole = null) {
  original.value = jobRole
  name.value = jobRole?.name ?? ''
  role.value = jobRole?.role ?? 'staff'
  error.value = ''
  requiresReload.value = false
  open.value = true
}

async function save() {
  if (!canSave.value) return
  const displayName = name.value.trim()
  saving.value = true
  error.value = ''
  try {
    if (original.value) {
      await http.put('/admin/job-roles', {
        id: original.value.id, name: displayName, expected_name: original.value.name,
      })
    } else {
      await http.post('/admin/job-roles', { name: displayName, role: role.value })
    }
    open.value = false
    emit('reload')
  } catch (failure) {
    error.value = errorDetail(failure, '岗位未能保存。')
    if (!failure.response || [404, 409, 503].includes(failure.response.status)) {
      requiresReload.value = true
      error.value += ' 请关闭窗口并重新读取岗位后再操作。'
      emit('reload')
    }
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <section v-if="status !== 'legacy'" class="panel-shell" data-testid="admin-job-roles">
    <header class="panel-head">
      <h2>岗位管理</h2>
      <UiButton v-if="status === 'ready'" label="新增岗位" size="sm" data-testid="new-job-role" @click="edit()" />
    </header>
    <p v-if="status === 'loading'" role="status">正在读取岗位目录…</p>
    <div v-else-if="status === 'unavailable'" role="alert">
      <p>岗位目录暂时不可用。</p>
      <UiButton label="重新读取" size="sm" @click="emit('reload')" />
    </div>
    <template v-else>
      <p v-if="!jobRoles.length">新增岗位后，即可为账号分配。</p>
      <ul v-else class="job-role-list">
        <li v-for="jobRole in jobRoles" :key="jobRole.id" :data-job-role-id="jobRole.id">
          <div>
            <strong>{{ jobRole.name }}</strong>
            <span> · {{ userRoleLabel(jobRole.role) }}</span>
          </div>
          <UiButton label="改名" variant="ghost" size="sm" :aria-label="`改名 ${jobRole.name}`" @click="edit(jobRole)" />
        </li>
      </ul>
    </template>
    <UiDialog v-model="open" :title="original ? '修改岗位名称' : '新增岗位'" :busy="saving"
      :close-on-backdrop="!saving" :close-on-esc="!saving">
      <UiField v-model="name" label="岗位名称" required :error="error"
        hint="最多 100 个字符。" data-testid="job-role-name" />
      <UiSelect v-if="!original" v-model="role" label="权限模板" :options="roleOptions" data-testid="job-role-base-role" />
      <p v-else>权限模板为{{ userRoleLabel(original.role) }}。</p>
      <template #footer="{ close }">
        <UiButton variant="ghost" label="取消" :disabled="saving" @click="close" />
        <UiButton variant="primary" label="保存岗位" :loading="saving" :disabled="!canSave"
          data-testid="save-job-role" @click="save" />
      </template>
    </UiDialog>
  </section>
</template>

<style scoped>
.job-role-list {
  display: grid;
  gap: 0.4rem 1rem;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 16rem), 1fr));
  list-style: none;
  padding: 0;
  margin: 0;
}

.job-role-list li {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  overflow-wrap: anywhere;
}
</style>
