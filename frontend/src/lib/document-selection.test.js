import { describe, it, expect } from 'vitest'
import { documentQuestion, documentNamesFromQuestion, normalizeDocumentNames } from './document-selection'
import { activeId, activeDataFilename, backendSessionMessages, adoptBackendSession, newSession, referenceDocuments, resetSessions, restoreActive, syncActive, titleOf } from './sessions'

describe('selected document scope', () => {
  it('uses the actual question as title without dropping the selected files from the conversation', () => {
    const docs = ['【澄川验收】差旅费用管理办法.txt', '补充说明.pdf']
    const first = { role: 'user', content: documentQuestion('12 月 8 日上海住宿能报多少？', docs) }
    expect(titleOf([first])).toBe('12 月 8 日上海住宿能报多少？')
    expect(documentNamesFromQuestion(first.content)).toEqual(docs)
    expect(titleOf([{ role: 'user', content: '查看《制度》' }])).toBe('查看《制度》')
  })
  it('restores a queued turn from server history without inventing or duplicating an answer', () => {
    const question = { role: 'user', content: '排队分析', steps: [{ type: 'queue_receipt', request_id: 'queued-task' }] }
    const pending = backendSessionMessages({ messages: [question] }).messages
    expect(pending).toHaveLength(2)
    expect(pending[1]).toMatchObject({ role: 'assistant', content: '', queue: { requestId: 'queued-task' } })
    const notice = { role: 'assistant', content: '本轮在「📋 导出报告」前等待你确认，确认后才会执行，目前尚未产出回答内容。' }
    const restored = backendSessionMessages({ messages: [question, notice] })
    expect(restored.turnIds).toBe(true)
    expect(restored.messages).toHaveLength(2)
    expect(restored.messages[1]).toMatchObject({
      role: 'assistant', content: '', requestId: 'queued-task', mid: 'backend-queue-queued-task',
      queue: { requestId: 'queued-task', status: 'awaiting_approval' },
    })
    expect(backendSessionMessages({ messages: [notice] }).turnIds).toBe(false)
    const completed = backendSessionMessages({
      messages: [question, notice, { role: 'assistant', content: '实际结果' }],
    }).messages
    expect(completed).toHaveLength(3)
    expect(completed[1].queue).toBeUndefined()
    expect(completed[2].content).toBe('实际结果')
    expect(backendSessionMessages({ messages: [{ ...question, answer_withheld: true }] }).messages).toHaveLength(1)
    expect(backendSessionMessages({ messages: [question, { ...notice, answer_withheld: true }] }).messages[1].queue)
      .toBeUndefined()
  })
  it('restores the joint selection from authorized server history in a new browser', () => {
    resetSessions()
    const read = backendSessionMessages({ messages: [{ role: 'assistant', content: '200，单位未标注',
      task_selection: { dataFilename: '费用.csv', documentFilenames: ['制度.pdf'] } }] })
    adoptBackendSession('joint-task', read.messages)
    expect(activeDataFilename.value).toBe('费用.csv')
    expect(referenceDocuments.value).toEqual(['制度.pdf'])
  })
  it('keeps a withheld document out of the next turn in new and returning browsers', () => {
    const question = { role: 'user', content: documentQuestion('制度是什么？', ['旧制度.pdf']) }
    const withheld = backendSessionMessages({ messages: [question, {
      role: 'assistant', content: '回答已不在你当前的可见范围内', answer_withheld: true,
    }] }).messages
    resetSessions()
    adoptBackendSession('returning-browser', [question])
    expect(referenceDocuments.value).toEqual(['旧制度.pdf'])
    adoptBackendSession('returning-browser', withheld)
    expect(referenceDocuments.value).toEqual([])
    restoreActive('returning-browser')
    expect(referenceDocuments.value).toEqual([])
    resetSessions()
    adoptBackendSession('new-browser', withheld)
    expect(referenceDocuments.value).toEqual([])
  })
  it('keeps every selected file in an exclusive question and restores it from server history', () => {
    const names = ['制度.pdf', '明细.csv']
    const question = documentQuestion('比较两份资料', names)
    expect(question).toBe('仅依据以下文件《制度.pdf》《明细.csv》回答：\n比较两份资料')
    expect(documentNamesFromQuestion(question)).toEqual(names)
  })
  it('does not duplicate scope on follow-up or retain a removed file', () => {
    const old = documentQuestion('说明差异', ['制度.pdf', '明细.csv'])
    expect(documentQuestion(old, ['明细.csv'])).toBe(documentQuestion('说明差异', ['明细.csv']))
    expect(documentQuestion(old, [])).toBe('说明差异')
  })
  it('deduplicates names and leaves a freely typed question intact', () => {
    expect(normalizeDocumentNames([' A.pdf ', 'A.pdf', '', null, 'B.txt'])).toEqual(['A.pdf', 'B.txt'])
    expect(documentQuestion('请根据《其他.pdf》回答', [])).toBe('请根据《其他.pdf》回答')
    expect(documentNamesFromQuestion('请根据《其他.pdf》回答')).toEqual([])
  })
  it('keeps selection per task and does not revive explicitly cleared history', () => {
    resetSessions()
    adoptBackendSession('selected-task', [{ role: 'user', content: documentQuestion('比较', ['A.pdf', 'B.pdf']) }])
    expect(referenceDocuments.value).toEqual(['A.pdf', 'B.pdf'])
    referenceDocuments.value = ['B.pdf']
    syncActive()
    newSession()
    expect(referenceDocuments.value).toEqual([])
    activeId.value = 'selected-task'
    restoreActive('selected-task')
    expect(referenceDocuments.value).toEqual(['B.pdf'])
    referenceDocuments.value = []
    syncActive()
    adoptBackendSession('selected-task', [{ role: 'user', content: documentQuestion('比较', ['A.pdf', 'B.pdf']) }])
    expect(referenceDocuments.value).toEqual([])
    resetSessions()
  })
})
