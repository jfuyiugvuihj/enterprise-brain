import { onMounted, onBeforeUnmount } from 'vue'

// Only signal that something changed. Each tab must read its own authorized records.
const topic = 'eb-approval-changed'
const sender = Math.random().toString(36)
export function announceApprovalUpdate() {
  if (typeof window === 'undefined') return
  window.dispatchEvent(new Event(topic))
  if (!window.BroadcastChannel) return
  try {
    const channel = new window.BroadcastChannel(topic)
    channel.postMessage({ sender })
    channel.close()
  } catch { /* Shared channels can be unavailable in restricted contexts. */ }
}

export function useApprovalUpdates(refresh, { local = false } = {}) {
  let channel
  const update = () => refresh()
  onMounted(() => {
    if (local) window.addEventListener(topic, update)
    if (!window.BroadcastChannel) return
    try {
      channel = new window.BroadcastChannel(topic)
      channel.onmessage = event => {
        if (event.data?.sender && event.data.sender !== sender) update()
      }
    } catch { /* Manual refresh remains available. */ }
  })
  onBeforeUnmount(() => {
    if (local) window.removeEventListener(topic, update)
    channel?.close()
  })
}
