export const projectGraphKinds = {
  document: '资料',
  dataset: '数据版本',
  metric: '指标口径',
  calculation: '计算',
  rule: '告警规则',
  alert: '告警',
  report: '报告',
  department: '部门',
  role: '角色',
  user: '账号',
  expense: '费用单据',
}

export function projectGraphNodeLabel(node) {
  return [node.label, projectGraphKinds[node.kind], node.version && '版本 ' + node.version].filter(Boolean).join(' · ')
}

export function projectGraphLocation(kind, id, version = '', direction = 'both', view) {
  return {
    name: 'project-graph',
    query: { kind, id, version: String(version ?? ''), direction, ...(view ? { view } : {}) },
  }
}
