<script setup>
import { computed, ref, useId, useTemplateRef, watch } from 'vue'
import { Minus, Plus, RotateCcw } from 'lucide-vue-next'
import { UiButton } from '../ui'
import { useGraphViewport } from '../../composables/useGraphViewport'
import { projectGraphKinds, projectGraphRelationLabel, projectGraphNodeLabel, projectGraphVersionLabel, relationshipEndpointLabel } from '../../lib/project-graph'
import { layoutProjectGraph, routeRelationship } from '../../lib/project-graph-layout'

const props = defineProps({
  origin: { type: Object, required: true },
  nodes: { type: Array, required: true },
  edges: { type: Array, required: true },
  selection: Object,
  resetCount: Number,
  fullscreen: Boolean,
})
const emit = defineEmits(['select','fullscreen'])
const viewport = useTemplateRef('viewport')
const {
  width, transform, percent, canZoomIn, canZoomOut, dragging,
  zoomIn, zoomOut, reset, wheel, start, move, stop, isClick,
} = useGraphViewport(viewport)
const arrow = 'project-graph-arrow-' + useId()
const narrow = computed(() => width.value < 600)
const freeZoom = ref(false)
const compact = computed(() => narrow.value && !freeZoom.value)
const sceneWidth = computed(() => compact.value ? width.value : Math.max(720, width.value))
const layout = computed(() => layoutProjectGraph(props.origin, props.nodes, props.edges, sceneWidth.value, compact.value))
const viewportStyle = computed(() => compact.value ? { '--content-height': layout.value.height + 'px' } : {})
function resetView() {
  reset()
  if (!viewport.value) return
  const origin = layout.value.positions.get(props.origin.key)
  viewport.value.scrollLeft = 0
  viewport.value.scrollTop = compact.value && origin ? Math.max(0, origin.y - 180) : 0
}
watch(narrow, () => { freeZoom.value = false })
watch([() => props.resetCount, compact], resetView, { flush: 'post' })

const lines = computed(() => {
  const groups = new Map()
  const occupied = []
  for (const edge of props.edges) {
    const pair = JSON.stringify([edge.source, edge.target].sort())
    if (!groups.has(pair)) groups.set(pair, [])
    groups.get(pair).push(edge)
  }
  return [...groups.values()].flatMap(group => group.flatMap((edge, index) => {
    const source = layout.value.positions.get(edge.source)
    const target = layout.value.positions.get(edge.target)
    if (!source || !target) return []
    const label = projectGraphRelationLabel(edge.relation, edge.label)
    const route = routeRelationship(source, target, layout.value.cardWidth, sceneWidth.value, compact.value, index, group.length, occupied)
    occupied.push(route)
    return [{ ...edge, ...route, label, accessibleName: '关系：' + relationshipEndpointLabel(source, target) + ' ' + label + ' ' + relationshipEndpointLabel(target, source) }]
  }))
})

function locate(x, y) {
  return { left: x + 'px', top: y + 'px' }
}

function select(type, key, event) {
  if (compact.value || isClick(event)) emit('select', type, key)
}

function wheelZoom(event) {
  if (compact.value || !event.ctrlKey) return
  event.preventDefault()
  wheel(event)
}
</script>

<template>
  <div class="canvas-shell" :class="{ 'is-compact': compact, 'is-full': fullscreen }">
    <div v-if="narrow" class="graph-modes">
      <span>{{ compact ? '上下滑动查看' : '拖动或双指缩放' }}</span>
      <UiButton v-if="!fullscreen" variant="secondary" size="sm" label="全屏" @click="emit('fullscreen')" />
      <UiButton variant="secondary" size="sm" :label="compact ? '自由缩放' : '纵向查看'" @click="freeZoom = !freeZoom" />
    </div>
    <div v-else class="graph-columns" aria-hidden="true"><span>来源</span><UiButton v-if="!fullscreen" variant="secondary" size="sm" label="全屏查看" @click="emit('fullscreen')" /><span v-else>当前对象</span><span>使用方</span></div>
    <div ref="viewport" class="graph-viewport" :class="{ 'is-dragging': dragging }" :style="viewportStyle"
      role="group" aria-label="关系图画布"
      @wheel="wheelZoom" @pointerdown="!compact && start($event)" @pointermove="!compact && move($event)"
      @pointerup="stop" @pointercancel="stop" @lostpointercapture="stop">
      <div v-if="compact" class="graph-spacer" aria-hidden="true"></div>
      <div class="graph-scene" :style="!compact ? { transform } : undefined">
        <svg class="graph-lines" aria-hidden="true" width="1" height="1">
          <defs>
            <marker :id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">
              <path d="M0 0L10 5L0 10Z" class="arrowhead" />
            </marker>
          </defs>
          <path v-for="line in lines" :key="line.key" class="graph-line" :d="line.path"
            :class="{ 'is-selected': selection?.type === 'edge' && selection.key === line.key }"
            :marker-end="'url(#' + arrow + ')'" />
        </svg>
        <UiButton custom-layout v-for="node in layout.positions.values()" :key="node.key" type="button" class="graph-node"
          :class="{ 'is-origin': node.key === origin.key }"
          :style="{ ...locate(node.x, node.y), width: layout.cardWidth + 'px' }"
          :aria-pressed="selection?.type === 'node' && selection.key === node.key"
          :aria-label="node.label" :title="projectGraphNodeLabel(node)" @click="select('node', node.key, $event)">
          <span>{{ projectGraphKinds[node.kind] }}<template v-if="node.version"> · {{ projectGraphVersionLabel(node) }}</template></span>
          <strong>{{ node.label }}</strong>
        </UiButton>
        <UiButton custom-layout v-for="line in lines" :key="line.key" type="button" class="graph-edge" :style="locate(line.x, line.y)"
          :aria-label="line.accessibleName" :title="line.accessibleName"
          :aria-pressed="selection?.type === 'edge' && selection.key === line.key" @click="select('edge', line.key, $event)">{{ line.relation === 'needs_review' ? '待核对' : line.label }}</UiButton>
      </div>
    </div>
    <div class="graph-bar">
      <span v-if="compact || !narrow">{{ compact ? '点卡片看详情，点连线查依据' : '点连线查依据，拖动画布查看更多' }}</span>
      <div v-if="!compact" class="graph-controls" role="group" aria-label="缩放关系图">
        <UiButton variant="ghost" size="sm" aria-label="缩小" :disabled="!canZoomOut" @click="zoomOut"><template #icon><Minus :size="16" /></template></UiButton>
        <output aria-label="缩放比例">{{ percent }}</output>
        <UiButton variant="ghost" size="sm" aria-label="放大" :disabled="!canZoomIn" @click="zoomIn"><template #icon><Plus :size="16" /></template></UiButton>
        <UiButton variant="ghost" size="sm" aria-label="复位画布" @click="resetView"><template #icon><RotateCcw :size="16" /></template></UiButton>
      </div>
    </div>
  </div>
