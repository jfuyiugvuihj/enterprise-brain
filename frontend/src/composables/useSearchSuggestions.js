import { ref, shallowRef, watch } from 'vue'

// Only the latest term and filter combination may update the visible list.
export function useSearchSuggestions(query, dependencies, fetchItems) {
  const active = ref(false)
  const items = shallowRef([])
  const status = ref('')
  const more = ref(false)
  watch([active, query, ...dependencies], ([open, value], previous, onCleanup) => {
    items.value = []
    status.value = ''
    more.value = false
    const term = value.trim()
    if (!open || !term) return
    status.value = '正在查找…'
    const controller = new AbortController()
    const timer = setTimeout(async () => {
      try {
        const result = await fetchItems(term, controller.signal)
        if (controller.signal.aborted) return
        items.value = result.items || []
        more.value = Boolean(result.more)
        status.value = result.status || ''
      } catch (error) {
        if (controller.signal.aborted) return
        status.value = error.code === 'ECONNABORTED'
          ? '查找超时，可直接查找或稍后重试。'
          : '暂时无法读取建议，请直接查找或稍后重试。'
      }
    }, 220)
    onCleanup(() => {
      clearTimeout(timer)
      controller.abort()
    })
  })
  return { active, items, status, more }
}

export function sortSuggestions(items, term) {
  const q = term.trim().toLowerCase()
  function rank(item) {
    const label = item.label.toLowerCase()
    return label === q ? 0 : label.startsWith(q) ? 1 : item.alias ? 2 : 3
  }
  return items.sort((a, b) => rank(a) - rank(b))
}
