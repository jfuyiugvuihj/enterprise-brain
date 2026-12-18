import { diagnosticTime } from './diagnostic-time'

const steps = {
  'request.started': '收到任务',
  'request.completed': '任务完成',
  'request.failed': '任务失败',
  'request.cancelled': '任务已取消',
  'step.finished': '处理步骤',
  'tool_call.finished': '处理资料或生成成果',
  'model.finished': '生成回答',
  'retrieval.completed': '查找资料',
}
const titles = { resumed: '确认后继续执行', qa: '知识问答', chat: '知识问答', analysis: '数据分析', report: '生成报告' }
const endStates = { 'request.completed': 'completed', 'request.failed': 'failed', 'request.cancelled': 'cancelled' }

export const taskStates = {
  failed: '任务失败', completed: '任务完成', cancelled: '已取消',
  rejected: '已拒绝', pending: '未见结果', unknown: '状态未记录',
}

const taskTitle = lane => Object.hasOwn(titles, lane) ? titles[lane] : '任务记录'

export function recentTaskSummary(row) {
  return {
    title: taskTitle(row.lane),
    owner: row.initiator || '',
    startedAt: diagnosticTime(row.started_at),
    startedMs: Date.parse(row.started_at),
    state: Object.hasOwn(taskStates, row.outcome) ? row.outcome : 'unknown',
  }
}

export function taskSummary(view) {
  const events = view?.events || []
  const start = events.find(event => event.eventRaw === 'request.started')
  const terminal = events.findLast(event => Object.hasOwn(endStates, event.eventRaw))
  const failed = events.findLast(event => event.statusRaw === 'failed' && !Object.hasOwn(endStates, event.eventRaw))
  const state = terminal?.statusRaw === 'rejected' ? 'rejected'
    : terminal ? endStates[terminal.eventRaw] : start && !view.truncated ? 'pending' : 'unknown'
  const timeline = events.filter(event => Object.hasOwn(steps, event.eventRaw)).map(event => ({
    ...event, label: event.eventRaw === 'step.finished' && event.toolLabel
      ? event.toolLabel + '步骤' : event.toolLabel || steps[event.eventRaw],
    stampText: diagnosticTime(event.timestampMs, event.stampText),
  }))
  return {
    state,
    startedAt: diagnosticTime(start?.timestampMs, start?.stampText),
    startedMs: Number.isFinite(start?.timestampMs) ? start.timestampMs : -1,
    title: taskTitle(start?.lane),
    sessionOwner: start?.owner || '',
    sessionId: start?.sessionId || '',
    failure: state === 'failed' ? {
      step: failed?.toolLabel || steps[failed?.eventRaw] || '',
      reason: failed?.failureReason || terminal?.failureReason || '',
    } : null,
    timeline: timeline.slice(0, 8),
    moreSteps: timeline.length > 8,
  }
}
