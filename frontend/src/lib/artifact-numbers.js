import { computed, nextTick, onDeactivated, ref, shallowRef, watch } from 'vue'
import { http } from './http'

export function useArtifactNumbers(id) {
  const marks = shallowRef([])
  const selected = ref(0)
  const active = shallowRef(null)
  const state = ref('')
  const revision = ref(0)
  let trigger
  function close() {
    const element = trigger
    active.value = null
    trigger = null
    nextTick(() => element?.isConnected && element.focus({ preventScroll: true }))
  }
  onDeactivated(close)
  watch([id, revision], async ([key], _, clean) => {
    const controller = new AbortController()
    clean(() => controller.abort())
    selected.value = 0
    active.value = null
    marks.value = []
    state.value = ''
    if (!key) return
    state.value = 'loading'
    try {
      const { data } = await http.get('/artifacts/' + encodeURIComponent(key) + '/numbers', { signal: controller.signal })
      if (controller.signal.aborted) return
      marks.value = data.marks || []
      state.value = marks.value.length ? 'ready' : 'none'
    } catch (e) {
      if (!controller.signal.aborted) state.value = [401,403,404,409].includes(e.response?.status) ? 'none' : 'error'
    }
  }, { immediate: true })
  const current = computed(() => marks.value[selected.value])
  function open(mark, event) {
    if (!mark) return
    selected.value = marks.value.indexOf(mark)
    trigger = event.currentTarget
    active.value = mark.target
  }
  function retry() { revision.value++ }
  return { marks, selected, active, current, state, open, close, retry }
}

export function description(mark) {
  const t = mark.target
  if (t.kind === 'record') return `第 ${mark.page} 页 · 明细第 ${t.label} 条 · ${t.field} · ${t.shown}`
  const title = { total: '合计', mean: '平均值', count: '记录数', share: '占比', first: '首周', last: '末周',
    delta: '变化', change: '变化幅度', receipt: '金额' }[t.kind] || ''
  return [mark.page && '第 ' + mark.page + ' 页', t.label || t.field, title, t.shown].filter(Boolean).join(' · ')
}

export function regionStyle(mark) {
  const [x, y, width, height] = mark.box || [0, 0, 1, 1]
  const [x0, y0, x1, y1] = mark.region
  const pct = n => n * 100 + '%'
  if (mark.shape === 'pie') {
    return { left: pct(x), top: pct(y), width: pct(width), height: pct(height),
      clipPath: 'polygon(' + mark.region.map(([a,b]) => pct(a) + ' ' + pct(b)).join(',') + ')' }
  }
  const pos = { left: pct(x + x0 * width), top: pct(y + y0 * height) }
  if (mark.shape !== 'line') {
    pos.width = pct((x1-x0)*width)
    pos.height = pct((y1-y0)*height)
  }
  return pos
}
