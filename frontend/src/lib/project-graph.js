export const projectGraphKinds = {
  document: '资料',
  dataset: '数据版本',
  metric: '计算规则',
  calculation: '计算记录',
  rule: '告警规则',
  alert: '告警',
  report: '报告',
  department: '部门',
  role: '角色',
  user: '人员',
  project: '项目',
  customer: '客户',
  expense: '费用单据',
}

export function projectGraphVersionLabel(node) {
  if (!node.version) return ''
  const builtin = /^semantic-registry-v(\d+)$/.exec(node.version)
  if (node.kind === 'metric' && builtin) return '内置规则 · 第 ' + builtin[1] + ' 版'
  const shortVersion = node.kind === 'dataset' && /:v(\d+)$/.exec(node.version)?.[1]
  return '版本 ' + (shortVersion || node.version)
}

export function projectGraphNodeLabel(node) {
  return [node.label, projectGraphKinds[node.kind], projectGraphVersionLabel(node)].filter(Boolean).join(' · ')
}

export function relationshipEndpointLabel(node, other) {
  if (!node?.version || node.label !== other?.label) return node?.label
  return node.label + '（' + projectGraphVersionLabel(node) + '）'
}

const relationLabels = {
  defines_metric: '定义规则',
  uses_metric: '使用规则',
}

const evidenceLabels = {
  '计算记录保存的指标口径版本': '这次计算使用的规则版本',
  '规则配置登记的指标口径版本': '告警规则设置时选用的计算规则版本',
  '已授权的告警观测记录保存的指标口径版本': '该次告警检查使用的计算规则版本',
  '报告登记的计算保存的指标口径版本': '生成报告时使用的计算规则版本',
}

export const projectGraphRelationLabel = (relation, label) => relationLabels[relation] || label
const reviewLabels = {
  pending: '待审批', waiting: '未开始', approved: '已批准', rejected: '已驳回',
  withdrawn: '申请人已撤回', skipped: '无需处理',
}
export function projectGraphEvidence(text) {
  const review = /^第 (\d+) 级 · (\w+)$/.exec(text)
  if (!review) return evidenceLabels[text] || text
  return '第 ' + review[1] + ' 级 · ' + (reviewLabels[review[2]] || '请打开原单核对进度')
}

export function projectGraphLocation(kind, id, version = '', direction = 'both', view) {
  return {
    name: 'project-graph',
    query: { kind, id, version: String(version ?? ''), direction, ...(view ? { view } : {}) },
  }
}
