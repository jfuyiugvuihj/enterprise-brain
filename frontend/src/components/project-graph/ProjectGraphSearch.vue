<script setup>
import { nextTick, useTemplateRef } from 'vue'
import UiSearchSuggestions from '../ui/UiSearchSuggestions.vue'
import { http } from '../../lib/http'
import { sortSuggestions, useSearchSuggestions } from '../../composables/useSearchSuggestions'
import { UiButton, UiLoadingState, UiEmptyState, UiErrorState } from '../ui'
import { projectGraphKinds, projectGraphNodeLabel, projectGraphVersionLabel } from '../../lib/project-graph'

defineProps({
  matches: { type: Array, required: true },
  busy: Boolean, failed: Boolean, hasMore: Boolean, open: Boolean, canReturn: Boolean,
  submitted: Object, pinned: String,
})
const emit = defineEmits(['search', 'retry', 'more', 'pin', 'return', 'pick'])
const query = defineModel('query', { type: String, required: true })
const kind = defineModel('kind', { type: String, required: true })
const input = useTemplateRef('input')
const { active, items, status, more } = useSearchSuggestions(query, [kind], async (q, signal) => {
  const { data } = await http.get('/project-graph/nodes', {
    params: { q, kind: kind.value, limit: 20, offset: 0 }, signal, timeout: 12000,
  })
  const rows = data.nodes.map(node => ({
    category: projectGraphKinds[node.kind] || '资料',
    label: node.label, detail: node.version ? projectGraphVersionLabel(node) : '',
    alias: node.matched_by_alias, node,
  }))
  return { items: sortSuggestions(rows, q), more: data.next_offset != null || rows.length > 5 }
})

async function focusSearch() {
  await nextTick()
  input.value?.focus()
  input.value?.select()
  input.value?.close()
}

defineExpose({ focusSearch, closeSuggestions: () => input.value?.close() })
</script>

<template>
  <section class="project-search" aria-label="查找资料或业务记录" @keydown.esc="open && $emit('return')">
    <form class="search-form" @submit.prevent="$emit('search')">
      <UiSearchSuggestions ref="input" v-model="query" :maxlength="160" label="搜索名称或编号"
        placeholder="搜索名称或编号" :items="items" :status="status" :more-available="more"
        @toggle="active = $event" @submit="emit('search')" @select="emit('pick', $event.node)" />
      <select v-model="kind" aria-label="按类型查找">
        <option value="">全部类型</option>
        <option v-for="(label, key) in projectGraphKinds" :key="key" :value="key">{{ label }}</option>
      </select>
      <UiButton type="submit" variant="primary" :label="busy && !matches.length ? '搜索中…' : '搜索'" :aria-busy="busy && !matches.length" />
    </form>

    <section v-if="open && !active" class="search-popover" aria-label="本次搜索">
      <div class="search-popover-head">
        <strong v-if="submitted">{{ submitted.q ? '“' + submitted.q + '”的搜索结果' : '可查看的资料和记录' }}<small v-if="submitted.kind"> · {{ projectGraphKinds[submitted.kind] }}</small></strong>
        <strong v-else>输入名称或编号</strong>
        <UiButton v-if="canReturn" variant="ghost" size="sm" label="返回原来的关系" @click="$emit('return')" />
        <UiButton v-else variant="ghost" size="sm" label="返回关系首页" @click="$emit('return')" />
      </div>
      <p v-if="!submitted" class="result-status">搜到后选一项，就能查看它的来源和使用方。</p>
      <UiLoadingState v-else-if="busy && !matches.length" label="正在搜索…" dense />
      <UiErrorState v-else-if="failed && !matches.length" title="搜索失败"
        description="可以重试这次搜索，也可以换个关键词再搜。" dense @retry="$emit('retry')" />
      <div v-else-if="!matches.length" class="search-empty">
        <UiEmptyState title="没找到匹配结果" description="可以换个名称或编号。这里查名称、编号和计算规则的常用说法。" dense />
        <UiButton v-if="submitted.kind" label="在全部类型搜索" variant="secondary" size="sm"
          @click="query = submitted.q; kind = ''; $emit('search')" />
        <RouterLink class="check-documents" :to="{ name: 'feed', query: { tab: 'docs' } }">去资料中心</RouterLink>
      </div>
      <template v-else>
        <p class="result-status" role="status">{{ '已找到 ' + matches.length + (hasMore ? ' 项，可加载更多。' : ' 项。') }} 选一项查看关系。</p>
        <ul class="search-results" aria-label="搜索结果">
          <li v-for="node in matches" :key="node.key">
            <UiButton custom-layout type="button" :aria-label="projectGraphNodeLabel(node)" :aria-pressed="pinned === node.key" @click="$emit('pin', node)">
              <span><strong>{{ node.label }}</strong><small v-if="node.version">{{ projectGraphVersionLabel(node) }}</small></span>
              <span class="result-type">{{ node.matched_by_alias ? '相关规则' : projectGraphKinds[node.kind] }}</span>
            </UiButton>
          </li>
        </ul>
        <p v-if="failed" role="alert">更多结果加载失败，已显示的结果仍可打开。</p>
        <UiButton v-if="hasMore" variant="ghost" :label="failed ? '重试加载更多结果' : '更多搜索结果'" :loading="busy" @click="$emit('more')" />
      </template>
    </section>
  </section>
</template>

<style scoped>
.project-search { display: grid; align-content: start; gap: 8px; min-width: 0; }
.search-form { display: grid; grid-template-columns: minmax(0, 1fr) minmax(7rem, auto) auto; align-items: start; gap: 8px; }
.search-form :deep(button[type="submit"]) { min-height: 44px; }
.search-form select {
  min-width: 0; min-height: 44px; background: var(--graph-surface); border: 1px solid var(--graph-border); border-radius: 8px;
}
.search-form select { max-width: 12rem; padding: 0 8px; color: var(--graph-ink); font: inherit; }
.search-popover { min-width: 0; padding: 8px 10px; border: 1px solid var(--graph-border); border-radius: 10px; background: var(--graph-surface); }
.search-popover-head, .search-empty { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; }
.search-popover-head { justify-content: space-between; }
.search-popover-head strong { overflow-wrap: anywhere; }
.search-popover-head small, .result-status { color: var(--graph-muted); font-size: 13px; }
.result-status { margin: 8px 0; }
.search-empty :deep(.ui-empty-state) { width: 100%; }
.check-documents { color: var(--graph-accent); }
.search-results { display: grid; max-height: min(42vh, 330px); overflow: auto; padding: 2px; margin: 0; list-style: none; }
.search-results button {
  display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 8px;
  min-height: 44px; width: 100%; border: 0; border-top: 1px solid var(--graph-border);
  color: var(--graph-ink); background: transparent; text-align: left; cursor: pointer; overflow-wrap: anywhere;
}
.search-results button:hover, .search-results button[aria-pressed="true"] { background: var(--graph-wash); }
.search-results small { display: block; color: var(--graph-muted); }
.result-type { flex: none; color: var(--graph-muted); font-size: 12px; }
@media (max-width: 520px) {
  .search-form { grid-template-columns: minmax(0, 1fr) minmax(0, 6.5rem) auto; gap:5px; }
  .search-form select { width:100%; font-size:14px; padding:0 3px }
  .search-form :deep(button[type="submit"]) { padding-inline:10px }
}
@media(max-width:355px) {
  .search-form { grid-template-columns: minmax(0,1fr) auto }
  .search-form select { grid-column:1; grid-row:2 }
  .search-form :deep(button[type="submit"]) { grid-column:2; grid-row:1 }
}
</style>
