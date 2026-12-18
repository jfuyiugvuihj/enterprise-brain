// Prefill only explicit, unambiguous values. The user reviews the regular form.
export function expenseDraft(text) {
  const line = text.trim()
  const dates = [...line.matchAll(/(?<!\d)(20\d\d)[年./-](\d{1,2})[月./-](\d{1,2})(?!\d)日?/g)]
  let expense_date = ''
  if (dates.length === 1) {
    const [, y, m, d] = dates[0]
    const iso = [y, m.padStart(2, '0'), d.padStart(2, '0')].join('-')
    if (new Date(Date.UTC(+y, +m - 1, +d)).toISOString().startsWith(iso)) expense_date = iso
  }
  const prices = [...line.matchAll(/(?<![-−\d.])(?<!\d,)(?:[¥￥]\s*\d+(?:\.\d+)?\s*元?|\d+(?:\.\d+)?\s*元)(?![\d.])/g)]
  const amount = prices.length === 1 && !/\d[,，]\d{3}|\d\s*[-~至]\s*\d+(?:\.\d+)?元|[万千百]\s*元|外币|美元|日元|欧元|港元/.test(line)
    ? prices[0][0].replace(/[￥¥元\s]/g, '') : ''
  const types = [...new Set(line.match(/住宿费|市内交通费|交通费|餐饮费|餐费|差旅费|办公费|业务招待费|招待费|通讯费|培训费/g))]
  const expense_type = types.length === 1 ? types[0] : ''
  const city = line.match(/(?:城市|地点)[：:]?([\u4e00-\u9fa5]{2,9})(?=[\s，,。；;]|$)/)?.[1] || ''
  const description = line.split(/(?:用途|事由)[：:]/).at(-1).trim()
  return { amount, expense_date, expense_type, description, city }
}

export function storedExpenseDraft(username) {
  if (!username) return null
  try {
    const value = JSON.parse(sessionStorage.getItem('eb_expense_draft_' + username))
    if (value?.expires > Date.now() && typeof value.source === 'string' && Array.isArray(value.files)
        && ['city','amount','expense_date','expense_type','description'].every(k => typeof value.fields?.[k] === 'string')) return value
  } catch {}
  return null
}

export function storeExpenseDraft(username, value) {
  if (!username) return false
  try {
    const key = 'eb_expense_draft_' + username
    if (value) sessionStorage.setItem(key, JSON.stringify({ ...value, expires: Date.now() + 86400000 }))
    else sessionStorage.removeItem(key)
    return true
  } catch { return false }
}
