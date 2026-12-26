<script setup>
import { defineAsyncComponent, onMounted, onScopeDispose, ref, shallowRef } from 'vue'
import { downloadArtifactFile, fetchArtifactBlob } from '../lib/artifacts'
import { errorDetail } from '../lib/http'
import { UiButton } from './ui'

const PdfPages = defineAsyncComponent(() => import('./PdfPages.vue'))
const props = defineProps({ artifactId: { type: String, required: true } })
const emit = defineEmits(['close'])
const dialog = ref(null)
const file = shallowRef(null)
const previewError = shallowRef('')
const downloadError = shallowRef('')
const downloading = shallowRef(false)
const controller = new AbortController()

async function openReport() {
  dialog.value.showModal()
  try {
    const opened = await fetchArtifactBlob(`/api/v1/artifacts/${props.artifactId}/content`, { signal: controller.signal })
    if (controller.signal.aborted) opened.revoke()
    else file.value = opened
  } catch (error) {
    if (!controller.signal.aborted) previewError.value = errorDetail(error, '打不开这份报告，请稍后重试。')
  }
}

async function download() {
  if (downloading.value) return
  downloading.value = true
  downloadError.value = ''
  try {
    await downloadArtifactFile(props.artifactId, { signal: controller.signal })
  } catch (error) {
    if (!controller.signal.aborted) downloadError.value = errorDetail(error, '下载失败，请重试。')
  } finally {
    downloading.value = false
  }
}

onMounted(openReport)
onScopeDispose(() => {
  controller.abort()
  file.value?.revoke()
})
</script>

<template>
  <Teleport to="body">
    <dialog ref="dialog" class="report-dialog" aria-labelledby="report-preview-title"
            data-testid="chat-report-preview" @close="emit('close')">
      <header class="report-dialog__header">
        <h2 id="report-preview-title" :title="file?.filename">{{ file?.filename || '报告预览' }}</h2>
        <UiButton v-if="file" variant="primary" size="sm" :loading="downloading" @click="download">下载</UiButton>
        <form method="dialog">
          <UiButton variant="ghost" size="sm" type="submit">关闭</UiButton>
        </form>
      </header>
      <p v-if="previewError || downloadError" class="report-dialog__notice" role="alert">{{ previewError || downloadError }}</p>
      <p v-else-if="!file" class="report-dialog__notice" role="status">正在打开报告…</p>
      <PdfPages v-if="file" :src="file.objectUrl" :artifact-id="artifactId" />
    </dialog>
  </Teleport>
</template>

<style scoped>
.report-dialog {
  display: flex;
  flex-direction: column;
  box-sizing: border-box;
  width: min(900px, calc(100% - 24px));
  max-width: none;
  height: calc(100vh - 24px);
  height: calc(100dvh - 24px);
  max-height: none;
  margin: auto;
  border: 1px solid var(--border-1);
  border-radius: 10px;
  padding: 0;
  overflow: hidden;
  background: var(--surface-1);
  color: var(--text);
}
.report-dialog:not([open]) { display: none; }
.report-dialog::backdrop { background: var(--overlay-scrim); }
.report-dialog__header { display: flex; align-items: center; gap: 8px; padding: 8px 12px; border-bottom: 1px solid var(--border-1); }
.report-dialog__header h2 { flex: 1; min-width: 0; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; font-size: 16px; margin: 0; }
.report-dialog__header .ui-button { min-height: 44px; }
.report-dialog__notice { margin: 10px 12px; padding: 10px 12px; font-size: 14px; line-height: 1.55; border-radius: 8px; background: var(--surface-2); }
.report-dialog__notice[role="alert"] { color: var(--danger); background: color-mix(in srgb,var(--danger) 6%,var(--surface-1)); }
.report-dialog__header form { margin: 0; }
@media (max-width: 600px) {
  .report-dialog__header { gap: 5px; }
  .report-dialog__header .ui-button { min-width: 50px; }
}
.report-dialog :deep(.pdf-pages) { flex: 1; min-height: 0; }
</style>
