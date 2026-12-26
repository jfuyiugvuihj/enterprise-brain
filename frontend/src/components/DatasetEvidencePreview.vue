<script setup>
import { UiButton } from './ui'
import { computed, ref, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'
import { usePageReturn } from '../composables/usePageReturn'
import { useVisibleAccessReview } from '../composables/useVisibleAccessReview'
import { projectGraphVersionLabel } from '../lib/project-graph'
import { http } from '../lib/http'
import { rowScopeVisibleNote, tableCellLabel } from './DocumentPreviewModal.vue'
import { UiErrorState, UiLoadingState } from './ui'

const router = useRouter()
const fromGraph = computed(() => {
  const back = router?.options?.history?.state?.back
  return Boolean(back && router.resolve(back).name === 'project-graph')
})
const props = defineProps({
  filename: { type: String, required: true },
  version: { type: String, required: true },
})

const preview = shallowRef(null)
const failure = shallowRef('')
const retry = ref(0)
const background = ref(0)
let checking = false
useVisibleAccessReview(() => preview.value && !checking, () => { background.value++ })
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

watch([() => props.filename, () => props.version, retry, background], async ([filename, version, attempt, tick], old, onCleanup) => {
  const quiet = old && filename === old[0] && version === old[1] && attempt === old[2] && tick !== old[3]
  if (!quiet) preview.value = null
  failure.value = ''
  if (!filename || !version) {
    failure.value = '此链接缺少文件名或版本编号。'
    return
  }
  checking = true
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
      preview.value = null
      failure.value = '服务返回的内容与链接指定的版本不一致。'
      return
    }
    preview.value = data
  } catch (error) {
    if (!controller.signal.aborted) {
      preview.value = null
      failure.value = previewFailure(error)
    }
  } finally {
    if (!controller.signal.aborted) checking = false
  }
}, { immediate: true })
</script>

<template>
  <section class="dataset-evidence" aria-labelledby="dataset-evidence-title">
    <UiButton custom-layout v-if="fromGraph" class="back-to-graph" type="button" @click="router.back()">← 返回关系探索</UiButton>
    <header class="dataset-evidence__header">
      <div>
        <h2 id="dataset-evidence-title">{{ preview ? filename : '数据版本' }}</h2>
        <p v-if="version && preview">{{ projectGraphVersionLabel({ kind: 'dataset', version }) }}</p>
      </div>
      <RouterLink :to="preview ? currentFile : { name: 'feed', query: { tab: 'data' } }">{{ preview ? '查看当前文件' : '返回数据列表' }}</RouterLink>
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
              <td v-for="column in preview.columns" :key="column" :data-label="column">{{ tableCellLabel(row[column]) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>
  </section>
</template>

<style scoped>
.back-to-graph { background:none; color:var(--accent); border:0; padding:0 4px; min-height:44px; font-weight:600; cursor:pointer }
.dataset-evidence__header h2 { margin:4px 0; font-size:clamp(18px, 3vw, 22px) }
.dataset-evidence__header p { margin:0 }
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
@media (max-width:600px) {
  .dataset-evidence__table { max-height:none; overflow:visible; }
  table,tbody,tr { display:block; }
  thead { position:absolute; width:1px; height:1px; clip-path:inset(50%); overflow:hidden; }
  tr { padding:8px 10px; border:1px solid var(--line); border-radius:12px; margin:0 0 12px; }
  td { display:grid; grid-template-columns:minmax(6em,42%) minmax(0,1fr); gap:8px; min-width:0; padding:8px 0; overflow-wrap:anywhere; }
  td:last-child { border-bottom:0; }
  td::before { content:attr(data-label); color:var(--text-2); }
}
</style>
