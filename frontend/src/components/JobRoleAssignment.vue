<script setup>
import { computed, shallowRef, watch } from 'vue'
import { errorDetail, http } from '../lib/http'
import { jobOptionLabel, userRoleLabel } from '../lib/users'
import { UiButton, UiDialog, UiSelect } from './ui'

const props = defineProps({
  target: { type: Object, default: null },
  jobRoles: { type: Array, required: true },
})
const emit = defineEmits(['close', 'reload', 'saved'])
const jobRoleId = shallowRef('')
const saving = shallowRef(false)
const message = shallowRef('')
const requiresReload = shallowRef(false)
const selected = computed(() => props.jobRoles.find(item => item.id === jobRoleId.value))
const options = computed(() => props.jobRoles.map(item => ({
  value: item.id,
  label: `${jobOptionLabel(item.name)} · ${userRoleLabel(item.role)}`,
})))
const departmentRequired = computed(() => selected.value?.role === 'manager' && !props.target?.department?.trim())
const canSave = computed(() => Boolean(props.target && Number.isInteger(props.target.auth_version)
  && selected.value && !departmentRequired.value && !requiresReload.value && !saving.value))

watch(() => props.target, (target) => {
  jobRoleId.value = target?.job_role_id ?? ''
  message.value = ''
  requiresReload.value = false
}, { immediate: true })

function close() {
  if (!saving.value) emit('close')
}

function reload() {
  emit('reload')
  close()
}

async function save() {
  if (!canSave.value) return
  const target = props.target
  const id = jobRoleId.value
  const role = selected.value.role
  saving.value = true
  message.value = ''
  try {
    const { data } = await http.put('/users/job-role', {
      username: target.username, job_role_id: id, expected_auth_version: target.auth_version,
    })
    if (data?.username !== target.username || data.job_role_id !== id || data.role !== role
        || !Number.isInteger(data.auth_version) || data.auth_version < target.auth_version
        || typeof data.changed !== 'boolean') {
      throw new Error('Invalid job assignment response')
    }
    emit('saved', data)
  } catch (error) {
    if (!error.response || [409, 503].includes(error.response.status)) {
      requiresReload.value = true
      const detail = errorDetail(error, '暂时无法确认岗位分配结果。')
      message.value = `${detail} 请重新读取后再操作。`
    } else {
      message.value = errorDetail(error, '岗位分配失败。')
    }
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <UiDialog :model-value="Boolean(target)" title="分配岗位" :description="target?.username || ''" :busy="saving"
    :close-on-backdrop="!saving" :close-on-esc="!saving" @close="close">
    <UiSelect v-model="jobRoleId" searchable label="岗位" :options="options" :disabled="saving || requiresReload"
      data-testid="assign-job-role" />
    <p v-if="selected && !departmentRequired" class="demo-note">
      保存后使用{{ userRoleLabel(selected.role) }}权限，所属部门保持原归属。
    </p>
    <p v-if="departmentRequired" role="status">请先为该账号分配部门，再分配部门负责人岗位。</p>
    <p v-if="message" role="alert">{{ message }}</p>
    <template #footer>
      <UiButton variant="ghost" label="关闭" :disabled="saving" @click="close" />
      <UiButton v-if="requiresReload" label="重新读取" data-testid="reload-job-assignment" @click="reload" />
      <UiButton variant="primary" label="保存岗位" :loading="saving" :disabled="!canSave"
        data-testid="save-user-job-role" @click="save" />
    </template>
  </UiDialog>
</template>
