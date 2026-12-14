const clock = new Intl.DateTimeFormat('sv-SE', {
  dateStyle: 'short',
  timeStyle: 'short',
})

export function diagnosticTime(value, fallback = '') {
  if (typeof value === 'string' && !/(?:Z|[+-]\d{2}:?\d{2})$/i.test(value)) return fallback
  const time = typeof value === 'number' ? value : Date.parse(value)
  return Number.isFinite(time) ? clock.format(time) : fallback
}
