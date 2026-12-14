<script setup>
import { computed, shallowRef, watch } from 'vue'
import { UiButton } from '../ui'
import GraphSourceLink from './GraphSourceLink.vue'
import { http } from '../../lib/http'
import { projectGraphEvidence, projectGraphKinds, projectGraphRelationLabel, projectGraphVersionLabel, relationshipEndpointLabel } from '../../lib/project-graph'

const props = defineProps({
  node: { type: Object, required: true },
  edge: Object,
  nodes: { type: Map, required: true },
  canExpand: Boolean,
  busy: Boolean,
})
defineEmits(['expand'])
const source = computed(() => props.nodes.get(props.edge?.source))
const target = computed(() => props.nodes.get(props.edge?.target))
const metric = computed(() => [props.node, source.value, target.value].find(node => node?.kind === 'metric'))
const definition = shallowRef(null)
const definitionStatus = shallowRef('')
const verifiedDocument = computed(() => (definition.value?.provenance?.verified_document || '')
  .replace(/#version=(\d+)$/, ' · 版本 $1'))
const documentHref = computed(() => {
  const proof = definition.value?.provenance
  const match = /^(.+)#version=([1-9]\d*)$/.exec(proof?.verified_document || '')
  if (!match) return ''
  const args = new URLSearchParams({ document: match[1], version: match[2] })
  if (proof.verified_section) args.set('section', proof.verified_section)
  return '/docs?' + args.toString()
})
const formulaSummary = computed(() => {
  const match = /^(SUM|MEAN|AVG|COUNT)\s*\(((?:[^()\r\n]|\([^()\r\n]*\))+)\)$/i.exec(definition.value?.formula?.trim() || '')
  if (!match) return ''
  const [, operation, column] = match
  if (operation.toUpperCase() === 'COUNT') return column.trim() === '*' ? '统计符合条件的记录数' : '统计「' + column.trim() + '」有值的记录数'
  return (operation.toUpperCase() === 'SUM' ? '加总「' : '计算「') + column.trim()
    + (operation.toUpperCase() === 'SUM' ? '」列的数值' : '」列的平均值')
})
const conditionLabels = computed(() => Object.entries(definition.value?.filters || {})
  .map(([name, value]) => name + '为' + (Array.isArray(value) ? value.join('、') : String(value))))

watch(() => metric.value?.key, async (_, __, onCleanup) => {
  definition.value = null
  definitionStatus.value = ''
  const node = metric.value
  if (!node) return
  const request = new AbortController()
  onCleanup(() => request.abort())
  definitionStatus.value = '正在读取计算规则…'
  try {
    const { data } = await http.get('/semantics/metrics', { signal: request.signal })
    if (request.signal.aborted) return
    definition.value = (data?.metrics || []).find(rule =>
      rule.provenance?.definition_id === node.id && String(rule.definition_version) === node.version) || null
    definitionStatus.value = definition.value ? '' : '暂时看不到这个版本的计算规则。可继续查看已登记的来源。'
  } catch {
    if (!request.signal.aborted) definitionStatus.value = '计算规则读取失败，请稍后重试。'
  }
}, { immediate: true })
</script>

<template>
  <div class="graph-detail" aria-live="polite">
    <template v-if="edge">
      <h3>连线依据</h3>
      <div class="selected-edge">
        <strong>{{ projectGraphRelationLabel(edge.relation, edge.label) }}</strong>
        <p>{{ relationshipEndpointLabel(source, target) }} → {{ relationshipEndpointLabel(target, source) }}</p>
        <p v-if="edge.evidence?.text">{{ projectGraphEvidence(edge.evidence.text) }}</p>
        <GraphSourceLink :href="edge.evidence?.href">查看依据原文</GraphSourceLink>
      </div>
    </template>
    <template v-else>
      <h3>{{ node.kind === 'metric' ? '规则详情' : '对象详情' }}</h3>
      <div class="node-detail">
        <span>{{ projectGraphKinds[node.kind] }}<template v-if="node.version"> · {{ projectGraphVersionLabel(node) }}</template></span>
        <strong>{{ node.label }}</strong>
        <p v-if="node.owner">负责人 {{ node.owner }}</p>
        <GraphSourceLink :href="node.href">打开原页</GraphSourceLink>
        <UiButton v-if="canExpand" variant="secondary" size="sm" label="展开这项关系" :loading="busy" @click="$emit('expand')" />
      </div>
    </template>

    <section v-if="definition || definitionStatus" class="definition">
      <h4>怎么算</h4>
      <p v-if="formulaSummary" class="formula-summary">{{ formulaSummary }}</p>
      <p v-if="definitionStatus" role="status">{{ definitionStatus }}</p>
      <dl v-else>
        <div><dt>公式</dt><dd>{{ definition.formula || '未登记' }}</dd></div>
        <div v-if="conditionLabels.length"><dt>筛选条件</dt><dd>{{ conditionLabels.join('、') }}</dd></div>
        <div v-if="definition.unit"><dt>单位</dt><dd>{{ definition.unit }}</dd></div>
        <div v-if="verifiedDocument"><dt>规则依据</dt><dd>{{ verifiedDocument }}<template v-if="definition.provenance.verified_section"> · {{ definition.provenance.verified_section }}</template></dd>
          <dd v-if="documentHref"><GraphSourceLink :href="documentHref">查看规则原文</GraphSourceLink></dd>
        </div>
      </dl>
    </section>
  </div>
</template>

<style scoped>
.graph-detail { display: grid; gap: 12px; padding: 14px 15px; min-width: 0; overflow-wrap: anywhere; }
.graph-detail h3 { font-size: 16px; margin: 0; }
.node-detail, .selected-edge { display: grid; justify-items: start; gap: 6px; }
.node-detail > span { color: var(--graph-muted); font-size: 12px; }
.graph-detail p { margin: 0; color: var(--graph-muted); font-size: 13px; }
.selected-edge { padding: 10px; border-inline-start: 3px solid var(--graph-accent); background: var(--graph-wash); border-radius: 7px; }
.definition { padding-top: 10px; border-top: 1px solid var(--graph-border); }
.definition h4 { font-size: 14px; margin: 0 0 7px; }
.definition dl { display: grid; gap: 6px; margin: 0; }
.definition dt { margin: 0; color: var(--graph-muted); font-size: 12px; }
.definition .formula-summary { margin-bottom: 8px; color: var(--graph-ink); font-weight: 650; }
.definition dd { margin: 0; font-size: 14px; }
</style>
