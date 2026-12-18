<script setup>
import { computed, shallowRef, watch, onMounted, nextTick, ref } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'
import { USER_KEY } from '../../lib/http'
import { UiButton, UiEmptyState, UiSelect } from '../ui'
import UiSearchSuggestions from '../ui/UiSearchSuggestions.vue'
import GraphSourceLink from './GraphSourceLink.vue'
import { projectGraphEvidence, projectGraphKinds, projectGraphRelationLabel, projectGraphVersionLabel, relationshipEndpointLabel } from '../../lib/project-graph'

const props = defineProps({
  origin: { type: Object, required: true },
  nodes: { type: Array, required: true },
  edges: { type: Array, required: true },
  pages: { type: Map, required: true },
  busy: Boolean,
  branch: Object,
})
defineEmits(['expand','collapse'])
const list = ref(null)
watch(() => props.branch, async branch => {
  if (branch?.state !== 'loaded') return
  await nextTick()
  const current = list.value?.querySelector('.expand-feedback')?.closest('li')
  if (current?.getClientRects().length) current.scrollIntoView({ block:'nearest' })
})
const order = shallowRef('default')
const nameSort = new Intl.Collator('zh-CN', { numeric:true })
const openKeys = shallowRef(new Set())
function toggle(key, event) {
  const keys = new Set(openKeys.value)
  if (event.target.open) keys.add(key)
  else keys.delete(key)
  openKeys.value = keys
}
onBeforeRouteLeave(() => {
  if (!list.value?.getClientRects().length) return
  const actor = localStorage.getItem(USER_KEY)
  if (!actor) return
  const graphList = { actor, origin:props.origin.key, opened:[...openKeys.value], kind:kindFilter.value, owner:ownerFilter.value, order:order.value, query:query.value, selected:chosen.value }
  window.history.replaceState({ ...window.history.state, graphList }, '')
})
onMounted(async () => {
  const saved = window.history.state?.graphList
  if (!saved?.actor || saved.actor !== localStorage.getItem(USER_KEY) || saved.origin !== props.origin.key) return
  if (['name','type'].includes(saved.order)) order.value = saved.order
  if (kindOptions.value.includes(saved.kind)) kindFilter.value = saved.kind
  if (ownerOptions.value.includes(saved.owner)) ownerFilter.value = saved.owner
  if (typeof saved.query === 'string') query.value = saved.query
  if (matches.value.some(item => item.key === saved.selected)) chosen.value = saved.selected
  openKeys.value = new Set(items.value.filter(n => saved.opened?.includes(n.key)).map(n => n.key))
  await nextTick()
  list.value?.querySelector('details[open]')?.closest('li')?.scrollIntoView({ block:'nearest' })
})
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
const query = ref('')
const chosen = ref('')
const matches = computed(() => {
  const words = query.value.trim().toLowerCase().split(/\s+/)
  const rows = relatedItems.value.filter(node =>
    (!kindFilter.value || node.kind === kindFilter.value) && (!ownerFilter.value || node.owner === ownerFilter.value))
    .filter(node => {
      if (!words[0]) return true
      const text = [node.label, projectGraphKinds[node.kind], node.owner, projectGraphVersionLabel(node),
        node.kind === 'expense' ? node.id : '',
        ...node.relations.flatMap(line => [projectGraphRelationLabel(line.relation, line.label),
          projectGraphEvidence(line.evidence?.text)])].join(' ').toLowerCase()
      return words.every(word => text.includes(word))
    })
  if (order.value === 'default') return rows
  return rows.sort((a,b) => {
    if (order.value === 'type' && a.kind !== b.kind) return nameSort.compare(projectGraphKinds[a.kind], projectGraphKinds[b.kind])
    return nameSort.compare(a.label, b.label)
  })
})
const items = computed(() => chosen.value ? matches.value.filter(n => n.key === chosen.value) : matches.value)
const suggestions = computed(() => matches.value.slice(0, 5).map(node => ({
  key: node.key, label: node.label, category: projectGraphKinds[node.kind],
  detail: [expenseNumber(node), node.owner, projectGraphVersionLabel(node), node.relations.length + ' 条关系'].filter(Boolean).join(' · '),
})))
function expenseNumber(node) {
  return node.kind === 'expense' ? '单号 ' + node.id.slice(0, 8) : ''
}
function choose(item) {
  // Same-day expenses can have identical titles. Keep the searched number visible.
  const node = matches.value.find(candidate => candidate.key === item.key)
  if (node?.kind !== 'expense' || !node.id.toLowerCase().includes(query.value.trim().toLowerCase())) {
    query.value = item.label
  }
  chosen.value = item.key
}
function resetList() {
  query.value = chosen.value = ownerFilter.value = kindFilter.value = ''
  order.value = 'default'
}
watch(() => props.origin.key, resetList)
watch(kindOptions, options => { if (!options.includes(kindFilter.value)) kindFilter.value = '' })
watch(ownerOptions, options => { if (!options.includes(ownerFilter.value)) ownerFilter.value = '' })
</script>

