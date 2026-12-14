<script setup>
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { errorDetail, http } from '../lib/http'
import { UiButton, UiDialog } from './ui'

const props = defineProps({ filename: { type: String, default: '' } })
const emit = defineEmits(['close', 'saved'])
const snapshot = shallowRef(null)
const column = shallowRef('')
const assignments = ref(new Map())
const grantAccess = shallowRef(false)
const loading = shallowRef(false)
const saving = shallowRef(false)
const conflicted = shallowRef(false)
const message = shallowRef('')
const published = shallowRef(false)
let loadController

const endpoint = computed(() => `/data-files/${encodeURIComponent(props.filename)}/department-mapping`)
const canPublish = computed(() => Boolean(snapshot.value?.columns.includes(column.value)
  && assignments.value.size && !loading.value && !saving.value && !conflicted.value))
const hiddenRows = computed(() => {
  if (!snapshot.value || !column.value) return 0
  const mappedRows = snapshot.value.values.reduce((sum, row) =>
    sum + (assignments.value.has(row.value) ? row.rows : 0), 0)
  return Math.max(0, snapshot.value.total_rows - mappedRows)
})

function showConflict() {
  conflicted.value = true
  message.value = '文件版本或部门映射已更新。请重新读取后核对并发布。'
}

function applyMapping(data, selectedColumn = '') {
  if (!data?.version_id || !Number.isInteger(data.revision) || !Array.isArray(data.columns)
      || !Array.isArray(data.values) || !Array.isArray(data.departments) || !Number.isInteger(data.total_rows)) {
    throw new Error('Invalid department mapping response')
  }
  snapshot.value = data
  column.value = selectedColumn || data.mapping?.column || ''
  const activeMapping = data.mapping?.column === column.value ? data.mapping : null
  const departments = new Set(data.departments.map(department => department.key))
  assignments.value = new Map(Object.entries(activeMapping?.values || {}).filter(([, key]) => departments.has(key)))
  grantAccess.value = activeMapping?.grant_access === true
}

async function loadMapping(selectedColumn = '') {
  if (!props.filename || saving.value) return
  loadController?.abort()
  const controller = new AbortController()
  loadController = controller
  const previousColumn = column.value
  column.value = selectedColumn
  loading.value = true
  message.value = ''
  published.value = false
  try {
    const { data } = await http.get(endpoint.value, {
      params: selectedColumn ? { column: selectedColumn } : {},
      signal: controller.signal,
    })
    if (controller.signal.aborted) return
    if (selectedColumn && snapshot.value && (data.version_id !== snapshot.value.version_id
        || data.revision !== snapshot.value.revision)) {
      column.value = previousColumn
      showConflict()
      return
    }
    applyMapping(data, selectedColumn)
    conflicted.value = false
  } catch (error) {
    if (controller.signal.aborted) return
    column.value = previousColumn
    message.value = errorDetail(error, '部门映射读取失败，请重新读取。')
  } finally {
    if (loadController === controller) loading.value = false
  }
}

function assignDepartment(value, key) {
  if (key) assignments.value.set(value, key)
  else assignments.value.delete(value)
  published.value = false
}

async function publishMapping() {
  if (!canPublish.value) return
  const filename = props.filename
  const target = snapshot.value
  saving.value = true
  published.value = false
  message.value = ''
  try {
    const { data } = await http.put(endpoint.value, {
      expected_version_id: target.version_id,
      expected_revision: target.revision,
      column: column.value,
      values: Object.fromEntries(assignments.value),
      grant_access: grantAccess.value,
    })
    if (props.filename !== filename) return
    applyMapping(data)
    published.value = true
    emit('saved', filename)
  } catch (error) {
    if (props.filename !== filename) return
    if (error?.response?.status === 409) showConflict()
    else if (!error?.response || error.response.status === 503) {
      conflicted.value = true
      message.value = '暂时无法确认发布结果。请重新读取后核对当前映射。'
    } else {
      message.value = errorDetail(error, '部门映射发布失败。')
    }
  } finally {
    saving.value = false
  }
}

function closeMapping() {
  if (!saving.value) emit('close')
}

