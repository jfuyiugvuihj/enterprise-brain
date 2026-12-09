<script setup>
import { Search } from 'lucide-vue-next'
import { UiButton, UiLoadingState, UiEmptyState, UiErrorState } from '../ui'
import { projectGraphKinds, projectGraphNodeLabel } from '../../lib/project-graph'

defineProps({
  matches: { type: Array, required: true },
  busy: Boolean,
  failed: Boolean,
  hasMore: Boolean,
  pinned: String,
})
defineEmits(['search', 'more', 'pin'])
const query = defineModel('query', { type: String, required: true })
const kind = defineModel('kind', { type: String, required: true })
</script>

<template>
  <section class="project-search" aria-label="选择关系起点">
    <form class="search-form" @submit.prevent="$emit('search')">
      <label>搜索对象
        <input v-model="query" type="search" autocomplete="off" placeholder="名称或编号">
      </label>
      <label>对象类型
        <select v-model="kind" aria-label="对象类型">
          <option value="">全部对象</option>
          <option v-for="(label, key) in projectGraphKinds" :key="key" :value="key">{{ label }}</option>
        </select>
      </label>
      <UiButton type="submit" variant="primary" label="搜索"><template #icon><Search :size="16" /></template></UiButton>
    </form>
    <UiLoadingState v-if="busy && !matches.length" label="正在搜索…" dense />
    <UiErrorState v-else-if="failed && !matches.length" title="对象搜索失败" dense @retry="$emit('search')" />
    <UiEmptyState v-else-if="!matches.length" title="未找到符合条件的对象" dense />
    <template v-else>
      <ul class="search-results" aria-label="搜索结果">
        <li v-for="node in matches" :key="node.key">
          <button type="button" :aria-label="projectGraphNodeLabel(node)" :aria-pressed="pinned === node.key" @click="$emit('pin', node)">
            <strong>{{ node.label }}</strong>
            <span>{{ projectGraphKinds[node.kind] }}<template v-if="node.version"> · 版本 {{ node.version }}</template></span>
          </button>
        </li>
      </ul>
      <p v-if="failed" role="status">更多结果读取失败，请重试。</p>
      <UiButton v-if="hasMore" variant="ghost" label="更多搜索结果" :loading="busy" @click="$emit('more')" />
    </template>
  </section>
</template>

<style scoped>
.project-search { display: grid; align-content: start; gap: 12px; min-width: 0; }
.search-form, .search-form label { display: grid; gap: 6px; min-width: 0; }
.search-form { gap: 10px; }
.search-form label { color: var(--legacy-ink-soft); font-size: 13px; font-weight: 650; }
.search-form input, .search-form select {
  min-width: 0; width: 100%; min-height: 36px; padding: 6px 9px;
  font: inherit; color: var(--legacy-ink-strong); background: var(--legacy-paper);
  border: 1px solid var(--legacy-fill-cool); border-radius: 8px;
}
.search-results { display: grid; gap: 6px; max-height: 24rem; overflow: auto; padding: 0 3px 3px; margin: 0; list-style: none; }
.search-results button {
  display: grid; width: 100%; gap: 3px; padding: 8px 10px; text-align: left;
  overflow-wrap: anywhere; cursor: pointer; color: var(--legacy-ink-strong); background: var(--legacy-paper);
  border: 1px solid var(--legacy-fill-cool); border-radius: 8px;
}
.search-results button[aria-pressed="true"] { background: var(--legacy-emerald-pale); border-color: var(--legacy-ink-soft); }
.search-results span { color: var(--legacy-ink-soft); font-size: 12px; }
@media (max-width: 800px) {
  .search-form { grid-template-columns: minmax(0, 1fr) minmax(0, 0.75fr) auto; align-items: end; }
  .search-results { grid-template-columns: repeat(auto-fit, minmax(min(140px, 100%), 1fr)); max-height: 9rem; }
}
@media (max-width: 389px) {
  .search-form { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); }
  .search-form :global(.ui-button) { grid-column: 1 / -1; }
}
</style>
