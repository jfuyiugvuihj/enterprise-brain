import { expenseDraft } from '../../../lib/expense-intake'
import { describe, expect, it } from 'vitest'
import { expenseFormBody, requestDecisionBody, stateLabel } from '../../../lib/expense-workflow'

describe('expense workflow request form', () => {
  it('submits the amount as entered and omits any caller-supplied approver or department', () => {
    const body = expenseFormBody({ amount: '100.10', expense_type: ' 交通 ', expense_date: '2026-12-08',
      description: '  东区拜访  ', department: 'another-department', first_approver: 'untrusted' }, 'unique-key')
    expect(body).toEqual({ amount: '100.10', expense_type: '交通', expense_date: '2026-12-08',
      description: '东区拜访', idempotency_key: 'unique-key' })
    expect(expenseFormBody({ ...body, amount: '100.101' }, 'unique-key')).toBeNull()
  })

  it('allows only the current step and requires an explanation to reject', () => {
    const request = { current_step: 2, status: 'pending', can_decide: true }
    expect(requestDecisionBody(request, 'reject', ' 缺少凭证 ')).toEqual({
      decision: 'reject', expected_step: 2, note: '缺少凭证',
    })
    expect(requestDecisionBody(request, 'reject', ' ')).toBeNull()
    expect(requestDecisionBody({ ...request, can_decide: false }, 'approve', '')).toBeNull()
    expect(stateLabel('waiting')).toBe('等待前一级')
  })
})

describe('assistant expense intake', () => {
  it('carries the reviewed city, date and amount, preserving the specific expense type', () => {
    const fields = expenseDraft('2026年12月8日 城市：上海 市内交通费92元 用途：现场复测')
    expect(fields).toEqual({ amount: '92', expense_date: '2026-12-08', city: '上海',
      expense_type: '市内交通费', description: '现场复测' })
    expect(expenseFormBody({ ...fields, city: '北京', amount: '80' }, 'key'))
      .toMatchObject({ amount: '80', description: '发生城市：北京。现场复测' })
  })
  it('keeps ambiguous sums, currency, dates and expense types for the author to fill', () => {
    const draft = expenseDraft('2026-02-30 住宿费100元、交通费20元')
    expect(draft).toMatchObject({ amount: '', expense_date: '', expense_type: '' })
    for (const text of ['1,600元', '9美元', '￥100.999元', '300至600元', '-100元']) {
      expect(expenseFormBody(expenseDraft('2026-11-11 住宿费' + text), 'abc')).toBeNull()
    }
  })
})
