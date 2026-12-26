<script setup>
import { UiButton } from '../ui'
import { computed } from 'vue'
import { projectGraphKinds, projectGraphVersionLabel, projectGraphRelationLabel } from '../../lib/project-graph'

const props = defineProps({ view:String, origin:Object, nodes:Array, edges:Array })
defineEmits(['choose'])
function projectGraphNodeLabel(node) {
  return [node.label, node.kind === 'dataset' ? '数据表' : projectGraphKinds[node.kind], projectGraphVersionLabel(node)].filter(Boolean).join(' · ')
}
const timeline = computed(() => props.nodes.filter(n => n.recorded).sort((a,b) => b.recorded.localeCompare(a.recorded)))
const related = computed(() => {
  const byKey = new Map(props.nodes.map(n => [n.key,n]))
  return props.edges.flatMap(edge => {
    const outgoing = edge.source === props.origin.key
    if (!outgoing && (props.view === 'impact' || edge.target !== props.origin.key)) return []
    if (props.view === 'impact' && ['conflicting_id','needs_review'].includes(edge.relation)) return []
    const other = byKey.get(outgoing ? edge.target : edge.source)
    if (!other) return []
    const verb = projectGraphRelationLabel(edge.relation, edge.label)
    return [{ edge, other, caption: outgoing ? '当前对象 → ' + verb : verb + ' → 当前对象' }]
  })
})
</script>
<template>
  <section class="summary" aria-live="polite">
    <template v-if="view === 'timeline'">
      <h3>资料、数据表和报告的登记时间</h3>
      <p>仅列出当前已加载、且有登记时间的记录，最新的排在前面。</p>
      <p v-if="!timeline.length">暂无可核对的日期。可切换到清单查看关联依据。</p>
      <UiButton custom-layout v-for="node in timeline" :key="node.key" :disabled="node.key === origin.key" @click="$emit('choose',node)">
        <time>{{ new Date(node.recorded).toLocaleString('zh-CN') }}</time>
        <strong>{{ projectGraphNodeLabel(node) }}{{ node.key === origin.key ? '（当前查看）' : '' }}</strong>
      </UiButton>
    </template>
    <template v-else>
      <h3>{{ view === 'impact' ? '变更时建议核对' : '直接关联' }} · {{ related.length }} 项</h3>
      <p>{{ view === 'impact' ? '仅列出当前已加载的直接使用方或记录位置。原有报告不会随数据自动更新。' : '按当前筛选和已加载范围展示，选择一项可继续查看。' }}</p>
      <p v-if="!related.length">当前范围没有匹配记录。可以切换到「全部」或调整关系类型。</p>
      <UiButton custom-layout v-for="{edge,other,caption} in related" :key="edge.key" @click="$emit('choose',other)">
        <span>{{ caption }}</span><strong>{{ projectGraphNodeLabel(other) }}</strong>
        <small>{{ edge.evidence?.text }}</small>
      </UiButton>
    </template>
  </section>
</template>
<style scoped>
.summary { padding:18px; overflow-wrap:anywhere }
h3,p { margin:0 0 10px }
p,small { color:var(--graph-muted); font-size:14px }
button { border:0; border-top:1px solid var(--graph-border); background:transparent; color:inherit; font:inherit; padding:14px 0; width:100%; text-align:left; cursor:pointer; display:grid; gap:6px; overflow-wrap:anywhere }
button:disabled { cursor:default }
button:enabled:hover { background:var(--graph-wash) }
time,span { color:var(--graph-accent); font-size:13px }
</style>
