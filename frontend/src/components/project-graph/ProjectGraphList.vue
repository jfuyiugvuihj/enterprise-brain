<script setup>
import { computed, shallowRef, watch } from 'vue'
import { UiButton, UiEmptyState } from '../ui'
import GraphSourceLink from './GraphSourceLink.vue'
import { projectGraphEvidence, projectGraphKinds, projectGraphRelationLabel, projectGraphVersionLabel, relationshipEndpointLabel } from '../../lib/project-graph'

const props = defineProps({
  origin: { type: Object, required: true },
  nodes: { type: Array, required: true },
  edges: { type: Array, required: true },
  pages: { type: Map, required: true },
  busy: Boolean,
})
defineEmits(['expand'])
const kindFilter = shallowRef('')
const ownerFilter = shallowRef('')
const relatedItems = computed(() => {
  const relations = new Map()
  const byKey = new Map(props.nodes.map(node => [node.key, node]))
  for (const edge of props.edges) {
    if (!byKey.has(edge.source) || !byKey.has(edge.target)) continue
    const keys = new Set([edge.source, edge.target])
    keys.delete(props.origin.key)
    for (const key of keys) {
      if (!relations.has(key)) relations.set(key, [])
      relations.get(key).push({ ...edge, basis: byKey.get(edge.source), user: byKey.get(edge.target) })
    }
  }
  return props.nodes.filter(node => relations.has(node.key))
    .map(node => ({ ...node, relations: relations.get(node.key) }))
})
const kindOptions = computed(() => [...new Set(relatedItems.value.map(node => node.kind))])
const ownerOptions = computed(() => [...new Set(relatedItems.value.map(node => node.owner).filter(Boolean))]
  .sort((first, second) => first.localeCompare(second, 'zh-CN')))
const items = computed(() => relatedItems.value.filter(node =>
  (!kindFilter.value || node.kind === kindFilter.value) && (!ownerFilter.value || node.owner === ownerFilter.value)))
watch(kindOptions, options => { if (!options.includes(kindFilter.value)) kindFilter.value = '' })
watch(ownerOptions, options => { if (!options.includes(ownerFilter.value)) ownerFilter.value = '' })
</script>

<template>
  <div class="graph-list">
    <div v-if="kindOptions.length" class="row-actions">
      <label class="list-filter">按类型筛选
        <select v-model="kindFilter" aria-label="按类型筛选">
          <option value="">全部类型</option>
          <option v-for="kind in kindOptions" :key="kind" :value="kind">{{ projectGraphKinds[kind] }}</option>
        </select>
      </label>
      <label v-if="ownerOptions.length" class="list-filter">按负责人筛选
        <select v-model="ownerFilter" aria-label="按负责人筛选">
          <option value="">全部</option>
          <option v-for="owner in ownerOptions" :key="owner" :value="owner">{{ owner }}</option>
        </select>
      </label>
    </div>
    <ul v-if="items.length" class="graph-items">
      <li v-for="node in items" :key="node.key" class="graph-list-item">
        <div class="graph-list-title">
          <div>
            <strong>{{ node.label }}</strong>
            <p>{{ projectGraphKinds[node.kind] }}<template v-if="node.version"> · {{ projectGraphVersionLabel(node) }}</template><template v-if="node.owner"> · {{ node.owner }}</template></p>
          </div>
          <div class="row-actions">
            <GraphSourceLink :href="node.href">打开原页</GraphSourceLink>
            <UiButton v-if="pages.get(node.key) !== null" variant="secondary" size="sm" :disabled="busy"
              :label="pages.has(node.key) ? '加载更多关系' : '展开关系'" :aria-label="'展开 ' + node.label" @click="$emit('expand', node)" />
          </div>
        </div>
        <details>
          <summary>查看关系与依据</summary>
          <ul class="list-evidence">
            <li v-for="line in node.relations" :key="line.key">
              <strong>{{ relationshipEndpointLabel(line.basis, line.user) }} · {{ projectGraphRelationLabel(line.relation, line.label) }} → {{ relationshipEndpointLabel(line.user, line.basis) }}</strong>
              <p v-if="line.evidence?.text">{{ projectGraphEvidence(line.evidence.text) }}</p>
              <GraphSourceLink :href="line.evidence?.href">查看依据原文</GraphSourceLink>
            </li>
          </ul>
        </details>
      </li>
    </ul>
    <UiEmptyState v-else dense title="当前筛选下没有可查看的关系" />
  </div>
</template>

<style scoped>
.graph-list, .graph-items { display: grid; gap: 8px; min-width: 0; }
.graph-items, .list-evidence { padding: 0; margin: 0; list-style: none; }
.graph-list-item { padding: 12px 14px; border: 1px solid var(--graph-border); border-radius: 10px; background: var(--graph-surface); overflow-wrap: anywhere; }
.graph-list-title, .row-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.graph-list-title { justify-content: space-between; }
.graph-list-title p, .list-evidence p { margin: 3px 0 4px; font-size: 13px; color: var(--legacy-ink-soft); }
.graph-list-item summary { cursor: pointer; width: fit-content; color: var(--legacy-ink-soft); font-size: 13px; }
.list-evidence li { margin-top: 8px; }
.list-filter { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; font-size: 13px; color: var(--legacy-ink-soft); }
.list-filter select { min-height: 36px; padding: 6px 9px; border: 1px solid var(--legacy-fill-cool); border-radius: 8px; background: var(--graph-surface); color: var(--legacy-ink-strong); font: inherit; }
</style>
