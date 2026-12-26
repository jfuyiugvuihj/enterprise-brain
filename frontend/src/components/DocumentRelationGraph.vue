<script setup>
import { UiButton } from './ui'
import { computed, shallowRef, useId, useTemplateRef, watch } from 'vue'
import { ArrowDownRight, FileText, Minus, Plus, RotateCcw } from 'lucide-vue-next'
import { useGraphViewport } from '../composables/useGraphViewport'

const props = defineProps({
  filename: { type: String, required: true },
  rows: { type: Array, required: true },
})
const emit = defineEmits(['open-document', 'open-evidence'])
const viewport = useTemplateRef('viewport')
const {
  width, height, transform, percent, canZoomIn, canZoomOut, dragging,
  zoomIn, zoomOut, reset, wheel, start, move, stop, isClick,
} = useGraphViewport(viewport)
const arrow = `relation-arrow-${useId()}`
const selected = shallowRef(null)
const page = shallowRef(0)
const PAGE_SIZE = 8

const groups = computed(() => {
  const byName = new Map()
  for (const row of props.rows) {
    const incoming = row.role === 'target'
    const self = row.role === 'both'
    const name = self ? props.filename : incoming ? row.leftTarget : row.rightTarget
    if (!name) continue
    const version = incoming ? row.leftVersion : row.rightVersion
    const key = self ? '' : JSON.stringify([name.replace(/\s+/gu, '').toLowerCase(), version])
    const label = version ? '第 ' + version + ' 版 · ' + name : name
    const open = incoming ? row.leftOpen : row.rightOpen
    if (!byName.has(key)) byName.set(key, { key, name: label, version, open, rows: [], incoming: false, outgoing: false })
    const group = byName.get(key)
    group.rows.push({
      ...row,
      subject: incoming ? label : props.filename,
      object: incoming ? props.filename : label,
    })
    group.incoming ||= incoming
    group.outgoing ||= !incoming
  }
  return [...byName.values()]
})
const pageCount = computed(() => Math.max(1, Math.ceil(groups.value.length / PAGE_SIZE)))
const spokes = computed(() => {
  const slice = groups.value.slice(page.value * PAGE_SIZE, (page.value + 1) * PAGE_SIZE)
  const radiusX = Math.min(342, Math.max(68, width.value / 2 - 66))
  const radiusY = Math.max(100, height.value / 2 - 66)
  const angleStep = 2 * Math.PI / slice.length
  return slice.map((group, index) => {
    const angle = -Math.PI / 2 + angleStep * index
    const x = Math.cos(angle) * radiusX
    const y = Math.sin(angle) * radiusY
    const distance = Math.hypot(x, y)
    const compact = width.value < 450
    const ratio = y > 50 ? 0.64 : compact && Math.abs(x) > 40 ? 0.44 : 0.56
    return {
      ...group,
      x, y,
      startX: x * 36 / distance,
      startY: y * 36 / distance,
      endX: x * (1 - 26 / distance),
      endY: y * (1 - 26 / distance),
      labelX: x * ratio,
      labelY: y * ratio + (compact && y > 36 && Math.abs(x) > 40 ? 10 : 0),
      label: group.rows.length === 1 ? group.rows[0].linkWord : `${group.rows.length} 条关系`,
    }
  })
})
const chosen = computed(() => spokes.value.find(spoke => spoke.key === selected.value) || null)

watch(() => props.filename, () => setPage(0))
watch(pageCount, count => {
  if (page.value >= count) setPage(count - 1)
})

function setPage(index) {
  page.value = index
  selected.value = null
  reset()
}

function select(spoke, event) {
  if (isClick(event)) selected.value = spoke.key
}

function activate(spoke, event) {
  if (!isClick(event)) return
  if (spoke.open) emit('open-document', spoke.open, spoke.version ? { version: spoke.version } : null)
  else selected.value = spoke.key
}

function edgeLabel(spoke) {
  if (spoke.rows.length !== 1) return `查看 ${spoke.name} 的 ${spoke.rows.length} 条关系`
  const row = spoke.rows[0]
  return `关系：${row.subject} ${row.linkWord} ${row.object}`
}

function locate(x, y) {
  return { left: `${x}px`, top: `${y}px` }
}
</script>

