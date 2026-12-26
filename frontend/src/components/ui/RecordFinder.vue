<script setup>
import { computed, ref, watch } from 'vue'
import UiSearchSuggestions from './UiSearchSuggestions.vue'

const props = defineProps({
  items: { type: Array, required: true },
  describe: { type: Function, required: true },
  label: { type: String, required: true },
  placeholder: { type: String, required: true },
  pageSize: { type: Number, default: 10 },
  chronological: Boolean,
  state: Object,
  groupLabel: { type: String, default: '分类' },
  enabled: { type: Boolean, default: true },
})
const emit = defineEmits(['update:state'])
// Restore only when returning to a list whose parent retained its filter.
const query = ref(props.state?.query ?? '')
const group = ref(props.state?.group ?? '')
const exact = ref(props.state?.exact ?? null)
const reverse = ref(props.state?.reverse ?? false)
const page = ref(props.state?.page ?? 1)
const bar = ref(null)
const entries = computed(() => props.items.map(row => ({ row, ...props.describe(row) })))
const groups = computed(() => [...new Set(entries.value.map(x => x.category).filter(Boolean))])
const matches = computed(() => {
  const words = query.value.toLowerCase().trim().split(/\s+/)
  const hits = entries.value.filter(x => {
    if (group.value && group.value !== x.category) return false
    const text = [x.label, x.category, x.detail, x.keywords].join(' ').toLowerCase()
    return words.every(word => text.includes(word))
  })
  return reverse.value ? hits.reverse() : hits
})
const results = computed(() => exact.value === null ? matches.value :
  matches.value.filter(x => x.id === exact.value))
const pages = computed(() => Math.max(1, Math.ceil(results.value.length / props.pageSize)))
const rows = computed(() => results.value.slice((page.value - 1) * props.pageSize, page.value * props.pageSize).map(x => x.row))
watch([query, group, reverse, exact], () => { page.value = 1 })
watch(pages, n => { page.value = Math.min(n, page.value) }, { immediate: true })
if (props.state) {
  watch([query, group, exact, reverse, page], ([query, group, exact, reverse, page]) => {
    emit('update:state', { query, group, exact, reverse, page })
  }, { flush: 'post' })
}
function pick(item) {
  query.value = item.label
  exact.value = item.id
}
function clear() {
  query.value = ''
  group.value = ''
  exact.value = null
  reverse.value = false
}
function move(delta) {
  page.value += delta
  bar.value?.scrollIntoView({ block: 'start' })
}
</script>

<template>
  <div v-if="enabled && (items.length > 1 || query || group || reverse)" ref="bar" class="finder" role="search" :aria-label="label">
    <UiSearchSuggestions :model-value="query" :label="label" :placeholder="placeholder"
      :items="matches.slice(0, 5)" :more-available="matches.length > 5"
      @update:model-value="query = $event; exact = null" @select="pick" @submit="exact = null" />
    <select v-if="groups.length > 1 || group" v-model="group" :aria-label="label + groupLabel" @change="exact = null">
      <option value="">全部{{ groupLabel }}</option>
      <option v-for="name in groups" :key="name">{{ name }}</option>
    </select>
    <button v-if="chronological" type="button" @click="reverse = !reverse">{{ reverse ? '最早在前 ↑' : '最新在前 ↓' }}</button>
    <span role="status">{{ results.length ? results.length + ' 条' : '没有匹配的记录' }}</span>
    <button v-if="query || group || reverse" type="button" @click="clear">清空筛选</button>
  </div>
  <slot :rows="enabled ? rows : items" />
  <nav v-if="enabled && pages > 1" class="finder-pages" :aria-label="label + '翻页'">
    <button type="button" :disabled="page === 1" @click="move(-1)">上一页</button>
    <span>第 {{ page }} / {{ pages }} 页</span>
    <button type="button" :disabled="page === pages" @click="move(1)">下一页</button>
  </nav>
</template>

<style scoped>
.finder, .finder-pages { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; font-size: 14px; color: var(--muted); margin: 12px 0; scroll-margin: 80px; }
.finder :deep(.search-suggestions) { flex: 1 1 240px; }
.finder select, .finder button, .finder-pages button { background: var(--surface-1); border: 1px solid var(--line-strong); color: var(--ink); font: inherit; padding: 6px 10px; border-radius: 9px; min-height: 42px; cursor: pointer; }
.finder button:last-child { color: var(--accent); }
.finder-pages { justify-content: center; }
.finder-pages button:disabled { opacity: .5; cursor: default; }
@media (max-width: 650px) {
  .finder :deep(.search-suggestions) { flex-basis: 100%; }
  .finder select, .finder button { flex: 1 0 auto; }
}
</style>
