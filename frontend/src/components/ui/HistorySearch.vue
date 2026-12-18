<script setup>
import { ref, watch } from 'vue'
import UiSearchSuggestions from './UiSearchSuggestions.vue'
const props = defineProps({
  label: { type: String, required: true },
  placeholder: { type: String, required: true },
  suggest: { type: Function, required: true },
  context: { type: String, default: '' },
  pending: Boolean,
  applied: String,
})
const query = defineModel({ type: String, default: '' })
const emit = defineEmits(['search', 'select'])
const items = ref([])
const status = ref('')
const more = ref(false)
const input = ref(null)
const opened = ref(false)
watch([query, () => props.context, opened], ([value], _, cleanup) => {
  items.value = []
  more.value = false
  status.value = ''
  if (!opened.value || !value.trim()) return
  status.value = '正在查找…'
  const controller = new AbortController()
  const timer = setTimeout(async () => {
    try {
      const hits = await props.suggest(value.trim(), controller.signal)
      if (controller.signal.aborted) return
      items.value = hits.slice(0, 5)
      more.value = hits.length > 5
      status.value = ''
    } catch {
      if (!controller.signal.aborted) status.value = '建议暂时无法读取，请点击搜索。'
    }
  }, 270)
  cleanup(() => { clearTimeout(timer); controller.abort() })
}, { immediate: true })
function search(value) {
  if (props.pending) return
  input.value?.close()
  const term = value.trim()
  query.value = term
  emit('search', term)
}
</script>
<template>
  <div class="history-search" role="search" :aria-label="label">
    <UiSearchSuggestions ref="input" v-model="query" :label="label" :placeholder="placeholder" :maxlength="160"
      :disabled="pending" :status="status" :items="items" :more-available="more" empty-hint="没有匹配的记录，请换个关键词。"
      @toggle="opened = $event" @submit="search(query)" @select="emit('select', $event)">
      <button type="button" :disabled="pending" @click="search(query)">搜索</button>
      <button v-if="query || applied" type="button" :disabled="pending" @click="search('')">清空</button>
    </UiSearchSuggestions>
  </div>
</template>
<style scoped>
.history-search { min-width: 0; width: 100%; margin: 8px 0; }
.history-search button { color: var(--accent); border: 1px solid var(--line-strong); border-radius: 10px; background: var(--surface-1); padding: 0 12px; font: inherit; font-size: 14px; white-space: nowrap; min-height: 44px; }
.history-search button:first-of-type { background: #2059da; color: white; border-color: transparent; }
.history-search button:disabled { opacity: .6; }
@media (max-width: 520px) {
  .history-search button { padding: 0 9px; }
  .history-search :deep(.search-suggestions-field) { gap: 5px; }
}
</style>
