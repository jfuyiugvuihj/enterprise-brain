import { onMounted, onUnmounted } from 'vue'

// A tab may become visible without a focus event (especially after mobile task switching).
// Coalesce paired focus/visibility events and allow a new check on the next departure.
export function usePageReturn(recheck) {
  let seen = false
  const away = () => { seen = false }
  const back = () => {
    if (document.hidden) return away()
    if (seen) return
    seen = true
    recheck()
  }
  onMounted(() => {
    if (typeof window === 'undefined' || typeof document === 'undefined') return
    window.addEventListener('focus', back)
    window.addEventListener('blur', away)
    document.addEventListener('visibilitychange', back)
  })
  onUnmounted(() => {
    if (typeof window === 'undefined' || typeof document === 'undefined') return
    window.removeEventListener('focus', back)
    window.removeEventListener('blur', away)
    document.removeEventListener('visibilitychange', back)
  })
}
