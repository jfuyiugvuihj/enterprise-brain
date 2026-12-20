<script setup>
import { computed, ref, watch } from 'vue'
import { errorDetail, http } from '../lib/http'
import { fileAccessLabel } from '../lib/file-access'
import VersionImpact from './VersionImpact.vue'
import { UiButton } from './ui'

const props = defineProps({
  target: { type: Object, default: null },
  disabled: { type: Boolean, default: false },
  receipt: { type: Object, default: null },
})
const emit = defineEmits(['completed', 'refresh', 'clear-receipt'])

const fileInput = ref(null)
const targetSnapshot = ref(null)
const replacementFile = ref(null)
const busy = ref(false)
const errorMessage = ref('')
const resultMessage = ref(props.receipt?.message || '')
const needsRefresh = ref(false)
const changeSummary = ref(props.receipt?.changes || null)
watch(() => props.target, next => {
  if (busy.value) return
  needsRefresh.value = false
  const previous = targetSnapshot.value
  if (!previous) return
  if (next?.dataset_id !== previous.dataset_id) {
    cancelUpdate()
    resultMessage.value = ''
    changeSummary.value = null
  } else if (!resultMessage.value && (next?.version_id !== previous.version_id || fileAccessLabel(next) !== fileAccessLabel(previous))) {
    cancelUpdate()
    errorMessage.value = '目标文件或权限已变化，请重新选择新文件。'
  }
})
const targetExtension = computed(() => extensionOf(targetSnapshot.value?.filename || ''))

function extensionOf(filename) {
  const match = String(filename).match(/\.[^.]+$/)
  return match ? match[0].toLowerCase() : ''
}

function chooseReplacement() {
  if (props.disabled || busy.value || needsRefresh.value || !props.target) return
  if (!props.target.version_id) {
    errorMessage.value = '暂时无法确认当前版本，请刷新文件列表后再试。'
    resultMessage.value = ''
    return
  }
  const extension = extensionOf(props.target.filename)
  if (!['.csv', '.xlsx'].includes(extension)) {
    errorMessage.value = '当前文件格式不支持版本更新，仅支持 .csv 或 .xlsx。'
    resultMessage.value = ''
    return
  }

  targetSnapshot.value = {
    filename: props.target.filename,
    dataset_id: props.target.dataset_id,
    version_id: props.target.version_id,
    classification: props.target.classification,
    owner_id: props.target.owner_id,
    department_ids: Array.isArray(props.target.department_ids) ? [...props.target.department_ids] : props.target.department_ids,
  }
  replacementFile.value = null
  errorMessage.value = ''
  resultMessage.value = ''
  changeSummary.value = null
  if (fileInput.value) fileInput.value.value = ''
  if (props.receipt) emit('clear-receipt')
  fileInput.value?.click()
}

function handleFileChange(event) {
  const file = event.target.files?.[0]
  if (!file || busy.value || !targetSnapshot.value) return
  const incomingExtension = extensionOf(file.name)
  if (!['.csv', '.xlsx'].includes(incomingExtension) || incomingExtension !== targetExtension.value) {
    replacementFile.value = null
    errorMessage.value = '新文件必须与原文件使用相同的 .csv 或 .xlsx 格式；原文件内容未修改。'
    return
  }
  replacementFile.value = file
  errorMessage.value = ''
  resultMessage.value = ''
}

function cancelUpdate() {
  if (busy.value) return
  replacementFile.value = null
  targetSnapshot.value = null
  if (!needsRefresh.value) errorMessage.value = ''
  if (fileInput.value) fileInput.value.value = ''
}

function failureMessage(error) {
  const status = error?.response?.status
  if (status === 409) return '当前文件版本已变化。请刷新数据文件列表并重新选择后再更新。'
  if (status === 503) return '版本更新暂不可用；上一版本仍保留，请稍后重试。'
  if (status === 403) return '当前账号无权更新此数据文件，请联系管理员核对权限。'
  if (!error?.response || ['ECONNABORTED', 'ETIMEDOUT', 'ERR_NETWORK'].includes(error?.code)) {
    return '暂时无法确认是否已更新。请先查看文件的最新版本，避免重复上传。'
  }
  return errorDetail(error, '数据版本更新失败，请稍后重试。')
}

