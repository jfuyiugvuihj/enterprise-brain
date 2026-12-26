<script setup>
import UiSearchSuggestions from './ui/UiSearchSuggestions.vue'
import RecordFinder from './ui/RecordFinder.vue'
import { computed, shallowRef } from 'vue'
import { errorDetail, http } from '../lib/http'
import { ChevronLeft, ChevronRight, Pencil, Plus, UserRound, Users } from 'lucide-vue-next'
import { jobTitle, USER_CREATABLE_ROLES, userRoleLabel } from '../lib/users'
import { UiButton, UiDialog, UiField, UiSelect } from './ui'

const props = defineProps({
  members: { type: Array, default: () => [] },
  selectedId: { type: String, default: '' },
  filter: { type: String, default: '' },
  status: { type: String, required: true },
  jobRoles: { type: Array, required: true },
})
const emit = defineEmits(['reload', 'choose', 'account', 'update:filter'])
const description = shallowRef('')
const receipt = shallowRef('')
const directory = computed(() => {
  const grouped = new Map()
  for (const member of props.members) {
    if (!grouped.has(member.job_role_id)) grouped.set(member.job_role_id, [])
    grouped.get(member.job_role_id).push(member)
  }
  return props.jobRoles.map(job => ({
    ...job, title: jobTitle(job.name), members: grouped.get(job.id) || [],
  }))
})
const matches = computed(() => {
  const terms = props.filter.trim().toLowerCase().split(/\s+/)
  return directory.value.filter(job => {
    const text = [job.title, job.description, userRoleLabel(job.role),
      ...job.members.flatMap(member => [member.username, member.department])].join(' ').toLowerCase()
    return terms.every(term => text.includes(term))
  })
})
const suggestions = computed(() => matches.value.slice(0, 5).map(job => ({
  id: job.id, label: job.title, detail: userRoleLabel(job.role) + ' · ' + job.members.length + ' 人',
})))
const current = computed(() => props.selectedId
  ? directory.value.find(job => job.id === props.selectedId) : matches.value[0])
function search(value) {
  emit('update:filter', value)
  if (props.selectedId) emit('choose', '')
}
const open = shallowRef(false)
const original = shallowRef(null)
const name = shallowRef('')
const role = shallowRef('staff')
const saving = shallowRef(false)
const error = shallowRef('')
const requiresReload = shallowRef(false)
const prefix = computed(() => original.value?.name.slice(0, original.value.name.length - original.value.title.length) || '')
const canSave = computed(() => Boolean(name.value.trim()) && prefix.value.length + name.value.trim().length <= 100
  && description.value.length <= 500
  && !requiresReload.value && !saving.value)
const roleOptions = USER_CREATABLE_ROLES.map(value => ({ value, label: userRoleLabel(value) }))

function edit(jobRole = null) {
  original.value = jobRole
  name.value = jobRole?.title ?? ''
  description.value = jobRole?.description ?? ''
  receipt.value = ''
  role.value = jobRole?.role ?? 'staff'
  error.value = ''
  requiresReload.value = false
  open.value = true
}

