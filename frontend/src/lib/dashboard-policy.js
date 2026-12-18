const lodging = /住宿|酒店|宾馆/
const travel = /差旅|出差/
const policy = /制度|办法|细则|标准|规定|政策/
const compact = value => String(value || '').replace(/\s/g, '').toLowerCase()

export function policyFiles(documents) {
  return documents.filter(({ filename }) => policy.test(filename) && (lodging.test(filename) || travel.test(filename)))
}

export function suggestionsFor(query, metrics, documents) {
  const q = compact(query)
  if (!q) return []
  const stay = lodging.test(q) || '住宿'.startsWith(q)
  const trip = travel.test(q) || ['差旅', '出差'].some(word => word.startsWith(q))
  const rules = metrics.flatMap(metric => {
    const label = metric.metric_name
    const name = compact(label)
    const rank = name === q ? 0 : name.startsWith(q) ? 1 : name.includes(q) ? 2
      : (stay && lodging.test(name)) || (trip && travel.test(name)) ? 3 : -1
    return rank < 0 ? [] : [{ kind: 'rule', category: '规则', label, rank, id: metric.provenance?.definition_id }]
  }).sort((a, b) => a.rank - b.rank)
  const files = documents.filter(item => {
    if (!policy.test(item.filename)) return false
    return compact(item.filename).includes(q) || ((stay || trip) && (travel.test(item.filename) || lodging.test(item.filename)))
  }).map(file => ({ kind: 'document', label: file.filename, category: '制度原文', file }))
  const prompt = stay && q.length <= 5 ? '出差住宿每人每晚能报多少？'
    : /[?？]$|多少|怎么|如何/.test(q) ? query.trim() : '请说明“' + query.trim() + '”的适用条件和依据。'
  return [...rules.slice(0, 2), ...files.slice(0, 2), { kind: 'ask', category: '提问', label: prompt },
    ...rules.slice(2), ...files.slice(2)]
}

// 别名可能与另一条规则的正式名称重合。优先使用当前用户能查看的明确名称。
export function resolveMetric(question, metrics, response, selectedId) {
  const q = compact(question)
  const exact = metrics.filter(item => compact(item.metric_name) === q)
  let chosen = exact.find(item => selectedId && item.provenance?.definition_id === selectedId) || exact[0]
  if (!chosen && travel.test(q) && !lodging.test(q) && lodging.test(response.context?.metric_name)) {
    chosen = metrics.find(item => item.metric_id === 'expense.travel.total')
    if (!chosen) return {}
  }
  if (!chosen && !response.context && lodging.test(q)) {
    chosen = metrics.find(item => item.metric_id === 'expense.accommodation.standard')
  }
  return chosen ? { context: chosen, provenance: chosen.provenance, definition_source: chosen.provenance?.source } : response
}

function dateKey(y, m, d) {
  const date = new Date(Date.UTC(+y, +m - 1, +d))
  if (date.getUTCFullYear() !== +y || date.getUTCMonth() !== +m - 1 || date.getUTCDate() !== +d) return ''
  return date.toISOString().slice(0, 10)
}

export function expensePeriod(question, today = new Date()) {
  const q = compact(question)
  const dates = [...q.matchAll(/(?:(\d{4})[年./-])?(\d{1,2})[月./-](?:(\d{1,2})[日号]?)?/g)]
  if (dates.length > 1 || /去年|上月|上个?月|前月|往年|明年|昨天|前天|明天|季度|上周|上星期/.test(q)) return null
  if (!dates.length) {
    if (/\d[年月日号]|[一二三四五六七八九十]月/.test(q)) return null
    const current = dateKey(today.getFullYear(), today.getMonth() + 1, today.getDate())
    return { start: current, end: current, label: '今天 ' + current }
  }
  const [, year = today.getFullYear(), month, day] = dates[0]
  const start = dateKey(year, month, day || 1)
  const end = day ? start : dateKey(year, month, new Date(Date.UTC(year, +month, 0)).getUTCDate())
  return start && end ? { start, end, label: day ? start : start.slice(0, 7) } : null
}

function datedClause(text) {
  // 保留同一句里省略「住宿」的第二个城市，不拆金额，也不拼接其它费用。
  const parts = text.split(/(?<=[。！？])|[\r\n]+/).map(line => line.trim()).filter(Boolean)
  const dates = parts.filter(line => /^(适用日期|适用期间|生效日期)[：:]/.test(line))
  if (dates.length !== 1) return null
  const date = dates[0]
  const bounds = compact(date).match(/^[^：:]+[：:](\d{4})[年./-](\d{1,2})[月./-](\d{1,2})日?(?:(?:至|到|~|—)(\d{4})[年./-](\d{1,2})[月./-](\d{1,2})日?|起(?:生效|执行|施行)?)。?$/)
  if (!bounds) return null
  const start = dateKey(...bounds.slice(1, 4))
  const end = bounds[4] ? dateKey(...bounds.slice(4, 7)) : '9999-12-31'
  if (!start || !end || end < start) return null
  const clauses = parts.filter(line => lodging.test(line) && /每晚|上限|最高|元/.test(line))
  const excerpt = clauses.length && clauses.every(line => !/交通|餐补|伙食/.test(line)) ? clauses.join('\n') : ''
  return { start, end, date, excerpt }
}

export function selectPolicy(period, previews) {
  const scoped = previews.map(item => ({ ...item, clause: !item.truncated && item.text ? datedClause(item.text) : null }))
  if (scoped.some(item => !item.clause && scoped.some(other => other.filename === item.filename && other.clause))) {
    return { notice: '有版本的适用日期不明确，请先打开原文核对。' }
  }
  const matches = scoped.filter(({ clause }) => clause && clause.start <= period.end && clause.end >= period.start)
  if (matches.length > 1) return { notice: '多份制度或版本的日期重叠，请先核对适用范围。' }
  const hit = matches[0]
  if (!hit) return { notice: '没有找到明确适用于 ' + period.label + ' 的住宿标准，请检查日期或查看原文。' }
  if (hit.clause.start > period.start || hit.clause.end < period.end) return { notice: '这个月的制度有变化，请补充具体日期。' }
  if (!hit.clause.excerpt) return { notice: '暂时无法单独识别住宿条款，请查看原文。' }
  return {
    match: hit,
    notice: scoped.some(item => !item.clause) ? '另有制度未标明适用期，请核对适用范围。' : '',
  }
}
