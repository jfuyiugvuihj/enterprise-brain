export function documentTextLocation(locator) {
  for (const [key, unit] of [['line', '行'], ['paragraph', '段']]) {
    const start = locator?.[key]
    const end = locator?.[key + '_end'] ?? start
    if (!Number.isSafeInteger(start) || !Number.isSafeInteger(end) || start < 1 || end < start) continue
    return {
      label: start === end ? `第 ${start} ${unit}` : `第 ${start}–${end} ${unit}`,
      query: { ['source_' + key]: start, ...(end !== start ? { source_end: end } : {}) },
    }
  }
  return null
}
