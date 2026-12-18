// Display the stored formula without changing the calculation or report snapshot.
export function metricWording(value) {
  const text = String(value || '').trim()
  const pair = text.match(/^SUM\((.+?)\)\s*([-\/])\s*SUM\((.+)\)$/i)
  if (pair) return '“' + pair[1] + '”合计' + (pair[2] === '-' ? '减去' : '除以') + '“' + pair[3] + '”合计'
  const simple = text.match(/^(SUM|MEAN|AVG|COUNT)\((.+)\)$/i)
  if (!simple) return text
  const field = '“' + simple[2] + '”'
  switch (simple[1].toUpperCase()) {
    case 'COUNT': return simple[2] === '*' ? '统计记录总数' : '统计' + field + '有值的记录数'
    case 'SUM': return '将' + field + '相加'
    default: return '计算' + field + '的平均值'
  }
}