<template>
  <div class="relation-graph">
    <div
      ref="viewport"
      class="graph-canvas"
      :class="{ 'is-dragging': dragging }"
      role="group"
      aria-label="关系图画布"
      @wheel.prevent="wheel"
      @pointerdown="start"
      @pointermove="move"
      @pointerup="stop"
      @pointercancel="stop"
      @lostpointercapture="stop"
    >
      <div class="graph-scene" :style="{ transform }">
        <svg class="graph-links" aria-hidden="true" width="1" height="1">
          <defs>
            <marker :id="arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
              <path d="M 0 0 L 8 4 L 0 8 Z" fill="context-stroke" />
            </marker>
          </defs>
          <circle class="graph-halo" cx="0" cy="0" r="43" />
          <line
            v-for="spoke in spokes"
            :key="spoke.key"
            :class="{ 'is-active': chosen?.key === spoke.key }"
            :x1="spoke.startX"
            :y1="spoke.startY"
            :x2="spoke.endX"
            :y2="spoke.endY"
            :marker-start="spoke.incoming ? 'url(#' + arrow + ')' : undefined"
            :marker-end="spoke.outgoing ? 'url(#' + arrow + ')' : undefined"
          />
        </svg>
        <div class="graph-node center-node">
          <FileText :size="22" aria-hidden="true" />
          <span class="node-name" :title="filename">{{ filename }}</span>
        </div>
        <template v-for="spoke in spokes" :key="spoke.key">
          <UiButton custom-layout
            type="button"
            class="graph-node"
            :class="{ 'document-node': spoke.open, 'is-active': chosen?.key === spoke.key, 'is-above': spoke.y < -24 }"
            :style="locate(spoke.x, spoke.y)"
            :aria-label="spoke.open ? '打开《' + spoke.name + '》' : '查看《' + spoke.name + '》的关系'"
            @click="activate(spoke, $event)"
          >
            <FileText v-if="spoke.open" :size="16" aria-hidden="true" />
            <span v-else class="entity-dot" aria-hidden="true" />
            <span class="node-name" :title="spoke.name">{{ spoke.name }}</span>
          </UiButton>
          <UiButton custom-layout
            type="button"
            class="graph-edge"
            :style="locate(spoke.labelX, spoke.labelY)"
            :aria-label="edgeLabel(spoke)"
            :aria-pressed="chosen?.key === spoke.key"
            :title="edgeLabel(spoke)"
            @click="select(spoke, $event)"
          >{{ spoke.label }}</UiButton>
        </template>
      </div>
    </div>

    <div class="graph-bar">
      <span class="graph-hint">点连线查看核实依据</span>
      <div v-if="pageCount > 1" class="graph-controls" aria-label="关系分页" role="group">
        <UiButton custom-layout type="button" :disabled="page === 0" @click="setPage(page - 1)">上一组</UiButton>
        <span>{{ page + 1 }} / {{ pageCount }}</span>
        <UiButton custom-layout type="button" :disabled="page + 1 === pageCount" @click="setPage(page + 1)">下一组</UiButton>
      </div>
      <div class="graph-controls" aria-label="缩放关系图" role="group">
        <UiButton custom-layout type="button" aria-label="缩小" :disabled="!canZoomOut" @click="zoomOut"><Minus :size="16" /></UiButton>
        <output aria-label="缩放比例">{{ percent }}</output>
        <UiButton custom-layout type="button" aria-label="放大" :disabled="!canZoomIn" @click="zoomIn"><Plus :size="16" /></UiButton>
        <UiButton custom-layout type="button" aria-label="复位" title="复位" @click="reset"><RotateCcw :size="16" /></UiButton>
      </div>
    </div>

    <div v-if="chosen" class="graph-evidence" aria-live="polite">
      <div v-for="row in chosen.rows" :key="row.rowKey" class="evidence-row">
        <strong>{{ row.subject }} · {{ row.linkWord }} · {{ row.object }}</strong>
        <p v-if="row.proofOpen">
          {{ row.proofOpen }}<template v-if="row.proofVersion"> · 版本 {{ row.proofVersion }}</template>
          <template v-if="row.proofSection"> · {{ row.proofSection }}</template>
        </p>
        <p v-else>核实依据在当前资料目录中不可用。</p>
        <UiButton custom-layout
          v-if="row.proofOpen && row.proofVersion"
          type="button"
          class="evidence-link"
          @click="emit('open-evidence', row)"
        >查看核实原文 <ArrowDownRight :size="14" aria-hidden="true" /></UiButton>
      </div>
    </div>
  </div>
</template>

<style scoped>
.relation-graph {
  color: var(--text-1);
  background: var(--surface-1);
  border: 1px solid var(--border-2);
  border-radius: var(--radius-md);
  overflow: hidden;
}

