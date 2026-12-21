import { it, expect } from 'vitest'
import { activeId, messages, sessions, newSession, switchSession, modelChoice, syncActive, resetSessions } from './sessions'

it('isolates manual and automatic choices without adding blank sessions', () => {
  resetSessions()
  newSession()
  const first = activeId.value
  expect(modelChoice.value).toBe('')
  modelChoice.value = 'qwen2.5:14b'
  syncActive()
  expect(sessions.value).toHaveLength(0)
  messages.value = [{ role: 'user', content: '你好' }]
  newSession()
  expect(modelChoice.value).toBe('')
  const second = activeId.value
  modelChoice.value = 'auto'
  messages.value = [{ role: 'user', content: '分析' }]
  switchSession(first)
  expect(modelChoice.value).toBe('qwen2.5:14b')
  switchSession(second)
  expect(modelChoice.value).toBe('auto')
  resetSessions()
  expect(modelChoice.value).toBe('')
})