async function save() {
  if (!canSave.value) return
  const displayName = prefix.value + name.value.trim()
  saving.value = true
  error.value = ''
  try {
    let result
    if (original.value) {
      result = await http.put('/admin/job-roles', {
        id: original.value.id, name: displayName, expected_name: original.value.name,
        description: description.value, expected_description: original.value.description ?? '',
      })
    } else {
      result = await http.post('/admin/job-roles', { name: displayName, role: role.value, description: description.value })
    }
    open.value = false
    receipt.value = original.value ? '岗位信息已更新' : '岗位已新增'
    emit('update:filter', '')
    emit('reload')
    emit('choose', result.data.id)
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

function describeMember(row) {
  return { id: row.username, label: row.username, detail: row.department }
}
</script>

<template>
  <section data-testid="admin-job-roles">
    <p v-if="status === 'loading'" role="status">正在读取岗位目录…</p>
    <div v-else-if="status !== 'ready'" class="panel-card" role="alert">
      <p>岗位目录暂时不可用。</p>
      <UiButton label="重新读取" size="sm" @click="emit('reload')" />
    </div>
    <div v-else class="jobs" :class="{ 'jobs--detail': selectedId }">
      <section class="panel-card jobs-list">
        <header>
          <h2>岗位目录</h2>
          <UiButton label="新增岗位" variant="primary" size="sm" data-testid="new-job-role" @click="edit()">
            <template #icon><Plus :size="18" /></template>
          </UiButton>
        </header>
        <UiSearchSuggestions :model-value="filter" label="查找岗位" placeholder="搜索岗位、成员或部门"
          :items="suggestions" :more-available="matches.length > 5"
          @update:model-value="search" @select="receipt = ''; emit('choose', $event.id)" />
        <p v-if="!jobRoles.length">还没有岗位。新增岗位后，即可为账号分配。</p>
        <p v-else-if="!matches.length">没找到这个岗位，请换个词试试。</p>
        <UiButton custom-layout v-for="job in matches" :key="job.id" type="button" class="job-row" :data-job-role-id="job.id"
          :aria-pressed="current?.id === job.id" @click="receipt = ''; emit('choose', job.id)">
          <strong>{{ job.title }} <small v-if="job.title !== job.name">演练</small></strong>
          <span>{{ job.members.length }} 人</span><ChevronRight :size="17" />
        </UiButton>
      </section>
      <section class="panel-card job-info">
        <UiButton custom-layout class="job-back" type="button" @click="receipt = ''; emit('choose', '')">
          <ChevronLeft :size="18" />返回岗位列表
        </UiButton>
        <p v-if="receipt && selectedId" role="status">{{ receipt }}</p>
        <template v-if="current">
          <header>
            <h2>{{ current.title }}</h2>
            <UiButton custom-layout class="job-rename" type="button" :aria-label="'改名 ' + current.title" @click="edit(current)">
              <Pencil :size="16" />编辑
            </UiButton>
          </header>
          <dl>
            <dt>岗位职责</dt><dd>{{ current.description || '未填写' }}</dd>
            <dt>权限模板</dt><dd>{{ userRoleLabel(current.role) }}</dd>
            <dt>审批资格</dt><dd>需单独授权并指派</dd>
          </dl>
          <h3>成员（{{ current.members.length }} 人）</h3>
          <div v-if="!current.members.length" class="job-empty">
            <Users :size="32" /><p>暂无成员</p>
            <UiButton label="去分配岗位" size="sm" @click="emit('account', current.id, '')" />
          </div>
          <RecordFinder v-else :key="current.id" v-slot="{ rows }" :items="current.members" :describe="describeMember"
            label="查找岗位成员" placeholder="搜索账号或部门">
            <UiButton custom-layout v-for="row in rows" :key="row.username" class="job-member" type="button"
              @click="emit('account', current.id, row.username)">
              <UserRound :size="19" /><span><strong>{{ row.username }}</strong>{{ row.department }}</span>
              <b>查看账号</b><ChevronRight :size="16" />
            </UiButton>
          </RecordFinder>
        </template>
        <p v-else>{{ selectedId ? '此岗位已不可用，请重新选择。' : '选择一个岗位查看职责和成员。' }}</p>
      </section>
    </div>
    <UiDialog v-model="open" :title="original ? '编辑岗位' : '新增岗位'" :busy="saving"
      :close-on-backdrop="!saving" :close-on-esc="!saving">
      <div class="job-form">
      <UiField v-model="name" label="岗位名称" required :error="error"
        :maxlength="100 - prefix.length" data-testid="job-role-name" />
      <UiField v-model="description" multiline :rows="3" label="岗位职责" placeholder="选填，例如核对客户现场的复测结果"
        :maxlength="500" data-testid="job-description" />
      <UiSelect v-if="!original" v-model="role" label="权限模板" :options="roleOptions" data-testid="job-role-base-role" />
      <p v-else>权限模板为{{ userRoleLabel(original.role) }}。</p>
      </div>
      <template #footer="{ close }">
        <UiButton variant="ghost" label="取消" :disabled="saving" @click="close" />
        <UiButton variant="primary" label="保存岗位" :loading="saving" :disabled="!canSave"
          data-testid="save-job-role" @click="save" />
      </template>
    </UiDialog>
  </section>
</template>

<style scoped src="./JobDirectory.css"></style>
