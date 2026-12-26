import { computed, onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'

const MIN_ZOOM = 0.4
const MAX_ZOOM = 3

export function useGraphViewport(viewport) {
  const width = shallowRef(0)
  const height = shallowRef(0)
  const zoom = shallowRef(1)
  const offset = ref({ x: 0, y: 0 })
  const dragging = shallowRef(false)
  const pointers = new Map()
  let resizeObserver
  let lastTouchDragEnd = -Infinity

  const transform = computed(() => `translate(${offset.value.x}px, ${offset.value.y}px) scale(${zoom.value})`)
  const percent = computed(() => `${Math.round(zoom.value * 100)}%`)
  const canZoomIn = computed(() => zoom.value < MAX_ZOOM)
  const canZoomOut = computed(() => zoom.value > MIN_ZOOM)

  function moveBy(x, y) {
    offset.value = { x: offset.value.x + x, y: offset.value.y + y }
  }

  function zoomAt(next, x = 0, y = 0) {
    const scale = Math.max(MIN_ZOOM, Math.min(MAX_ZOOM, next))
    const ratio = scale / zoom.value
    offset.value = {
      x: x - (x - offset.value.x) * ratio,
      y: y - (y - offset.value.y) * ratio,
    }
    zoom.value = scale
  }

  function reset() {
    offset.value = { x: 0, y: 0 }
    zoom.value = 1
  }

  function position(event) {
    const rect = viewport.value.getBoundingClientRect()
    return {
      x: event.clientX - rect.left - rect.width / 2,
      y: event.clientY - rect.top - rect.height / 2,
    }
  }

  function wheel(event) {
    const point = position(event)
    const unit = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? height.value : 1
    zoomAt(zoom.value * Math.exp(-event.deltaY * unit * 0.0016), point.x, point.y)
  }

  function start(event) {
    if (event.button !== 0 || (event.pointerType === 'mouse' && event.target.closest('button'))) return
    if (!pointers.size) lastTouchDragEnd = -Infinity
    pointers.set(event.pointerId, position(event))
    if (event.pointerType === 'mouse') viewport.value.setPointerCapture(event.pointerId)
  }

  function move(event) {
    const previous = pointers.get(event.pointerId)
    if (!previous) return
    const point = position(event)
    const dx = point.x - previous.x
    const dy = point.y - previous.y
    if (!dragging.value && pointers.size === 1 && Math.hypot(dx, dy) < 5) return
    dragging.value = true
    pointers.set(event.pointerId, point)

    const other = [...pointers].find(([id]) => id !== event.pointerId)?.[1]
    if (!other) {
      moveBy(dx, dy)
      return
    }
    const priorDistance = Math.max(1, Math.hypot(previous.x - other.x, previous.y - other.y))
    const currentDistance = Math.hypot(point.x - other.x, point.y - other.y)
    zoomAt(zoom.value * currentDistance / priorDistance, (previous.x + other.x) / 2, (previous.y + other.y) / 2)
    moveBy(dx / 2, dy / 2)
  }

  function stop(event) {
    if (!pointers.delete(event.pointerId) || pointers.size) return
    if (dragging.value && event.pointerType !== 'mouse') lastTouchDragEnd = performance.now()
    dragging.value = false
  }

  function isClick(event) {
    return event.detail === 0 || event.pointerType === 'mouse' || (!dragging.value && performance.now() - lastTouchDragEnd > 220)
  }

  let resizeFrame
  onMounted(() => {
    resizeObserver = new ResizeObserver(([entry]) => {
      if (!entry.contentRect.width) return
      // Compact mode changes the observed height. Apply the new layout next frame.
      cancelAnimationFrame(resizeFrame)
      resizeFrame = requestAnimationFrame(() => {
        width.value = entry.contentRect.width
        height.value = entry.contentRect.height
      })
    })
    resizeObserver.observe(viewport.value)
  })
  onBeforeUnmount(() => {
    resizeObserver?.disconnect()
    cancelAnimationFrame(resizeFrame)
  })

  return {
    width, height, transform, percent, canZoomIn, canZoomOut, dragging,
    zoomIn: () => zoomAt(zoom.value * 1.25),
    zoomOut: () => zoomAt(zoom.value / 1.25),
    reset, wheel, start, move, stop, isClick,
  }
}
