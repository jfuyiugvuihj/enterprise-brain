function excelColumn(number) {
  let label = ''
  while (number > 0) {
    number -= 1
    label = String.fromCharCode(65 + number % 26) + label
    number = Math.floor(number / 26)
  }
  return label
}

export function documentTextLocation(locator) {
  const row = locator?.row
  const rowEnd = locator?.row_end ?? row
  if (typeof locator?.sheet === 'string' && locator.sheet && Number.isSafeInteger(row)
      && row > 0 && Number.isSafeInteger(rowEnd) && rowEnd >= row) {
    const first = locator.column_start
    const last = locator.column_end
    const columns = Number.isSafeInteger(first) && first > 0 && Number.isSafeInteger(last) && last >= first
      ? ` · ${excelColumn(first)}${last > first ? '–' + excelColumn(last) : ''} 列` : ''
    return {
      label: `${locator.sheet} · 第 ${row}${rowEnd > row ? '–' + rowEnd : ''} 行${columns}`,
      query: { source_sheet: locator.sheet, source_row: row, ...(rowEnd > row ? { source_end: rowEnd } : {}) },
    }
  }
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