.graph-canvas {
  position: relative;
  height: clamp(320px, 55vh, 480px);
  overflow: hidden;
  cursor: grab;
  touch-action: none;
  user-select: none;
  background: radial-gradient(circle, var(--border-2) 1px, transparent 1px) center / 18px 18px, var(--surface-0);
}

.graph-canvas.is-dragging { cursor: grabbing; }
.graph-scene, .graph-links { position: absolute; overflow: visible; }
.graph-scene { top: 50%; left: 50%; transform-origin: 0 0; }
.graph-links { top: 0; left: 0; pointer-events: none; }
.graph-halo { fill: color-mix(in srgb, var(--accent) 10%, transparent); stroke: var(--border-2); }
.graph-links line { stroke: var(--text-3); stroke-width: 1.4; }
.graph-links line.is-active { stroke: var(--accent-hover); stroke-width: 2; }

.graph-node, .graph-edge {
  position: absolute;
  transform: translate(-50%, -50%);
}

.graph-node {
  --node-accent: var(--violet);

  display: grid;
  width: 44px;
  height: 44px;
  padding: 0;
  place-items: center;
  border: 1px solid color-mix(in srgb, var(--node-accent) 45%, var(--surface-2));
  border-radius: 50%;
  color: var(--node-accent);
  background: color-mix(in srgb, var(--node-accent) 13%, var(--surface-2));
}

button.graph-node, .graph-edge, .graph-controls button, .evidence-link { cursor: pointer; }
.graph-node.document-node { --node-accent: var(--cyan); }
.graph-node.is-active, button.graph-node:hover { border-color: var(--node-accent); }
.graph-node.center-node {
  width: 64px;
  height: 64px;
  color: var(--text-invert);
  background: var(--accent);
  border-color: var(--accent-hover);
}

.entity-dot { width: 9px; height: 9px; border-radius: 50%; background: currentcolor; }
.node-name {
  position: absolute;
  top: calc(100% + 6px);
  left: 50%;
  width: max-content;
  max-width: 130px;
  overflow: hidden;
  transform: translateX(-50%);
  color: var(--text-1);
  font-size: 12px;
  text-overflow: ellipsis;
  text-shadow: 0 1px 3px var(--surface-0);
  white-space: nowrap;
}

.graph-node.is-above .node-name { top: auto; bottom: calc(100% + 6px); }
.center-node .node-name { max-width: 190px; font-weight: 650; }

.graph-edge {
  max-width: 125px;
  overflow: hidden;
  padding: 3px 8px;
  border: 1px solid var(--border-2);
  border-radius: 999px;
  color: var(--text-2);
  background: var(--surface-1);
  font-family: inherit;
  font-size: 11px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.graph-edge:hover, .graph-edge[aria-pressed='true'] { color: var(--accent-hover); border-color: var(--accent); }
.graph-bar, .graph-controls { display: flex; align-items: center; gap: 8px; }
.graph-bar { flex-wrap: wrap; justify-content: space-between; padding: 10px 12px; border-top: 1px solid var(--border-1); }
.graph-hint, .graph-controls, .evidence-row p { font-size: 12px; color: var(--text-2); }
.graph-controls:last-child { margin-left: auto; }
.graph-controls output { min-width: 44px; text-align: center; font-variant-numeric: tabular-nums; }
.graph-controls button {
  display: inline-grid;
  min-width: 36px;
  min-height: 36px;
  padding: 0 8px;
  place-items: center;
  border: 1px solid var(--border-2);
  border-radius: var(--radius-sm);
  color: var(--text-1);
  background: var(--surface-2);
  font: inherit;
}

.graph-controls button:hover:not(:disabled) { background: var(--surface-3); }
.graph-controls button:disabled { opacity: 0.45; cursor: default; }
.graph-evidence { padding: 0 12px 12px; font-size: 13px; }
.evidence-row { padding: 10px 0; overflow-wrap: anywhere; border-top: 1px solid var(--border-1); }
.evidence-row p { margin: 5px 0; }
.evidence-link {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 5px 0;
  border: 0;
  color: var(--accent-hover);
  background: transparent;
  font: inherit;
}

.graph-node:focus-visible, .graph-edge:focus-visible,
.graph-controls button:focus-visible, .evidence-link:focus-visible { outline: 2px solid var(--accent-hover); outline-offset: 2px; }

@media (max-width: 600px) {
  .graph-edge { max-width: 75px; }
  .node-name { max-width: 100px; }
  .graph-controls button { min-width: 44px; min-height: 44px; }
}
</style>
