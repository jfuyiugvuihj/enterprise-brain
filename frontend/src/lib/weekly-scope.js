// Only repeat conditions the table reader can parse unambiguously. Never use
// the observed date span, the answer text, or a model's suggested filter.
export function weeklyScope(rows) {
  const scopes = rows.map(row => row.result?.analysis_scope)
  const scope = scopes[0]
  if (!scope?.filter || scopes.some(item => item?.filter !== scope.filter || item?.period !== scope.period
    || item?.period_kind !== scope.period_kind || item?.sheet !== scope.sheet)) return null
  if (scope.filter === '未指定分类筛选' && scope.period_kind === 'observed') return ''
  const match = /^实际筛选：(.+)；筛选前 \d+ 行，筛选后 \d+ 行。$/.exec(scope.filter)
  if (!match) return null
  const conditions = match[1].split('；')
  const parts = []
  if (scope.period_kind === 'requested') {
    const date = /^(\d{4}-\d\d(?:-\d\d(?: 至 \d{4}-\d\d-\d\d)?)?)（([\p{L}\d_]{1,30})）$/u.exec(scope.period)
    if (!date || conditions.shift() !== scope.period) return null
    parts.push(date[2] + '为' + date[1])
  } else if (scope.period_kind !== 'observed') return null
  for (const condition of conditions) {
    const group = /^([\p{L}\d_]{1,30}?)(仅包含|排除)([\p{L}\d_.、-]{1,90})$/u.exec(condition)
    if (group) {
      const values = group[3].split('、')
      if (values.some(v => !v)) return null
      parts.push((group[2] === '排除' ? '排除' : '只统计') + group[1] + '为' + values.map(v => '「' + v + '」').join('、'))
    } else if (/^[\p{L}\d_（()）]{1,32}(?:>=|<=|==|>|<|大于|小于|不低于|不超过|至少|至多|超过|低于|高于|等于)[-+]?\d+(?:\.\d+)?(?:万元|千元|亿元|美元|元|%|％|万|千|亿|人|笔|条|件)?$/u.test(condition)) {
      parts.push(condition)
    } else return null
  }
  return parts.join('；') || null
}

export function conflictsWithScope(question) {
  return /(?:\d{4}\s*[-年/]|[一二三四五六七八九十\d]+月|[上本下去今](?:个?月|周|年|季度)|全表|所有记录|全部数据|取消筛选|更改范围|改为|改成|不限|排除|只看|[仅只](?:统计|计算|包含|保留|分析|汇总)|不含|[<>＝=]|大于|小于|不低于|不超过|至少|至多|超过|低于|高于|等于)/.test(question)
}