watch(() => props.filename, (filename) => {
  loadController?.abort()
  snapshot.value = null
  column.value = ''
  assignments.value = new Map()
  grantAccess.value = false
  conflicted.value = false
  published.value = false
  loading.value = false
  message.value = ''
  if (filename) void loadMapping()
}, { immediate: true })
onBeforeUnmount(() => loadController?.abort())
</script>

<template>
  <UiDialog :model-value="Boolean(filename)" title="设置部门映射" :description="filename"
    :close-on-backdrop="false" @close="closeMapping">
    <div data-testid="dataset-department-mapping" class="mapping-editor" :aria-busy="loading || saving">
      <p v-if="loading" role="status">正在读取部门映射…</p>
      <p v-if="message" role="alert">{{ message }}</p>
      <p v-if="published" role="status">部门映射已发布。</p>
      <UiButton v-if="message && !loading && (conflicted || !snapshot)" size="sm" label="重新读取"
        data-testid="reload-department-mapping" @click="loadMapping()" />
      <fieldset v-if="snapshot && !conflicted" class="mapping-fields" :disabled="loading || saving">
        <label class="mapping-column">
          <span>部门来源列</span>
          <select :value="column" data-testid="mapping-column" @change="loadMapping($event.target.value)">
            <option value="" disabled>选择含部门名称或代号的列</option>
            <option v-for="name in snapshot.columns" :key="name" :value="name">{{ name }}</option>
          </select>
        </label>
        <template v-if="column && !loading">
          <p>共 {{ snapshot.total_rows }} 行，{{ hiddenRows }} 行未映射。普通账号无法查看未映射的行。</p>
          <p v-if="!snapshot.departments.length">请先在账号管理中建立部门。</p>
          <label v-for="row in snapshot.values" :key="row.value" class="mapping-row" :data-source-value="row.value">
            <span><strong>{{ row.value }}</strong> · {{ row.rows }} 行</span>
            <select :value="assignments.get(row.value) || ''" data-testid="mapping-department"
              @change="assignDepartment(row.value, $event.target.value)">
              <option value="">不映射</option>
              <option v-for="department in snapshot.departments" :key="department.key" :value="department.key">
                {{ department.name }}
              </option>
            </select>
          </label>
          <label class="mapping-grant">
            <input v-model="grantAccess" type="checkbox" data-testid="mapping-grant-access" @change="published = false" />
            <span>向映射中的部门开放各自对应的行，仍受文件密级限制</span>
          </label>
        </template>
      </fieldset>
      <div class="mapping-actions">
        <UiButton variant="ghost" label="关闭" :disabled="saving" @click="closeMapping" />
        <UiButton variant="primary" label="发布映射" :loading="saving" :disabled="!canPublish"
          data-testid="save-department-mapping" @click="publishMapping" />
      </div>
    </div>
  </UiDialog>
</template>

<style scoped>
.mapping-editor,
.mapping-fields {
  display: grid;
  gap: var(--s-3, 12px);
  min-width: 0;
}

.mapping-fields {
  margin: 0;
  padding: 0;
  border: 0;
}

.mapping-editor p {
  margin: 0;
  color: var(--text-2);
  overflow-wrap: anywhere;
}

.mapping-editor p[role="alert"] {
  color: var(--danger);
}

.mapping-column,
.mapping-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1.5fr);
  align-items: center;
  gap: var(--s-3, 12px);
  overflow-wrap: anywhere;
}

.mapping-editor select {
  width: 100%;
  min-width: 0;
  min-height: var(--control-h-md, 40px);
  padding-inline: var(--s-2, 8px);
  border: 1px solid var(--border-2);
  border-radius: var(--r-sm, 8px);
  color: var(--text-1);
  background: var(--surface-1);
  font: inherit;
}

.mapping-grant {
  display: flex;
  align-items: baseline;
  gap: var(--s-2, 8px);
}

.mapping-actions {
  position: sticky;
  bottom: 0;
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: var(--s-2, 8px);
  padding-block: var(--s-2, 8px);
  background: var(--surface-2);
}

@media (max-width: 480px) {
  .mapping-column,
  .mapping-row {
    grid-template-columns: minmax(0, 1fr);
    gap: var(--s-2, 8px);
  }
}
</style>
