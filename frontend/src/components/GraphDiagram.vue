<script setup>
import { computed, useId } from 'vue'

const props = defineProps({
  relations: { type: Array, required: true },
  selectedId: { type: String, default: '' },
})
const emit = defineEmits(['select'])
const arrowId = useId()
const nodeWidth = 130
const nodeHeight = 44
const compact = (value, size) => Array.from(value).length > size
  ? Array.from(value).slice(0, size - 1).join('') + '…'
  : value

function boundary(node, point) {
  const dx = point.x - node.x
  const dy = point.y - node.y
  const scale = 1 / Math.max(Math.abs(dx) / (nodeWidth / 2), Math.abs(dy) / (nodeHeight / 2))
  return { x: node.x + dx * scale, y: node.y + dy * scale }
}

function edgeGeometry(source, target, offset) {
  if (source === target) {
    const { x, y } = source
    const bend = 54 + offset * 30
    return {
      path: `M ${x - 34} ${y - 22} C ${x - 91} ${y - bend}, ${x + 91} ${y - bend}, ${x + 34} ${y - 22}`,
      label: { x, y: y - (bend * 0.75 + 5.5) },
    }
  }
  const dx = target.x - source.x
  const dy = target.y - source.y
  const distance = Math.hypot(dx, dy)
  const curve = {
    x: (source.x + target.x) / 2 - offset * dy / distance,
    y: (source.y + target.y) / 2 + offset * dx / distance,
  }
  const start = boundary(source, curve)
  const end = boundary(target, curve)
  return {
    path: `M ${start.x} ${start.y} Q ${curve.x} ${curve.y} ${end.x} ${end.y}`,
    label: { x: (start.x + 2 * curve.x + end.x) / 4, y: (start.y + 2 * curve.y + end.y) / 4 },
  }
}

const diagrams = computed(() => {
  const nodes = new Map()
  function nodeFor(raw, fallback) {
    const name = String(raw || '').trim()
    const key = name ? `entity:${name}` : `missing:${fallback}`
    if (!nodes.has(key)) nodes.set(key, { key, name: name || '未填写名称', edges: [] })
    return nodes.get(key)
  }
  for (const row of props.relations) {
    const source = nodeFor(row.source_entity, `${row.relation_id}:source`)
    const target = nodeFor(row.target, `${row.relation_id}:target`)
    const edge = { source, target, row }
    source.edges.push(edge)
    if (target !== source) target.edges.push(edge)
  }

  const remaining = new Set(nodes.values())
  const components = []
  while (remaining.size) {
    const first = remaining.values().next().value
    const group = [first]
    const edges = new Set()
    remaining.delete(first)
    for (const node of group) {
      for (const edge of node.edges) {
        edges.add(edge)
        const neighbour = edge.source === node ? edge.target : edge.source
        if (remaining.delete(neighbour)) group.push(neighbour)
      }
    }
    const pairs = new Map()
    const order = new Map(group.map((node, index) => [node, index]))
    for (const edge of edges) {
      const endpoints = [order.get(edge.source), order.get(edge.target)].sort((a, b) => a - b)
      const key = endpoints.join(':')
      if (!pairs.has(key)) pairs.set(key, [])
      pairs.get(key).push(edge)
    }
    const maxParallel = Math.max(...Array.from(pairs.values(), pair => pair.length))
    const nodeCount = group.length
    const radial = nodeCount > 2
    const width = radial ? Math.max(440, nodeCount * 64) : 434
    const extraHeight = Math.max(0, maxParallel - 2) * 34
    const height = (radial ? Math.max(300, nodeCount * 48) : 160) + extraHeight
    group.forEach((node, index) => {
      const angle = index * 2 * Math.PI / nodeCount - Math.PI / 2
      node.x = radial ? width / 2 + (width / 2 - 83) * Math.cos(angle) : nodeCount === 1 ? width / 2 : 83 + index * (width - 166)
      node.y = radial ? height / 2 + (height / 2 - 67) * Math.sin(angle) : height / 2 + (nodeCount === 1 ? 22 : 0)
    })
    const arrows = Array.from(pairs.values()).flatMap(pair => pair.map(({ source, target, row }, index) => {
      const sign = order.get(source) < order.get(target) ? 1 : -1
      const offset = source === target ? index : (index - (pair.length - 1) / 2) * 56 * sign
      const name = row.relation || '未填写关系'
      const label = compact(name, 9)
      return {
        ...edgeGeometry(source, target, offset), labelText: label,
        labelWidth: Math.max(42, Array.from(label).length * 12 + 14),
        name: `${source.name}，${name}，${target.name}`, id: row.relation_id,
      }
    }))
    components.push({ nodes: group, arrows, width, height, key: first.key })
  }
  return components
})
</script>

