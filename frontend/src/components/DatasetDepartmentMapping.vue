<script setup>
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { errorDetail, http } from '../lib/http'
import RecordFinder from './ui/RecordFinder.vue'
import { UiButton, UiDialog, UiSelect } from './ui'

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

const departmentChoices = computed(() => [{ label: '暂不分配', value: '' },
  ...(snapshot.value?.departments || []).map(row => ({ value: row.key, label: row.name }))])
function describeMapping(row) {
  const key = assignments.value.get(row.value)
  const dept = departmentChoices.value.find(option => option.value === key)
  return { id: row.value, label: row.value, category: key ? '已分配' : '未分配',
    detail: [dept?.label, row.rows + ' 行'].filter(Boolean).join(' · ') }
}
function showConflict() {
  conflicted.value = true
  message.value = '文件或所属部门有变化。请刷新后核对，再发布。'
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
    message.value = errorDetail(error, '暂时无法查看所属部门，请刷新后再试。')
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
      message.value = '暂时无法确认是否已发布。请刷新后核对所属部门。'
    } else {
      message.value = errorDetail(error, '部门设置未能发布。')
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
  <UiDialog :model-value="Boolean(filename)" title="设置数据所属部门" :description="filename"
    :close-on-backdrop="false" @close="closeMapping">
    <div data-testid="dataset-department-mapping" class="mapping-editor" :aria-busy="loading || saving">
      <p v-if="loading" role="status">正在加载部门设置…</p>
      <p v-if="message" role="alert">{{ message }}</p>
      <p v-if="published" role="status">已发布各行数据的所属部门。</p>
      <UiButton v-if="message && !loading && (conflicted || !snapshot)" size="sm" label="刷新"
        data-testid="reload-department-mapping" @click="loadMapping()" />
      <fieldset v-if="snapshot && !conflicted" class="mapping-fields" :disabled="loading || saving">
        <UiSelect searchable class="mapping-column" label="哪一列写着部门名称或代号？" :model-value="column" data-testid="mapping-column"
          :options="snapshot.columns" :disabled="loading || saving" placeholder="选择含部门名称或代号的列" @change="loadMapping" />
        <template v-if="column && !loading">
          <p>共 {{ snapshot.total_rows }} 行，其中 {{ hiddenRows }} 行还没分配部门。普通员工看不到这些未分配的行。</p>
          <p v-if="!snapshot.departments.length">请先在「账号与组织」中添加部门。</p>
          <RecordFinder :key="column" v-slot="{ rows }" :items="snapshot.values" :describe="describeMapping"
            label="查找表格中的部门" placeholder="搜索表内名称、代号或部门">
            <div v-for="row in rows" :key="row.value" class="mapping-row" :data-source-value="row.value">
              <span><strong>{{ row.value }}</strong> · {{ row.rows }} 行</span>
              <UiSelect searchable :aria-label="row.value + '对应的部门'" :model-value="assignments.get(row.value) || ''"
                :disabled="loading || saving" data-testid="mapping-department" :options="departmentChoices"
                @change="assignDepartment(row.value, $event)" />
            </div>
          </RecordFinder>
          <label class="mapping-grant">
            <input v-model="grantAccess" type="checkbox" data-testid="mapping-grant-access" @change="published = false" />
            <span>允许各部门查看分给自己的数据。员工还需要有权查看该密级的文件。</span>
          </label>
        </template>
      </fieldset>
      <div class="mapping-actions">
        <UiButton variant="ghost" label="关闭" :disabled="saving" @click="closeMapping" />
        <UiButton variant="primary" label="发布部门设置" :loading="saving" :disabled="!canPublish"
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