<template>
  <div ref="list" class="graph-list">
    <UiSearchSuggestions v-if="kindOptions.length" :model-value="query" label="查找已加载的关系"
      placeholder="搜索名称、单号、负责人或关系依据" :items="suggestions" :more-available="matches.length > 5"
      @update:model-value="query = $event; chosen = ''" @select="choose" @submit="chosen = ''" />
    <div v-if="kindOptions.length" class="row-actions">
      <label class="list-filter">按类型筛选
        <select v-model="kindFilter" aria-label="按类型筛选" @change="chosen = ''">
          <option value="">全部类型</option>
          <option v-for="kind in kindOptions" :key="kind" :value="kind">{{ projectGraphKinds[kind] }}</option>
        </select>
      </label>
      <label class="list-filter">排列方式
        <select v-model="order" aria-label="排列方式">
          <option value="default">默认顺序</option>
          <option value="name">按名称排序</option>
          <option value="type">按类型分组</option>
        </select>
      </label>
      <UiSelect v-if="ownerOptions.length" v-model="ownerFilter" searchable @change="chosen = ''" label="按负责人筛选"
        :options="[{ value: '', label: '全部' }, ...ownerOptions.map(value => ({ label: value, value }))]" />
    </div>
    <div class="list-scope">
      <span role="status">已加载 {{ relatedItems.length }} 项，显示 {{ items.length }} 项</span>
      <UiButton v-if="query || kindFilter || ownerFilter || order !== 'default'" label="重置筛选" variant="ghost" size="sm" @click="resetList" />
    </div>
    <ul v-if="items.length" class="graph-items">
      <template v-for="(node, index) in items" :key="node.key">
      <li v-if="order === 'type' && items[index-1]?.kind !== node.kind" class="list-heading">{{ projectGraphKinds[node.kind] }}</li>
      <li class="graph-list-item">
        <div class="graph-list-title">
          <div>
            <strong>{{ node.label }}</strong>
            <p>{{ projectGraphKinds[node.kind] }}<template v-if="node.kind === 'expense'"> · {{ expenseNumber(node) }}</template><template v-if="node.version"> · {{ projectGraphVersionLabel(node) }}</template><template v-if="node.owner"> · {{ node.owner }}</template></p>
          </div>
          <div class="row-actions">
            <GraphSourceLink :href="node.href">打开原页</GraphSourceLink>
            <UiButton v-if="pages.get(node.key) !== null" variant="secondary" size="sm" :disabled="busy"
              :label="pages.has(node.key) ? '加载更多关系' : '展开关系'" :aria-label="'展开 ' + node.label" @click="$emit('expand', node)" />
          </div>
        </div>
        <div v-if="branch?.focus?.key === node.key" class="expand-feedback">
          <span v-if="branch.state === 'loading'" role="status">正在查找关联记录…</span>
          <template v-if="branch.state === 'loaded'">
            <span>{{ branch.count ? '新增 ' + branch.count + ' 条关系' : '没有更多关联' }}</span>
            <UiButton variant="secondary" size="sm" label="收起上次展开" :disabled="busy" @click="$emit('collapse')" />
          </template>
        </div>
        <details :open="openKeys.has(node.key)" @toggle="toggle(node.key, $event)">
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
      </template>
    </ul>
    <UiEmptyState v-else dense title="当前筛选下没有可查看的关系" />
  </div>
</template>

<style scoped>
.list-scope { display:flex; gap:8px; align-items:center; flex-wrap:wrap; color:var(--graph-muted); font-size:14px }
.graph-list .row-actions > .ui-select { min-width:0; max-width:100% }
.list-heading { font-weight:650; padding-top:6px; color:var(--graph-ink) }
.expand-feedback { display:flex; align-items:center; flex-wrap:wrap; gap:8px; color:var(--graph-muted); font-size:14px; margin-top:6px }
@media(max-width:600px) {
  .graph-list .list-filter { width:100%; justify-content:space-between }
  .graph-list .list-filter select { width:62%; min-height:44px }
}
.graph-list, .graph-items { display: grid; gap: 8px; min-width: 0; }
.graph-items, .list-evidence { padding: 0; margin: 0; list-style: none; }
.graph-list-item { scroll-margin-block: 84px 96px; padding: 12px 14px; border: 1px solid var(--graph-border); border-radius: 10px; background: var(--graph-surface); overflow-wrap: anywhere; }
.graph-list-title, .row-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.graph-list-title { justify-content: space-between; }
.graph-list-title p, .list-evidence p { margin: 3px 0 4px; font-size: 13px; color: var(--legacy-ink-soft); }
.graph-list-item summary { min-height:44px; line-height:44px; cursor: pointer; width: fit-content; color: var(--legacy-ink-soft); font-size: 13px; }
.list-evidence li { margin-top: 8px; }
.list-filter { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; font-size: 13px; color: var(--legacy-ink-soft); }
.list-filter select { min-height: 36px; padding: 6px 9px; border: 1px solid var(--legacy-fill-cool); border-radius: 8px; background: var(--graph-surface); color: var(--legacy-ink-strong); font: inherit; }
</style>
