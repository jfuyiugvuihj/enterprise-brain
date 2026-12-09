export const WORKSPACE_MODULES = [
  { id: 'analysis', title: '资料与分析', screens: ['feed', 'chat', 'project-graph'], start: 'feed', action: '打开资料中心', description: '上传文档或经营数据，供问答和分析使用。' },
  { id: 'tasks', title: '异常与待办', screens: ['insights', 'approval', 'expense-approval'], start: 'insights', action: '查看异常', description: '核查告警，处理待确认操作。' },
  { id: 'delivery', title: '成果交付', screens: ['artifacts'], start: 'artifacts', action: '查看成果', description: '下载图表和报告，或回到原分析。' },
]
