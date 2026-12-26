<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { FilePlus2, X } from 'lucide-vue-next'
import { http } from '../lib/http'
import { UiButton, UiDialog } from './ui'

const props = defineProps({ catalog: { type: Object, required: true } })
const emit = defineEmits(['back'])
const visible = ref(false), input = ref(null), choose = ref(null), file = ref(null), name = ref('')
const error = ref(''), busy = ref(false), progress = ref(0), unknown = ref(false)
const maxGB = computed(() => props.catalog.policy.max_gb)
const sizeLabel = computed(() => {
  const bytes = file.value?.size || 0
  if (bytes < 1e4) return bytes + ' 字节'
  return bytes < 1e9 ? (bytes / 1e6).toFixed(2) + ' MB' : (bytes / 1e9).toFixed(2) + ' GB'
})
const problem = computed(() => {
  if (!file.value) return ''
  if (!/\.gguf$/i.test(file.value.name) || !file.value.size) return '请选择非空的单个 GGUF 文件。'
  if (file.value.size > maxGB.value * 1e9) return '超过已保存的单模型上限，请返回管理核对设置。'
  if (!name.value) return ''
  if (!/^[a-z0-9][a-z0-9_-]{0,63}$/.test(name.value) || name.value === 'auto' || name.value.includes('cloud'))
    return '名称需以小写字母或数字开头，避开 auto 和 cloud。'
  if (props.catalog.models.some(row => [name.value, name.value + ':latest'].includes(row.name.toLowerCase())))
    return '模型名称已存在，请换一个名称。'
  return ''
})
let controller
onMounted(async () => {
  visible.value = true
  await nextTick()
  nextTick(() => choose.value?.focus())
})
onBeforeUnmount(() => controller?.abort())
function selectFile(value) {
  if (busy.value || unknown.value) return
  file.value = value
  input.value.value = ''
  error.value = ''
  name.value = value ? value.name.replace(/\.gguf$/i, '').toLowerCase()
    .replace(/[^a-z0-9_-]+/g, '-').replace(/^[-_]+|[-_]+$/g, '').slice(0, 64) : ''
}
function back() {
  if (!busy.value) emit('back')
}
async function submit() {
  if (busy.value || !file.value || !name.value || problem.value) return
  error.value = ''
  busy.value = true
  progress.value = 0
  controller = new AbortController()
  try {
    if (unknown.value) {
      const { data } = await http.get('/models')
      const found = data.models.find(row => row.name === name.value + ':latest')
      if (found) emit('back', found)
      else {
        error.value = '列表里还没有该模型。请确认上一笔已结束后再导入。'
        unknown.value = false
      }
      return
    }
    const { data } = await http.post('/models/import', file.value, {
      params: { name: name.value }, headers: { 'Content-Type': 'application/octet-stream' },
      timeout: 0, signal: controller.signal,
      onUploadProgress: ({ loaded }) => {
        progress.value = Math.min(100, Math.floor(100 * loaded / file.value.size))
      },
    })
    emit('back', data)
  } catch (e) {
    const detail = e.response?.data?.detail
    if (e.code === 'ERR_CANCELED') error.value = '已取消上传。'
    else if (e.response?.status === 413) error.value = '文件超出服务器允许的上传大小。'
    else {
      unknown.value = unknown.value || !e.response || [502, 503, 504].includes(e.response.status)
      error.value = typeof detail === 'string' && /[一-龥]/.test(detail) ? detail :
        unknown.value ? '连接已中断，请先核对模型列表。' : '暂时无法导入，请检查文件和管理员权限。'
    }
  } finally {
    busy.value = false
    controller = null
  }
}
</script>

<template>
  <UiDialog :model-value="visible" title="导入模型文件" layout="chat-model" :close-on-backdrop="false"
            :close-on-esc="!busy" @update:model-value="back">
    <div class="import-form">
      <p class="hint">选择来自可信来源的单个 GGUF 对话模型。文件仅发到本机服务，导入后需另行启用。</p>
      <input ref="input" type="file" accept=".gguf" hidden aria-label="本地模型文件" @change="selectFile($event.target.files[0])" />
      <div class="file-row">
        <UiButton ref="choose" :disabled="busy || unknown" @click="input.click()">
          <template #icon><FilePlus2 :size="16" aria-hidden="true" /></template>选择文件
        </UiButton>
        <span>{{ file ? file.name : '未选择文件' }}
          <small v-if="file">{{ sizeLabel }}</small>
        </span>
        <UiButton v-if="file" variant="ghost" aria-label="清除文件" :disabled="busy || unknown" @click="selectFile(null)">
          <X :size="16" aria-hidden="true" />
        </UiButton>
      </div>
      <small>当前文件上限 {{ maxGB }} GB</small>
      <label>模型名称
        <input v-model.trim="name" :disabled="busy || unknown" maxlength="64" placeholder="例如 office-14b" autocomplete="off" />
      </label>
      <small>可用小写字母、数字、短横线和下划线，最多 64 位。不会覆盖同名模型。</small>
      <div v-if="busy" role="status">
        {{ unknown ? '正在核对模型列表…' : progress === 100 ? '正在校验并导入，请勿关闭页面…' : '正在上传 ' + progress + '%' }}
        <progress v-if="!unknown" :value="progress" max="100" aria-label="上传进度" />
      </div>
    </div>
    <template #footer>
      <div v-if="error || problem" class="import-error" role="alert">{{ error || problem }}</div>
      <UiButton v-if="busy && !unknown && progress < 100" @click="controller?.abort()">取消上传</UiButton>
      <UiButton v-else :disabled="busy" @click="back">返回管理</UiButton>
      <UiButton variant="primary" :loading="busy" :disabled="!file || !name || !!problem" @click="submit">
        {{ busy ? '处理中' : unknown ? '核对结果' : '开始导入' }}
      </UiButton>
    </template>
  </UiDialog>
</template>

<style scoped>
.import-form { display: grid; gap: 12px; grid-template-columns: minmax(0, 1fr); padding: 4px; overflow-wrap: anywhere; }
.hint { margin: 0; padding: 12px; border-radius: 8px; background: var(--bg-panel-2); }
.file-row { display: flex; align-items: center; gap: 8px; }
.file-row span { min-width: 0; flex: 1; }
@media (max-width: 460px) {
  .file-row { display: grid; grid-template-columns: 1fr auto; }
  .file-row span { grid-row: 2; grid-column: 1 / -1; }
}
small { display: block; color: var(--text-2); }
label { display: grid; gap: 8px; font-weight: 600; }
label input { min-width: 0; font: inherit; font-weight: 400; border: 1px solid var(--line-strong); border-radius: 8px; color: var(--text-1); background: var(--surface-1); padding: 10px; }
progress { display: block; width: 100%; accent-color: var(--blue); }
.import-error { flex-basis: 100%; overflow-wrap: anywhere; color: var(--red); }
</style>
