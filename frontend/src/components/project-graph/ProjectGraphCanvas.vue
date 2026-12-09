<script setup>
import { computed, useId, useTemplateRef, watch } from 'vue'
import { Minus, Plus, RotateCcw } from 'lucide-vue-next'
import { UiButton } from '../ui'
import { useGraphViewport } from '../../composables/useGraphViewport'
import { projectGraphKinds } from '../../lib/project-graph'

const props = defineProps({
  origin: { type: Object, required: true },
  nodes: { type: Array, required: true },
  edges: { type: Array, required: true },
  selection: Object,
  resetCount: Number,
})
const emit = defineEmits(['select'])
const viewport = useTemplateRef('viewport')
const {
  width, height, transform, percent, canZoomIn, canZoomOut, dragging,
  zoomIn, zoomOut, reset, wheel, start, move, stop, isClick,
} = useGraphViewport(viewport)
const arrow = 'project-graph-arrow-' + useId()
watch(() => props.resetCount, reset)

const positions = computed(() => {
  const spanX = Math.min(342, Math.max(62, width.value / 2 - 69))
  const spanY = Math.max(106, height.value / 2 - 45)
  const placed = new Map([[props.origin.key, { ...props.origin, x: 0, y: 0 }]])
  const neighbors = new Map()
  for (const edge of props.edges) {
    for (const [from, to] of [[edge.source, edge.target], [edge.target, edge.source]]) {
      if (!neighbors.has(from)) neighbors.set(from, [])
      neighbors.get(from).push(to)
    }
  }

  // Keep expanded neighbors on the next ring. Put overflow on a wider ring the user can pan to.
  const nodes = new Map(props.nodes.map(node => [node.key, node]))
  const placedKeys = new Set([props.origin.key])
  let frontier = [props.origin.key]
  let ring = 1
  while (frontier.length) {
    const next = []
    for (const key of frontier) {
      for (const neighbor of neighbors.get(key) || []) {
        if (placedKeys.has(neighbor) || !nodes.has(neighbor)) continue
        placedKeys.add(neighbor)
        next.push(neighbor)
      }
    }
    const ringCapacity = width.value < 500 ? 4 : 8
    for (let index = 0; index < next.length; index += ringCapacity) {
      const slice = next.slice(index, index + ringCapacity)
      slice.forEach((key, position) => {
        const angle = -Math.PI / 2 + position * 2 * Math.PI / slice.length
        placed.set(key, {
          ...nodes.get(key),
          x: Math.cos(angle) * (spanX + (ring - 1) * 127),
          y: Math.sin(angle) * (spanY + (ring - 1) * 104),
        })
      })
      ring += 1
    }
    frontier = next
  }
  return placed
})

const lines = computed(() => {
  const groups = new Map()
  for (const edge of props.edges) {
    const pair = JSON.stringify([edge.source, edge.target].sort())
    if (!groups.has(pair)) groups.set(pair, [])
    groups.get(pair).push(edge)
  }
  return [...groups.values()].flatMap(group => group.flatMap((edge, index) => {
    const source = positions.value.get(edge.source)
    const target = positions.value.get(edge.target)
    if (!source || !target) return []
    const dx = target.x - source.x
    const dy = target.y - source.y
    const distance = Math.hypot(dx, dy)
    const direction = edge.source < edge.target ? 1 : -1
    const offset = direction * (index - (group.length - 1) / 2) * 46
    const label = distance ? {
      x: (source.x + target.x) / 2 - dy / distance * offset,
      y: (source.y + target.y) / 2 + dx / distance * offset,
    } : { x: source.x + 54 + index * 12, y: source.y - 48 - index * 32 }
    const path = distance ? clippedPath(source, target, label) :
      'M ' + source.x + ' ' + (source.y - 24) + ' C ' + label.x + ' ' + (label.y - 25) +
      ', ' + (label.x + 22) + ' ' + label.y + ', ' + (source.x + 56) + ' ' + source.y
    return [{
      ...edge, ...label, path,
      accessibleName: '关系：' + source.label + ' ' + edge.label + ' ' + target.label,
    }]
  }))
})

function clippedPath(source, target, label) {
  // The arrow must end at the node border, including for diagonal edges.
  const clip = (point, toward) => {
    const dx = toward.x - point.x
    const dy = toward.y - point.y
    const ratio = Math.min(0.8, 63 / Math.abs(dx), 24 / Math.abs(dy))
    return [point.x + dx * ratio, point.y + dy * ratio].join(' ')
  }
  return 'M ' + clip(source, label) + ' L ' + label.x + ' ' + label.y + ' L ' + clip(target, label)
}

