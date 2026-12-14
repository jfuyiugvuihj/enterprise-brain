<script setup>
import { computed, ref, shallowRef, watch } from 'vue'
import { usePageReturn } from '../composables/usePageReturn'
import { projectGraphVersionLabel } from '../lib/project-graph'
import { http } from '../lib/http'
import { rowScopeVisibleNote, tableCellLabel } from './DocumentPreviewModal.vue'
import { UiErrorState, UiLoadingState } from './ui'

const props = defineProps({
  filename: { type: String, required: true },
  version: { type: String, required: true },
})

const preview = shallowRef(null)
const failure = shallowRef('')
const retry = ref(0)
usePageReturn(() => { retry.value++ })
const visibleNote = computed(() => rowScopeVisibleNote(preview.value?.row_scope))
const emptyMessage = computed(() => preview.value?.row_scope?.message || '此版本没有可预览的数据行。')
const currentFile = computed(() => ({ path: '/data', query: props.filename ? { filename: props.filename } : {} }))

function previewFailure(error) {
  switch (error?.response?.data?.detail) {
    case 'dataset_version_bytes_unavailable':
      return '此版本的原始文件暂不可读取。'
    case 'dataset_version_mapping_unavailable':
      return '暂时无法核对该版本与当前版本的部门范围。请联系管理员。'
    case 'dataset_version_changed':
      return '加载期间文件或部门范围发生变化。请重新加载。'
    default:
      return [403, 404].includes(error?.response?.status)
        ? '此版本不存在或当前账号无法查看。'
        : '加载数据版本失败，请重新加载。'
  }
}

watch([() => props.filename, () => props.version, retry], async ([filename, version], _, onCleanup) => {
  preview.value = null
  failure.value = ''
  if (!filename || !version) {
    failure.value = '此链接缺少文件名或版本编号。'
    return
  }
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  try {
    const { data } = await http.get(`/data-files/${encodeURIComponent(filename)}/preview`, {
      params: { version_id: version },
      signal: controller.signal,
    })
    if (controller.signal.aborted) return
    if (data?.filename !== filename || data.version_id !== version
        || !Array.isArray(data.columns) || !Array.isArray(data.rows)) {
      failure.value = '服务返回的内容与链接指定的版本不一致。'
      return
    }
    preview.value = data
  } catch (error) {
    if (!controller.signal.aborted) failure.value = previewFailure(error)
  }
}, { immediate: true })
</script>

<template>
  <section class="dataset-evidence" aria-labelledby="dataset-evidence-title">
    <header class="dataset-evidence__header">
      <div>
        <h2 id="dataset-evidence-title">{{ filename || '数据版本' }}</h2>
        <p v-if="version">{{ projectGraphVersionLabel({ kind: 'dataset', version }) }}</p>
      </div>
      <RouterLink :to="currentFile">{{ filename ? '查看当前文件' : '返回数据列表' }}</RouterLink>
    </header>
    <UiErrorState
      v-if="failure"
      title="此数据版本无法预览"
      :description="failure"
      :retryable="Boolean(filename && version)"
      @retry="retry += 1"
    />
    <UiLoadingState v-else-if="!preview" label="正在读取指定的数据版本" />
    <template v-else>
      <p v-if="preview.rows.length" role="status">
        {{ visibleNote ? `${visibleNote} · ` : '' }}预览 {{ preview.rows.length }} 行
        <span v-if="preview.truncated"> · 仅显示前 100 行</span>
      </p>
      <p v-if="preview.merge_notice" role="status">{{ preview.merge_notice }}</p>
      <p v-if="!preview.rows.length" role="status">{{ emptyMessage }}</p>
      <div v-else class="dataset-evidence__table" role="region" aria-label="数据版本预览" tabindex="0">
        <table>
          <thead>
            <tr><th v-for="column in preview.columns" :key="column" scope="col">{{ column }}</th></tr>
          </thead>
          <tbody>
            <tr v-for="(row, index) in preview.rows" :key="index">
              <td v-for="column in preview.columns" :key="column">{{ tableCellLabel(row[column]) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>
  </section>
</template>

<style scoped>
.dataset-evidence {
  min-width: 0;
  padding: clamp(16px, 4vw, 32px);
  background: var(--surface-1);
  border: 1px solid var(--line);
  border-radius: 12px;
}

.dataset-evidence__header {
  display: flex;
  align-items: start;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px;
  margin-bottom: 20px;
}

h2, p {
  overflow-wrap: anywhere;
}

.dataset-evidence__table {
  max-width: 100%;
  max-height: 60vh;
  overflow: auto;
}

table {
  width: 100%;
  border-collapse: collapse;
}

th, td {
  text-align: start;
  min-width: 8rem;
  padding: 10px 12px;
  border-bottom: 1px solid var(--line);
}

th {
  position: sticky;
  top: 0;
  background: var(--surface-2);
}
</style>
