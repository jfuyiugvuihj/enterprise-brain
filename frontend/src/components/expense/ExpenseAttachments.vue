<script setup>
import { computed, onActivated, onBeforeUnmount, onDeactivated, ref, watch } from 'vue'
import { FileText, Image } from 'lucide-vue-next'
import PdfPages from '../PdfPages.vue'
import { http } from '../../lib/http'
import { UiButton, UiDialog } from '../ui'
import { formatBytes } from '../ui/upload-rules'

const props = defineProps({ requestId: { type: String, required: true } })
const endpoint = computed(() => '/expense-workflows/requests/' + encodeURIComponent(props.requestId) + '/attachments')
const files = ref([])
const loading = ref(false)
const error = ref('')
const count = computed(() => loading.value || error.value ? null : files.value.length)
defineExpose({ count, error })
const current = ref(null)
const preview = ref('')
const visible = ref(false)
const previewError = ref('')
let listController
let fileController
let inactive = false

function clearPreview() {
  fileController?.abort()
  if (preview.value) URL.revokeObjectURL(preview.value)
  preview.value = ''
  current.value = null
  visible.value = false
  previewError.value = ''
}
function reset() {
  listController?.abort()
  files.value = []
  error.value = ''
  clearPreview()
}
async function load() {
  reset()
  if (inactive || !props.requestId) return
  const controller = listController = new AbortController()
  loading.value = true
  try {
    const { data } = await http.get(endpoint.value, { signal: controller.signal })
    if (!Array.isArray(data)) throw new Error()
    if (!controller.signal.aborted) files.value = data
  } catch (e) {
    if (!controller.signal.aborted) error.value = [403, 404].includes(e.response?.status)
      ? '当前无法查看这张单据的材料，请核对审批进度和权限。' : '暂时无法读取材料，请重试。'
  } finally {
    if (!controller.signal.aborted) loading.value = false
  }
}
async function open(file) {
  clearPreview()
  current.value = file
  visible.value = true
  const controller = fileController = new AbortController()
  try {
    const { data } = await http.get(endpoint.value + '/' + encodeURIComponent(file.id), {
      signal: controller.signal, responseType: 'blob',
    })
    if (data.type !== file.mime || data.size !== file.size) throw new Error()
    if (!controller.signal.aborted) preview.value = URL.createObjectURL(data)
  } catch (e) {
    if (!controller.signal.aborted) previewError.value = [403, 404].includes(e.response?.status)
      ? '审批进度或权限已变化，当前无法查看这份材料。' : '文件读取失败，请关闭后重新打开。'
  }
}
watch(endpoint, load, { immediate: true, flush: 'sync' })
onBeforeUnmount(reset)
onDeactivated(() => { inactive = true; reset() })
onActivated(() => { if (inactive) { inactive = false; void load() } })
</script>

<template>
  <section class="receipts" data-testid="expense-attachments">
    <h4>票据和费用明细</h4>
    <small v-if="loading" role="status">正在读取材料…</small>
    <div v-else-if="error" role="alert">{{ error }} <UiButton label="重新读取" size="sm" variant="ghost" @click="load" /></div>
    <small v-else-if="!files.length">申请人未附材料</small>
    <div v-for="file in files" :key="file.id" class="receipts__item">
      <component :is="file.mime === 'application/pdf' ? FileText : Image" :size="19" aria-hidden="true" />
      <span>{{ file.filename }} <small>{{ formatBytes(file.size) }}</small></span>
      <UiButton variant="secondary" size="sm" label="查看原件" :aria-label="'查看原件 ' + file.filename" @click="open(file)" />
    </div>
    <UiDialog :model-value="visible" size="lg" :title="current?.filename" @update:model-value="clearPreview">
      <p v-if="previewError" role="alert">{{ previewError }}</p>
      <p v-else-if="!preview" role="status">正在读取原件…</p>
      <PdfPages v-else-if="current.mime === 'application/pdf'" :src="preview" :aria-label="current.filename" class="receipts__pdf" />
      <img v-else :alt="current.filename" :src="preview" class="receipts__photo" />
      <template #footer>
        <a v-if="preview" :href="preview" :download="current.filename">下载原件</a>
        <UiButton label="关闭预览" @click="clearPreview" />
      </template>
    </UiDialog>
  </section>
</template>

<style scoped>
.receipts { display: grid; gap: 10px; min-width: 0; }
.receipts__item { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; align-items: center; gap: 10px; padding: 10px 12px; background: var(--surface-2); border-radius: var(--r-sm); overflow-wrap: anywhere; }
.receipts__item small { display: block; }
.receipts__pdf { height: 60dvh; }
.receipts__photo { display: block; max-width: 100%; max-height: 60dvh; margin: auto; object-fit: contain; }
@media (max-width: 600px) {
  .receipts__item { gap: 8px; padding: 6px 0; }
  .receipts__item :deep(button) { min-height: 44px; }
}
</style>
