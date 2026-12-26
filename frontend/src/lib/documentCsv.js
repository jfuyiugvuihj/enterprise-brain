// Only format complete rows returned by the document preview. Never fetch a
// replacement by filename: a newer version or a different scope may exist.
export function documentCsv(filename, preview) {
  const scope = preview?.row_scope
  const heading = '工作表：' + filename
  if (!/\.csv$/i.test(filename) || preview?.kind !== 'text' || preview.truncated ||
      scope?.code !== '' || !Number.isInteger(scope.rows_visible) || !scope.rows_visible ||
      typeof preview.text !== 'string' || !preview.text.startsWith(heading + '\n')) return null

  const input = preview.text.slice(heading.length + 1)
  const records = []
  let row = []
  // The server writes a final newline, doubles embedded quotes and quotes
  // commas and line breaks. Reject incomplete or ambiguous rows as a whole.
  const cell = /(?:"((?:[^"]|"")*)"|([^",\r\n]*))(,|\r?\n)/y
  while (cell.lastIndex < input.length) {
    const match = cell.exec(input)
    if (!match) return null
    row.push(match[1] !== undefined ? match[1].replaceAll('""', '"') : match[2])
    if (match[3] === ',') continue
    if (records.length && row.length !== records[0].length) return null
    records.push(row)
    row = []
  }
  if (row.length || records.length !== scope.rows_visible + 1) return null
  const [columns, ...values] = records
  if (columns.some(name => !name.trim()) || new Set(columns).size !== columns.length) return null
  const rows = values.map(cells => Object.fromEntries(columns.map((name, i) => [name, cells[i]])))
  return { columns, rows, scope }
}
