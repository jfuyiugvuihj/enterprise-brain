<script setup>
import { computed, ref, watch } from 'vue'
import { http } from '../lib/http'
import { UiButton, UiDialog } from './ui'

const props = defineProps({
  kind: String, tables: Array, tablesState: String, current: String, documents: Array,
})
const emit = defineEmits(['close', 'reload', 'selectTable', 'selectDocuments'])
const tableMode = computed(() => props.kind === 'table')
const search = ref('')
const table = ref('')
const documents = ref([])
const catalog = ref([])
const status = ref('idle')
const phase = computed(() => tableMode.value ? props.tablesState : status.value)
const names = computed(() => (tableMode.value ? props.tables : catalog.value)
  .filter(name => name.toLowerCase().includes(search.value.trim().toLowerCase())))
const canConfirm = computed(() => phase.value === 'ready' && (tableMode.value
  ? Boolean(table.value) && props.tables.includes(table.value)
  : documents.value.length > 0 && documents.value.every(name => catalog.value.includes(name))))
const unavailable = computed(() => tableMode.value
  ? props.current && !props.tables.includes(props.current)
  : props.documents.some(name => !catalog.value.includes(name)))
let revision = 0

async function load() {
  if (tableMode.value) return emit('reload')
  const id = ++revision
  status.value = 'loading'
  try {
    const { data } = await http.get('/documents/catalog')
    if (id !== revision) return
    catalog.value = data.documents.filter(row => row.index_status === 'indexed' && row.filename).map(row => row.filename)
    documents.value = documents.value.filter(name => catalog.value.includes(name))
    status.value = 'ready'
  } catch {
    if (id === revision) status.value = 'failed'
  }
}

watch(() => props.kind, kind => {
  revision++
  if (!kind) return
  search.value = ''
  table.value = props.current
  documents.value = [...props.documents]
  load()
})

function confirmSelection(clear = false) {
  if (!clear && !canConfirm.value) return
  if (tableMode.value) emit('selectTable', clear ? '' : table.value)
  else emit('selectDocuments', clear ? [] : documents.value)
  emit('close')
}
</script>

<template>
  <UiDialog :model-value="Boolean(kind)" :title="tableMode ? '选择分析数据' : '选择参考文档'"
    :description="tableMode ? '选择本次分析要使用的一份数据表。' : '可选择多份文档。这里只显示已可用于问答的文档。'" @close="emit('close')">
    <p v-if="phase === 'loading'" role="status">正在读取文件…</p>
    <div v-else-if="phase === 'failed'" role="alert">
      暂时无法读取文件。<UiButton label="重试" @click="load" />
    </div>
    <template v-else>
      <p v-if="unavailable" role="status">之前选择的部分文件已不可用。请重新选择，或清空原选择。</p>
      <input v-model="search" class="file-search" type="search" aria-label="搜索文件" placeholder="搜索文件名" />
      <p v-if="!names.length">{{ search ? '没有匹配的文件，请换个词试试。' : '暂无可选文件，请先到资料中心添加或查看处理进度。' }}</p>
      <label v-for="name in names" :key="name" class="file-option">
        <input v-if="tableMode" v-model="table" type="radio" name="analysis-data-file" :value="name" />
        <input v-else v-model="documents" type="checkbox" :value="name" />
        <span>{{ name }}</span>
      </label>
    </template>
    <template #footer>
      <UiButton variant="ghost" label="取消" @click="emit('close')" />
      <UiButton v-if="tableMode ? current : documents?.length || props.documents.length" variant="ghost" label="清空选择" @click="confirmSelection(true)" />
      <UiButton variant="primary" :disabled="!canConfirm" label="确认选择" @click="confirmSelection()" />
    </template>
  </UiDialog>
</template>

<style scoped>
.file-search { width: 100%; color: inherit; background: var(--surface-1); border: 1px solid var(--border-2); border-radius: 8px; font: inherit; padding: 10px 12px; box-sizing: border-box; margin-bottom: 8px; }
.file-option { display: flex; align-items: center; gap: 12px; overflow-wrap: anywhere; min-height: 44px; border-bottom: 1px solid var(--border-1); cursor: pointer; }
.file-option input { accent-color: var(--accent); width: 18px; height: 18px; flex-shrink: 0; }
</style>
