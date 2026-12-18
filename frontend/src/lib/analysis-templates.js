// Original question outlines informed by Tableau Pulse and Qlik dashboard examples.
// https://help.tableau.com/current/online/en-us/pulse_explore_metrics.htm
// https://www.qlik.com/us/dashboard-examples/dashboard-reporting
const scope = '请注明文件版本、时间和单位，缺少信息时请说明，不编造数值。'
export const ANALYSIS_TEMPLATES = [
  { id: 'overview', label: '经营概览', description: '快速看清经营情况，了解哪些业务贡献较多。', query: '请总结主要经营数据和各项占比，不同单位请分开统计。' + scope },
  { id: 'breakdown', label: '分组对比', description: '对比不同部门、项目或产品，找出差距。', query: '请按部门、项目或产品分组对比，指出差距最大的两组。' + scope },
  { id: 'trend', label: '趋势分析', description: '看看一段时间内，哪些数据在上升或下降。', query: '请分析变化趋势，找出变化最大的时段。有日期和可比数据时请画出趋势图。' + scope },
  { id: 'budget', label: '费用与预算', description: '核对实际支出，找出超出预算的费用。', query: '请对比实际支出与预算，列出超支金额和比例。没有预算时只汇总支出。' + scope },
  { id: 'anomaly', label: '异常核查', description: '找出可能有误的记录，了解该从哪里查起。', query: '请列出明显异常的记录、判断依据和核查建议，区分事实和推测。' + scope },
  { id: 'quality', label: '数据质量', description: '检查数据是否完整，有没有缺项或重复。', query: '请统计有多少行、多少列，哪些地方缺失或重复，会影响哪些分析？' + scope },
]
