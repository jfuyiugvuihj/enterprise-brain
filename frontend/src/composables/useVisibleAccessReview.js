import { onActivated, onDeactivated, onMounted, onUnmounted } from 'vue'

// A second browser window may stay visible while a colleague changes sharing.
// Check only views with live selections, without re-running a search on each tick.
export function useVisibleAccessReview(enabled, check) {
  let timer
  function start() {
    if (timer || typeof document === 'undefined') return
    timer = setInterval(() => {
      if (!document.hidden && enabled()) check()
    }, 15000)
  }
  function stop() {
    clearInterval(timer)
    timer = null
  }
  onActivated(start)
  onMounted(start)
  onDeactivated(stop)
  onUnmounted(stop)
}
