const labels = Object.freeze({
  pending: '待审批', waiting: '等待前一级', approved: '已批准', rejected: '已驳回', withdrawn: '已撤回',
  cancelled: '已取消', skipped: '无需审批',
})

export function stateLabel(status) {
  return Object.hasOwn(labels, status) ? labels[status] : '状态待核对'
}

const steps = { department: '部门一审', finance: '财务复核', central: '公司统一审批' }
const yuan = new Intl.NumberFormat('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const timestamp = new Intl.DateTimeFormat('zh-CN', { dateStyle: 'medium', timeStyle: 'short', hour12: false })

export function expenseStepLabel(step) {
  return step ? Object.hasOwn(steps, step.scope) ? steps[step.scope] : `第 ${step.sequence} 级` : ''
}

export function handledStepLabel(step) {
  return expenseStepLabel(step) + (step.status === 'approved' ? '已通过' : stateLabel(step.status))
}

export function expenseAmount(amount) {
  return amount != null && String(amount).trim() && Number.isFinite(Number(amount)) ? yuan.format(Number(amount)) : '—'
}

export function expenseTime(value) {
  if (!value) return ''
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '' : timestamp.format(date)
}

export function decimalAmount(value, { allowZero = false } = {}) {
  const amount = String(value).trim()
  if (!/^\d{1,12}(?:\.\d{1,2})?$/.test(amount) || (!allowZero && !/[1-9]/.test(amount))) return ''
  return amount
}

export function expenseFormBody(form, idempotencyKey) {
  const amount = decimalAmount(form.amount)
  const expenseType = form.expense_type.trim()
  const city = form.city?.trim()
  const purpose = form.description.trim()
  const description = city && purpose ? '发生城市：' + city + '。' + purpose : purpose
  if (description.length > 1000) return null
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
export function readPendingExpense(username) {
  try {
    const raw = sessionStorage.getItem('eb_expense_pending_' + username)
    if (!raw) return null
    if (/^[a-f0-9]{32}$/i.test(raw)) return { key: raw, fields: null }
    const saved = JSON.parse(raw)
    if (!/^[a-f0-9]{32}$/i.test(saved?.key)) return null
    const fields = saved.fields
    if (fields && ['amount', 'expense_type', 'expense_date', 'description'].every(key => typeof fields[key] === 'string')) {
      return { key: saved.key, fields }
    }
    return { key: saved.key, fields: null }
  } catch {
    return null
  }
}

export function savePendingExpense(username, value) {
  try {
    const key = 'eb_expense_pending_' + username
    if (value) sessionStorage.setItem(key, JSON.stringify(value))
    else sessionStorage.removeItem(key)
  } catch {}
}

export function clearPendingExpenseFields(username) {
  const previous = username && readPendingExpense(username)
  if (previous?.fields) savePendingExpense(username, { key: previous.key, fields: null })
}