async function confirmUpdate() {
  if (busy.value || props.disabled || needsRefresh.value || !replacementFile.value || !targetSnapshot.value) return
  const target = targetSnapshot.value
  const form = new FormData()
  form.append('file', replacementFile.value, target.filename)
  form.append('new_version', 'true')
  form.append('expected_version_id', String(target.version_id))

  busy.value = true
  errorMessage.value = ''
  resultMessage.value = ''
  try {
    const response = await http.post('/upload-excel', form)
    if (response.status !== 200) {
      needsRefresh.value = true
      errorMessage.value = '暂时无法确认是否已更新。请刷新文件列表核对当前版本。'
      return
    }
    const data = response.data || {}
    if (!data.version_id) {
      needsRefresh.value = true
      errorMessage.value = '暂时无法确认文件是否已更新，请刷新列表核对版本。'
      return
    }
    changeSummary.value = data.version_change || null
    resultMessage.value = data.version_unchanged
      ? '文件内容没有变化，当前版本保持不变。'
      : '版本已更新，旧报告仍可查看。'
    replacementFile.value = null
    emit('completed', target.filename, {
      version: data.version_id, message: resultMessage.value, changes: changeSummary.value,
    })
  } catch (error) {
    needsRefresh.value = error?.response?.status === 409 || !error?.response
    errorMessage.value = failureMessage(error)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="dataset-version" data-testid="dataset-version-panel">
    <UiButton
      variant="secondary"
      class="data-action-btn dataset-version__start"
      type="button"
      data-testid="dataset-version-start"
      :disabled="disabled || busy || needsRefresh || !target"
      @click="chooseReplacement"
    >更新版本</UiButton>
    <input
      ref="fileInput"
      class="dataset-version__input"
      type="file"
      accept=".csv,.xlsx"
      data-testid="dataset-version-input"
      :disabled="disabled || busy"
      @change="handleFileChange"
    >

    <VersionImpact v-if="replacementFile && targetSnapshot" kind="dataset" :source="targetSnapshot"
      :incoming="replacementFile.name" :access="fileAccessLabel(targetSnapshot)" :busy="busy"
      :disabled="disabled || needsRefresh" :error="errorMessage" @cancel="cancelUpdate" @confirm="confirmUpdate" />
    <p v-if="errorMessage" class="dataset-version__message dataset-version__message--error" role="alert" data-testid="dataset-version-error">{{ errorMessage }}</p>
    <UiButton v-if="needsRefresh" variant="secondary" type="button" data-testid="dataset-version-refresh" @click="emit('refresh', targetSnapshot?.filename)">刷新列表核对</UiButton>
    <p v-if="resultMessage" class="dataset-version__message" role="status" data-testid="dataset-version-result">{{ resultMessage }}</p>
    <p v-if="changeSummary" class="dataset-version__message">文件记录数：{{ changeSummary.previous_rows }} → {{ changeSummary.rows }}；新增字段：{{ changeSummary.added_columns?.join('、') || '无' }}；移除字段：{{ changeSummary.removed_columns?.join('、') || '无' }}。</p>
  </div>
</template>

<style scoped>
.dataset-version {
  flex: 1 1 100%;
  min-width: 0;
  max-width: 100%;
  padding: 12px 14px;
  box-sizing: border-box;
}

.dataset-version__input {
  display: none;
}

.dataset-version__start:disabled {
  cursor: not-allowed;
  opacity: 0.6;
}

.dataset-version__message {
  max-width: 360px;
  margin: 6px 0 0;
  color: var(--muted);
  font-size: 13px;
  overflow-wrap: anywhere;
}

.dataset-version__message--error {
  color: var(--danger);
}
</style>
