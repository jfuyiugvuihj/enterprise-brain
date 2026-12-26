// A request may have several model or tool calls. Never add overlapping
// stages into an invented "system total", or turn missing samples into zero.
export function operationTimes(events) {
  function measured(selected, key = 'elapsedMs') {
    const values = events.filter(selected).map(row => row[key])
    if (!values.length || values.some(value => !Number.isFinite(value) || value < 0)) return null
    return values.reduce((total, value) => total + value, 0)
  }
  const first = events.find(row => row.eventRaw === 'request.started')
  const last = events.findLast(row => ['request.completed','request.failed','request.cancelled'].includes(row.eventRaw))
  const elapsed = last?.timestampMs - first?.timestampMs
  const tool = name => row => row.eventRaw === 'tool_call.finished' && row.operation === name
  return {
    elapsed: Number.isFinite(elapsed) && elapsed >= 0 ? elapsed : null,
    queue: measured(row => row.eventRaw === 'model.finished', 'queuedMs'),
    search: events.some(tool('search_docs')) ? measured(tool('search_docs'))
      : measured(row => row.eventRaw === 'retrieval.completed'),
    generation: measured(row => row.eventRaw === 'model.finished'),
    export: measured(tool('export_report')),
  }
}