<template>
  <div class="graph-diagrams">
    <div v-for="(diagram, index) in diagrams" :key="diagram.key" class="graph-viewport">
      <svg class="graph-canvas" :class="{ 'graph-canvas--wide': diagram.nodes.length > 6 }" :viewBox="`0 0 ${diagram.width} ${diagram.height}`"
        :style="{ width: `${diagram.width}px` }" :aria-label="`关系图 ${index + 1}`" data-testid="graph-canvas">
        <defs>
          <marker :id="`${arrowId}-${index}`" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">
            <path d="M 0 0 L 10 5 L 0 10 z" fill="context-stroke" />
          </marker>
        </defs>
        <g v-for="edge in diagram.arrows" :key="edge.id" class="graph-edge"
          :class="{ selected: selectedId === edge.id }" role="button" tabindex="0"
          :aria-label="edge.name" :aria-pressed="selectedId === edge.id" data-testid="graph-edge"
          @click="emit('select', edge.id)" @keydown.enter.prevent="emit('select', edge.id)"
          @keydown.space.prevent="emit('select', edge.id)">
          <title>{{ edge.name }}</title>
          <path class="edge-touch" :d="edge.path" />
          <path class="edge-line" :d="edge.path" :marker-end="`url(#${arrowId}-${index})`" />
          <rect class="edge-label" :x="edge.label.x - edge.labelWidth / 2" :y="edge.label.y - 14"
            :width="edge.labelWidth" height="28" rx="10" />
          <text class="edge-name" :x="edge.label.x" :y="edge.label.y">{{ edge.labelText }}</text>
        </g>
        <g v-for="node in diagram.nodes" :key="node.key" class="graph-node"
          :transform="`translate(${node.x} ${node.y})`" data-testid="graph-node">
          <title>{{ node.name }}</title>
          <rect :x="-nodeWidth / 2" :y="-nodeHeight / 2" :width="nodeWidth" :height="nodeHeight" rx="10" />
          <text text-anchor="middle" dominant-baseline="central">{{ compact(node.name, 9) }}</text>
        </g>
      </svg>
    </div>
  </div>
</template>

<style scoped>
.graph-diagrams {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 420px), 1fr));
  align-items: start;
  gap: 12px;
}

.graph-viewport {
  display: grid;
  justify-items: center;
  min-width: 0;
  overflow: auto;
  border: 1px solid var(--line, #dbe5ee);
  border-radius: 12px;
  background-color: #f7fafc;
  background-image: radial-gradient(#dbe5ee 1px, transparent 1px);
  background-size: 18px 18px;
}

.graph-canvas { display: block; max-width: 100%; height: auto; font-family: inherit; }
.graph-canvas--wide { max-width: none; justify-self: start; }
.graph-node rect { fill: #fff; stroke: #90add0; stroke-width: 1.5; }
.graph-node text { fill: #183453; font-size: 13px; font-weight: 650; }
.graph-edge { cursor: pointer; }
.edge-touch { fill: none; stroke: transparent; stroke-width: 22; }
.edge-line { fill: none; stroke: #52789e; stroke-width: 2; }
.edge-label { fill: #edf4fb; stroke: #bbd0e5; }
.edge-name { fill: #183453; font-size: 12px; text-anchor: middle; dominant-baseline: central; }
.graph-edge:is(:hover, :focus-visible, .selected) .edge-line { stroke: #174fae; stroke-width: 3; }
.graph-edge:is(:hover, :focus-visible, .selected) .edge-label { fill: #dceaff; stroke: #174fae; stroke-width: 2; }
</style>
