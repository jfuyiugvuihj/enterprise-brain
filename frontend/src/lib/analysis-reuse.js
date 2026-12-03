const fieldNames = value => (Array.isArray(value) ? value : [])
  .map(field => typeof field === 'string' ? field : field?.name || field?.column)
  .filter(name => typeof name === 'string' && name.length)

const ISO_DAY = /\b\d{4}-\d{2}-\d{2}\b/g
const DAY_MS = 86400000
const dateStamp = value => Date.parse(`${value}T00:00:00Z`)
const asDate = stamp => new Date(stamp).toISOString().slice(0, 10)

export function nextWeekPeriod(record) {
  const question = record?.parameters?.query || ''
  const dates = [...question.matchAll(ISO_DAY)]
  const period = (record?.result?.analysis_scope?.period || '').match(/^(\d{4}-\d{2}-\d{2}) 至 (\d{4}-\d{2}-\d{2})(?:（|$)/)
  if (record?.status !== 'completed' || !period || dates.length !== 2) return null
  const [first, last] = dates
  if (first[0] !== period[1] || last[0] !== period[2]
      || !/^\s*(?:至|到|~|～|—|–|-)\s*$/.test(question.slice(first.index + first[0].length, last.index))) return null
  const end = dateStamp(last[0])
  if (end - dateStamp(first[0]) !== 6 * DAY_MS) return null
  const nextEnd = asDate(end + 7 * DAY_MS)
  if (nextEnd.length !== 10) return null
  return { start: asDate(end + DAY_MS), end: nextEnd, first: first.index, last: last.index }
}

export function weeklyQuestion(question, period, start) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(start)) return null
  const stamp = dateStamp(start)
  if (!Number.isFinite(stamp) || asDate(stamp) !== start) return null
  const end = asDate(stamp + 6 * DAY_MS)
  if (end.length !== 10 || end < start) return null
  return { start, end, question: question.slice(0, period.first) + start
    + question.slice(period.first + 10, period.last) + end + question.slice(period.last + 10) }
}

export function analysisReuseDraft(record, preview) {
  if (record?.status !== 'completed') throw new Error('只能复用已完成的计算')
  const question = record?.parameters?.query
  if (typeof question !== 'string' || !question.trim()) throw new Error('原计算没有可复用的问题')
  const filename = record?.parameters?.filename
  if (!filename || filename !== preview?.filename) throw new Error('只能复用同名数据文件的其他版本')
  if (!preview?.version_id) throw new Error('当前数据版本未提供版本标识')

  const expected = fieldNames(record?.result?.columns)
  const required = expected.length ? expected : fieldNames(record?.result?.analysis_scope?.units)
  if (!required.length) throw new Error('旧计算未记录可核对字段，无法验证复用')
  const available = new Set(fieldNames(preview?.profile?.columns || preview?.columns))
  if (!available.size) throw new Error('当前数据版本没有可核对字段')
  const missing = required.find(name => !available.has(name))
  if (missing) throw new Error(`当前数据版本缺少字段「${missing}」，无法复用`)

  const draft = { question, filename, version_id: preview.version_id }
  const originalBinding = record?.parameters?.metric_binding
  const originalDefinitionId = record?.metric_definition_id || originalBinding?.definition_id
  if (record?.metric_definition_id || originalBinding) {
    const reuse = preview?.reuse
    const binding = reuse?.metric_binding
    const calculationRunId = record?.calculation_run_id
    if (!calculationRunId || reuse?.calculation_run_id !== calculationRunId
        || !binding || typeof binding !== 'object'
        || typeof reuse?.metric_binding_sha256 !== 'string' || !reuse.metric_binding_sha256.trim()
        || !originalDefinitionId || binding.definition_id !== originalDefinitionId) {
      throw new Error('原指标口径未能完整核对，无法复用')
    }
    draft.metric_binding = binding
    draft.metric_binding_sha256 = reuse.metric_binding_sha256
  }
  return draft
}
