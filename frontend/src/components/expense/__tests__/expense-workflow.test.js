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
