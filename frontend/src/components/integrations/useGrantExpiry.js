import {onBeforeUnmount, onMounted, ref, watch} from 'vue'

// A draft can remain open beyond a grant's deadline. Schedule only the next
// transition. The server rechecks the grant for every real operation.
export function useGrantExpiry(rows) {
  const now = ref(Date.now())
  let timeout
  function schedule() {
    clearTimeout(timeout)
    now.value = Date.now()
    let next = Infinity
    for (const row of rows()) {
      const end = Date.parse(row.expires_at)
      if (end > now.value) next = Math.min(next, end)
    }
    if (Number.isFinite(next)) timeout = setTimeout(schedule, Math.min(2_147_483_647, next - now.value))
  }
  watch(rows, schedule, {immediate:true})
  onMounted(() => window.addEventListener('focus', schedule))
  onBeforeUnmount(() => {
    clearTimeout(timeout)
    window.removeEventListener('focus', schedule)
  })
  return row => !(Date.parse(row.expires_at) > now.value)
}
