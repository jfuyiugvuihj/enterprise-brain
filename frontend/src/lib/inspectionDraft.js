import { emptyRuleForm } from './alerts'

// Only transfer verified inputs. The visible answer may include numbers from other tables.
export function fromCalculation(rows) {
  if (rows.length !== 1) return null
  const [{status, parameters:p, result, dataset_version_id:version}] = rows
  const scope = result?.analysis_scope
  if (status !== 'completed' || p?.operation !== 'analyze_data' || !version || !p.filename
      || p.metric_binding || result?.metric_result || !Number.isInteger(scope?.rows) || scope.rows < 1 || scope?.units?.length !== 1
      || !['requested','observed'].includes(scope.period_kind) || !p.query) return null
  const metric = scope.units[0].column
  const stats = result.numeric_statistics?.find(col => col.name === metric)
  if (!metric || !Number.isFinite(stats?.sum) || stats.missing !== 0) return null
  // Keep the original query for named sheets and category filters. For a simple
  // date selection show the precise column and dates instead of the entire prompt.
  const period = scope.period_kind === 'requested' && scope.period?.match(/^(\d{4}-\d\d(?:-\d\d)?(?: 至 \d{4}-\d\d-\d\d)?)（([^（）]+)）$/)
  const singleDateFilter = period && scope.filter?.startsWith('实际筛选：' + scope.period + '；筛选前 ')
  const query = scope.sheet !== '单表' ? p.query : singleDateFilter ? period[2] + ' ' + period[1]
    : scope.filter === '未指定分类筛选' && scope.period_kind === 'observed' ? '' : p.query
  return {
    title:'来自本次分析', version,
    detail: metric + '合计 ' + stats.sum + '，共 ' + scope.rows + ' 条。默认超过本次合计时提醒，可修改。',
    form: { ...emptyRuleForm(), name: (period ? period[1] + ' ' : '') + metric + '合计巡检',
      metric, dataFilename:p.filename, checkMode:'total', query, weeklyTrend:/按周|各周|每周|逐周|周趋势/.test(p.query), threshold:String(stats.sum) },
  }
}

export function fromRule(item) {
  const o = item.options
  if (!o.data_filename || o.metric_reference || !item.metric || !Number.isFinite(Number(item.thresholdText))
      || (o.version_policy === 'fixed' && !o.version_id)) return null
  return {
    title:'使用已有任务的设置', detail:'原任务“' + item.name + '”保持不变。请重新核对提醒接收人。',
    version:o.version_policy === 'fixed' ? o.version_id : '',
    form:{ ...emptyRuleForm(), name:item.name + '（副本）', dataFilename:o.data_filename, metric:item.metric,
      threshold:item.thresholdText, op:item.op, interval:o.interval_minutes ?? 5, checkMode:o.check_mode || 'total',
      groupBy:o.group_by || '', query:o.query || '', comparePrevious:!!o.compare_previous, compareYear:!!o.compare_year, weeklyTrend:!!o.weekly_trend,
      maxAgeDays:o.max_age_days || '', versionPolicy:o.version_policy || 'follow_latest' },
  }
}

