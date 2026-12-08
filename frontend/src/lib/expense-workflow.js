const labels = Object.freeze({
  pending: '待审批', waiting: '等待前一级', approved: '已批准', rejected: '已驳回', withdrawn: '已撤回',
  cancelled: '已取消', skipped: '无需审批',
})

export function stateLabel(status) {
  return Object.hasOwn(labels, status) ? labels[status] : '状态待核对'
}

export function decimalAmount(value, { allowZero = false } = {}) {
  const amount = String(value).trim()
  if (!/^\d{1,12}(?:\.\d{1,2})?$/.test(amount) || (!allowZero && !/[1-9]/.test(amount))) return ''
  return amount
}

export function expenseFormBody(form, idempotencyKey) {
  const amount = decimalAmount(form.amount)
  const expenseType = form.expense_type.trim()
  const description = form.description.trim()
  if (!amount || !expenseType || !form.expense_date || !description) return null
  return { amount, expense_type: expenseType, expense_date: form.expense_date, description, idempotency_key: idempotencyKey }
}

export function requestDecisionBody(request, decision, note) {
  const cleanNote = note.trim()
  const withdrawing = decision === 'withdraw'
  if (request.status !== 'pending' || !Number.isInteger(request.current_step)
      || !(withdrawing ? request.can_withdraw : request.can_decide)
      || !['approve', 'reject', 'withdraw'].includes(decision)
      || (decision === 'reject' && !cleanNote)) return null
  const body = { expected_step: request.current_step, note: cleanNote }
  return withdrawing ? body : { ...body, decision }
}
