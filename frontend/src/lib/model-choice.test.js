import { it, expect } from 'vitest'
import { adoptBackendSession, backendSessionMessages, activeId, messages, sessions, newSession, switchSession, modelChoice, syncActive, resetSessions } from './sessions'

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

it('restores the actual route as answer metadata without creating an unknown task', () => {
  const restored = backendSessionMessages({ messages: [
    { role: 'user', content: '问候', steps: [{ type: 'chat_model', choice: 'auto', name: 'small:1b' }] },
    { role: 'assistant', content: '你好' },
    { role: 'user', content: '分析', steps: [{ type: 'chat_model', choice: 'large:8b', name: 'large:8b' }] },
    { role: 'assistant', content: '分析结果', steps: [{ tool: 'data', status: 'done' }] },
  ] })
  expect(restored.messages[0].steps).toEqual([])
  expect(restored.messages[1].modelRoute).toBe('small:1b')
  expect(restored.messages[3].modelRoute).toBe('large:8b')
  expect(restored.messages[3].steps).toEqual([{ tool: 'data', status: 'done' }])
  adoptBackendSession('model-history', restored.messages)
  expect(modelChoice.value).toBe('large:8b')
  resetSessions()
})
