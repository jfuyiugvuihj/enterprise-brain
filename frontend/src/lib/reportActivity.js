import { computed, shallowRef } from 'vue'
import { reportDownloadIds } from './artifacts'

const active = shallowRef(new Map())
const latest = shallowRef(null)

export const reportActivity = computed(() => {
  const last = Array.from(active.value.values()).at(-1)
  return last ? { ...last, count: active.value.size } : latest.value
})

export function reportApprovalInProgress(sessionId) {
  return active.value.has(String(sessionId || ''))
}

function resultPhase(result, content) {
  const terminal = result?.state?.terminal
  if (terminal === 'cancelled') return 'cancelled'
  if (terminal === 'failed' && result.state.errorCode !== 'storage_unavailable') return 'failed'
  if (result?.stopped === 'hitl' || result?.state?.awaitingHitl) return 'review'
  if (terminal === 'completed') {
    return reportDownloadIds(content).length === 1 ? 'ready' : 'completed'
  }
  return 'unknown'
}

export function beginReportApproval(sessionId) {
  const key = String(sessionId || '')
  if (!key || active.value.has(key)) return null
  const entry = { sessionId: key, phase: 'running' }
  active.value = new Map(active.value).set(key, entry)
  return {
    finish(result, content = '') {
      // A late response after logout must not update the next user's workspace.
      if (active.value.get(key) !== entry) return
      const remaining = new Map(active.value)
      remaining.delete(key)
      active.value = remaining
      const phase = resultPhase(result, content)
      latest.value = { sessionId: key, phase, ...(phase === 'ready' ? { artifactId: reportDownloadIds(content)[0] } : {}) }
    },
  }
}

export function dismissReportActivity() {
  latest.value = null
}

export function resetReportActivity() {
  active.value = new Map()
  dismissReportActivity()
}
