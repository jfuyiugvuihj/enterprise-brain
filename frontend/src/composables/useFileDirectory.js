import { computed, ref, watch } from 'vue'
import { fileAccessLabel } from '../lib/file-access'

export function useFileDirectory(source, query, classification, describe = () => '') {
  const order = ref('')
  const page = ref(1)
  const size = 20
  const date = row => String(row.modified_at || row.created_at || '').slice(0, 10)
  const results = computed(() => {
    const terms = query.value.toLowerCase().trim().split(/\s+/)
    const matches = terms[0] ? source.value.filter(row => {
      const text = [row.filename, date(row), fileAccessLabel(row), describe(row)].join(' ').toLowerCase()
      return terms.every(term => text.includes(term))
    }) : source.value
    if (!order.value) return matches
    const sorted = [...matches]
    if (order.value === 'name') return sorted.sort((a, b) => a.filename.localeCompare(b.filename, 'zh-CN', { numeric: true }))
    return sorted.sort((a, b) => {
      const x = Date.parse(a.modified_at || a.created_at)
      const y = Date.parse(b.modified_at || b.created_at)
      if (!Number.isFinite(x) || !Number.isFinite(y)) return Number.isFinite(y) - Number.isFinite(x)
      return order.value === 'oldest' ? x - y : y - x
    })
  })
  const pages = computed(() => Math.max(1, Math.ceil(results.value.length / size)))
  const rows = computed(() => results.value.slice((page.value - 1) * size, page.value * size))
  watch([order, query, classification], () => { page.value = 1 })
  watch(pages, n => { page.value = Math.min(n, page.value) })
  function reset() {
    order.value = query.value = classification.value = ''
    page.value = 1
  }
  function reveal(filename) {
    const index = results.value.findIndex(row => row.filename === filename)
    if (index < 0) return false
    page.value = Math.floor(index / size) + 1
    return true
  }
  return { results, rows, order, page, pages, date, reset, reveal }
}