</template>

<style scoped>
.canvas-shell { min-width: 0; scroll-margin-block:76px 96px }
.canvas-shell.is-full { display:grid; grid-template-rows:auto minmax(0,1fr) auto; min-height:0 }
.canvas-shell.is-full .graph-viewport { height:100%; min-height:0 }
.graph-columns { align-items:center; justify-items:center }
@media(max-width:600px){ .canvas-shell:not(.is-full) .graph-viewport { height:clamp(240px,38dvh,370px) } }
.graph-modes {
  display: flex; justify-content: space-between; align-items: center; gap: 6px;
  color: var(--graph-muted); background: var(--graph-wash); font-size: 12px; padding: 6px 9px;
}
.graph-modes ~ .graph-bar { justify-content: center; }
.graph-columns {
  display: grid; grid-template-columns: repeat(3, 1fr); padding: 10px 0; text-align: center;
  color: var(--graph-muted); background: var(--graph-wash); font-size: 12px; font-weight: 650;
}
.graph-viewport {
  height: clamp(320px, 44vh, 460px); overflow: hidden; position: relative; cursor: grab; touch-action: none;
  background: radial-gradient(circle, var(--graph-border) 1px, transparent 1.4px) 0 0 / 20px 20px var(--graph-wash);
}
.graph-viewport.is-dragging { cursor: grabbing; }
.graph-scene { position: absolute; top: 50%; left: 50%; transform-origin: 0 0; }
.graph-lines { position: absolute; inset: 0; overflow: visible; pointer-events: none; }
.graph-line { fill: none; stroke: var(--graph-muted); stroke-width: 1.4; opacity: .72; }
.graph-line.is-selected { stroke: var(--graph-accent); stroke-width: 2.6; opacity: 1; }
.arrowhead { fill: var(--graph-muted); }
.graph-node, .graph-edge {
  position: absolute; transform: translate(-50%, -50%); cursor: pointer;
  color: var(--graph-ink); background: var(--graph-surface);
  border: 1px solid var(--graph-border); outline-offset: 2px;
}
.graph-node { display: grid; gap: 3px; height: 72px; align-content: center; padding: 4px 10px; border-radius: 9px; text-align: start; }
.graph-node span { font-size: 11px; color: var(--graph-muted); font-weight: 650; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.graph-node strong { display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; overflow-wrap: anywhere; font-size: 14px; line-height: 1.35; }
.graph-node.is-origin, .graph-edge[aria-pressed="true"], .graph-node[aria-pressed="true"] {
  background: color-mix(in srgb, var(--graph-accent) 11%, var(--graph-surface));
  border-color: var(--graph-accent);
}
.graph-edge {
  min-height: 28px; max-width: 108px; padding: 3px 6px; border-radius: 8px; font-size: 11px; font-weight: 600;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.graph-bar {
  display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 4px 10px;
  padding: 7px 11px; border-top: 1px solid var(--graph-border); font-size: 12px; color: var(--graph-muted);
}
.graph-controls { display: flex; align-items: center; gap: 2px; }
.graph-controls output { min-width: 3.4em; text-align: center; }
.is-compact .graph-viewport { height: min(var(--content-height), 54vh, 440px); overflow: auto; touch-action: pan-y; cursor: default; }
.is-compact .graph-spacer { height: var(--content-height); }
.is-compact .graph-scene { top: 0; }
.is-compact .graph-edge { min-height: 44px; font-size: 12px; }
</style>
