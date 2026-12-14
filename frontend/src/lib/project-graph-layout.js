// Put immediate sources before the selected object and immediate users after it.
// A node reached by several paths gets the position of its first shortest path.
export function layoutProjectGraph(origin, nodes, edges, width, compact) {
  const neighbors = new Map(nodes.map(node => [node.key, []]))
  for (const { source, target } of edges) {
    neighbors.get(source)?.push([target, 1])
    neighbors.get(target)?.push([source, -1])
  }
  const distances = new Map([[origin.key, 0]])
  const queue = [origin.key]
  for (let index = 0; index < queue.length; index += 1) {
    const from = queue[index]
    const distance = distances.get(from)
    for (const [key, direction] of neighbors.get(from) || []) {
      if (distances.has(key) || !neighbors.has(key)) continue
      distances.set(key, distance + (Math.sign(distance) || direction))
      queue.push(key)
    }
  }

  const positions = new Map()
  const columnWidth = width / 3
  const cardWidth = compact ? Math.min(300, Math.max(100, width - 72)) : Math.min(184, columnWidth - 84)
  const ordered = nodes.filter(node => distances.has(node.key))
    .sort((a, b) => distances.get(a.key) - distances.get(b.key))
  if (compact) {
    ordered.forEach((node, index) => positions.set(node.key, { ...node, x: 0, y: 54 + index * 134 }))
    return { positions, cardWidth, height: Math.max(120, ordered.length * 134 - 26) }
  }

  const columns = new Map()
  for (const node of ordered) {
    const index = distances.get(node.key)
    if (!columns.has(index)) columns.set(index, [])
    columns.get(index).push(node)
  }
  for (const [column, items] of columns) {
    items.forEach((node, index) => positions.set(node.key, {
      ...node, x: column * columnWidth, y: (index - (items.length - 1) / 2) * 100,
    }))
  }
  return { positions, cardWidth }
}

export function routeRelationship(source, target, cardWidth, viewportWidth, compact, index, count, occupied = []) {
  const halfHeight = 36
  const halfWidth = cardWidth / 2
  const lane = index - (count - 1) / 2
  if (source.key === target.key) {
    const x = source.x + (compact ? halfWidth - 50 : halfWidth + 29)
    const y = source.y - halfHeight - 21 - index * 22
    return { x, y, path: `M ${source.x} ${source.y - halfHeight} Q ${x} ${y - 28} ${x} ${y} L ${source.x + halfWidth - 8} ${source.y - halfHeight}` }
  }
  if (compact) {
    const direction = Math.sign(target.y - source.y)
    const start = source.y + halfHeight * direction
    const end = target.y - halfHeight * direction
    const y = (start + end) / 2
    if (Math.abs(target.y - source.y) <= 134) {
      const x = Math.max(-73, Math.min(73, lane * 78))
      return { x, y, path: `M 0 ${start} L ${x} ${y} L 0 ${end}` }
    }
    const side = (index % 2 === 0 ? 1 : -1) * direction
    const rail = side * (viewportWidth / 2 - 13)
    const x = side * Math.max(35, halfWidth - 32)
    return { x, y: start + 24 * direction, path: `M 0 ${start} L 0 ${start + 16 * direction} H ${rail} V ${end} H 0 L 0 ${end + 1 * direction}` }
  }

  const dx = target.x - source.x
  if (!dx) {
    const direction = Math.sign(target.y - source.y)
    const y = (source.y + target.y) / 2
    const x = source.x + halfWidth + 16 + lane * 20
    return { x, y, path: `M ${source.x} ${source.y + halfHeight * direction} Q ${x + 50} ${y} ${target.x} ${target.y - halfHeight * direction}` }
  }
  const direction = Math.sign(dx)
  const start = source.x + halfWidth * direction
  const end = target.x - halfWidth * direction
  const middle = (start + end) / 2 + lane * 17
  const y = (source.y + target.y) / 2
  const detour = Math.abs(dx) > viewportWidth / 3 + 1
  const laneY = detour ? Math.min(source.y, target.y) - 52 : y
  const labelX = middle
  // Separate converging (or diverging) branches. Merely centring on the
  // destination stacks every incoming edge's button over the same point.
  const midpoint = laneY + lane * 34
  let labelY = midpoint
  for (let step = 1; occupied.some(p => Math.abs(p.x - labelX) < 110 && Math.abs(p.y - labelY) < 33); step++) {
    labelY = midpoint + Math.ceil(step / 2) * (step % 2 ? -34 : 34)
  }
  return {
    x: labelX, y: labelY,
    path: detour
      ? `M ${start} ${source.y} H ${start + direction * 18} V ${labelY} H ${end - direction * 18} V ${target.y} H ${end}`
      : `M ${start} ${source.y} C ${middle} ${source.y} ${start} ${labelY} ${middle} ${labelY} S ${middle} ${target.y} ${end} ${target.y}`,
  }
}