function locate(x, y) {
  return { left: x + 'px', top: y + 'px' }
}

function select(type, key, event) {
  if (isClick(event)) emit('select', type, key)
}
</script>

<template>
  <div class="canvas-shell">
    <div ref="viewport" class="graph-viewport" :class="{ 'is-dragging': dragging }" role="group" aria-label="关系图画布"
      @wheel.prevent="wheel" @pointerdown="start" @pointermove="move" @pointerup="stop" @pointercancel="stop" @lostpointercapture="stop">
      <div class="graph-scene" :style="{ transform }">
        <svg class="graph-lines" aria-hidden="true" width="1" height="1">
          <defs>
            <marker :id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">
              <path d="M0 0L10 5L0 10Z" class="arrowhead" />
            </marker>
          </defs>
          <path v-for="line in lines" :key="line.key" class="graph-line" :d="line.path" :marker-end="'url(#' + arrow + ')'" />
        </svg>
        <button v-for="node in positions.values()" :key="node.key" type="button" class="graph-node"
          :class="{ 'is-origin': node.key === origin.key }" :style="locate(node.x, node.y)"
          :aria-pressed="selection?.type === 'node' && selection.key === node.key"
          :aria-label="node.label" :title="node.label" @click="select('node', node.key, $event)">
          <span>{{ projectGraphKinds[node.kind] }}</span>
          <strong>{{ node.label }}</strong>
        </button>
        <button v-for="line in lines" :key="line.key" type="button" class="graph-edge" :style="locate(line.x, line.y)"
          :aria-label="line.accessibleName" :title="line.accessibleName"
          :aria-pressed="selection?.type === 'edge' && selection.key === line.key" @click="select('edge', line.key, $event)">{{ line.label }}</button>
      </div>
    </div>
    <div class="graph-bar">
      <span>点节点继续展开，点连线查看依据</span>
      <div class="graph-controls" role="group" aria-label="缩放关系图">
        <UiButton variant="ghost" size="sm" aria-label="缩小" :disabled="!canZoomOut" @click="zoomOut"><template #icon><Minus :size="16" /></template></UiButton>
        <output aria-label="缩放比例">{{ percent }}</output>
        <UiButton variant="ghost" size="sm" aria-label="放大" :disabled="!canZoomIn" @click="zoomIn"><template #icon><Plus :size="16" /></template></UiButton>
        <UiButton variant="ghost" size="sm" aria-label="复位画布" @click="reset"><template #icon><RotateCcw :size="16" /></template></UiButton>
      </div>
    </div>
  </div>
</template>

<style scoped>
.canvas-shell { min-width: 0; border: 1px solid var(--legacy-fill-cool); border-radius: 14px; overflow: hidden; background: var(--legacy-paper); }
.graph-viewport {
  height: clamp(322px, 45vh, 480px); overflow: hidden; position: relative; cursor: grab; touch-action: none;
  background: radial-gradient(circle, var(--legacy-fill-cool) 1px, transparent 1.4px) 0 0 / 20px 20px;
}
.graph-viewport.is-dragging { cursor: grabbing; }
.graph-scene { position: absolute; top: 50%; left: 50%; transform-origin: 0 0; }
.graph-lines { position: absolute; inset: 0; overflow: visible; pointer-events: none; }
.graph-line { fill: none; stroke: var(--legacy-ink-soft); stroke-width: 1.3; }
.arrowhead { fill: var(--legacy-ink-soft); }
.graph-node, .graph-edge {
  position: absolute; transform: translate(-50%, -50%); cursor: pointer;
  color: var(--legacy-ink-strong); background: var(--legacy-paper);
  border: 1px solid var(--legacy-fill-cool); outline-offset: 2px;
}
.graph-node { display: grid; gap: 3px; width: 126px; height: 48px; align-content: center; padding: 0 8px; border-radius: 11px; }
.graph-node span { font-size: 11px; color: var(--legacy-ink-soft); }
.graph-node strong, .graph-edge { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.graph-node.is-origin, .graph-edge[aria-pressed="true"], .graph-node[aria-pressed="true"] {
  background: var(--legacy-emerald-pale); border-color: var(--legacy-ink-soft);
}
.graph-edge { max-width: 110px; padding: 4px 6px; border-radius: 12px; font-size: 11px; }
.graph-bar {
  display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 4px 10px;
  padding: 6px 12px; border-top: 1px solid var(--legacy-fill-cool); font-size: 12px; color: var(--legacy-ink-soft);
}
.graph-controls { display: flex; align-items: center; gap: 4px; }
.graph-controls output { min-width: 3.4em; text-align: center; }
</style>
