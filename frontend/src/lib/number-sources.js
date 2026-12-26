// Only the server's formatted claims, in their original turn, are actionable.
// No filename, request, or HTML supplied by a reply becomes a URL.
const bindings = new WeakMap()
const numeric = /^-?\d{1,3}(?:,\d{3})*\.\d{2}$/
const shares = /^\d+(?:\.\d{1,2})?%$/

function attach(node, start, target, open, shown = target.shown) {
  if (start < 0 || !node || node.nodeType !== 3 || node.data.slice(start, start + shown.length) !== shown) return
  const button = node.ownerDocument.createElement('button')
  button.type = 'button'
  button.className = 'answer-number'
  button.textContent = shown
  button.title = '查看数字来源'
  button.setAttribute('aria-label', shown + '，查看数字来源')
  button.setAttribute('aria-haspopup', 'dialog')
  button.addEventListener('click', event => {
    event.stopPropagation()
    open(target, button)
  })
  const digits = node.splitText(start)
  digits.splitText(shown.length)
  digits.replaceWith(button)
}

function bind(el, { value }) {
  const { spec, open } = value
  const prior = bindings.get(el)
  if (spec && prior === spec && el.querySelector('.answer-number')) return
  if (prior) {
    for (const button of el.querySelectorAll('.answer-number')) button.replaceWith(button.textContent)
    el.normalize()
    bindings.delete(el)
  }
  if (!spec) return
  const version = spec.version?.match(/:v([1-9]\d*)$/i)?.[1]
  const source = '来源：' + spec.filename + '；工作表：' + spec.sheet + '；第 ' + version + ' 版。'
  const body = el.textContent
  if (!version || body.split(source).length !== 2 || body.split('来源：').length !== 2) return
  bindings.set(el, spec)
  function link(node, start, kind, shown, field = '', dimension = '', label = '', displayed = shown) {
    attach(node, start, { id: spec.id, turn: spec.request, kind, shown, field, dimension, label }, open, displayed)
  }
  if (spec.receipt) {
    const match = spec.receipt.match(/的([^：]+)：(-?[\d,]+\.\d{2})，币种：/)
    if (!match || !numeric.test(match[2])) return
    for (const p of el.querySelectorAll('p')) {
      if (p.textContent.trim() === spec.receipt && p.childNodes.length === 1) {
        link(p.firstChild, p.textContent.indexOf('：') + 1, 'receipt', match[2], match[1])
        break
      }
    }
    return
  }
  const count = String(spec.count)
  const headings = [...el.querySelectorAll('p > b')]
  const records = headings.find(b => b.textContent === count + ' 条记录'
    && b.previousSibling?.textContent.endsWith('当前授权范围内纳入 '))
  if (!records) return
  link(records.firstChild, 0, 'count', count)
  for (const { column, total, mean, unit } of spec.columns) {
    if (!numeric.test(total) || !numeric.test(mean)) continue
    const headline = headings.find(b => b.textContent === column + '合计：' + total + '（' + unit + '）'
      || b.textContent === column + '平均值：' + mean + '（' + unit + '）')
    if (!headline) continue
    const average = headline.textContent.startsWith(column + '平均值：')
    const first = average ? mean : total
    link(headline.firstChild, column.length + (average ? 4 : 3), average ? 'mean' : 'total', first, column)
    const tail = headline.nextSibling
    const prefix = average ? '同一范围合计：' : '非空记录均值：'
    const second = average ? total : mean
    const at = tail?.textContent.indexOf(prefix + second + (average ? '（' : '。')) ?? -1
    if (at >= 0) link(tail, at + prefix.length, average ? 'total' : 'mean', second, column)
    const weekly = el.classList.contains('weekly-change') && spec.columns.length === 1
    if (weekly) {
      const line = headline.parentElement.nextElementSibling?.firstChild
      // Match the whole sentence before splitting from the right to preserve previous offsets.
      const m = line?.data?.match(/^共 \d+ 周，(首周（\d{4}-\d\d-\d\d 起）)([\d,.-]+)，(末周（\d{4}-\d\d-\d\d 起）)([\d,.-]+)，(?:(增加|减少) ([\d,.]+)（(\d+\.\d+%)）|没有变化)/)
      if (m) {
        if (m[7]) link(line, m[0].indexOf(m[7]), 'change', m[7], column)
        for (const [i,kind] of [[6,'delta'],[4,'last'],[2,'first']]) {
          if (!m[i]) continue
          const shown = weekAmount(m[i])
          const start = m[0].indexOf(m[i-1]) + m[i-1].length + (i === 6 ? 1 : 0)
          if (shown) link(line, start, kind, i === 6 && m[5] === '减少' ? '-' + shown : shown, column, '', '', m[i])
        }
      }
    }
    for (const table of el.querySelectorAll('.md-table')) {
      const headers = [...table.querySelectorAll('th')].map(th => th.textContent)
      if (weekly && headers.length === 4 && headers.slice(1).join() === '首周,末周,变化') {
        for (const row of table.tBodies[0].rows) {
          const [key, ...values] = row.cells
          values.forEach((cell, i) => {
            const shown = weekAmount(cell.textContent)
            if (shown && key.textContent) link(cell.firstChild, 0, ['first','last','delta'][i],
              shown, column, headers[0], key.textContent, cell.textContent)
          })
        }
        continue
      }
      const metric = headers.indexOf(column)
      let heading = table.closest('.md-table-scroll')?.previousElementSibling
      if (heading?.tagName === 'P' && !heading.textContent.trim()) heading = heading.previousElementSibling
      if (metric >= 0 && table.tBodies[0].rows.length === Math.min(spec.count, 100)
          && (table.closest('.weekly-rows') || heading?.textContent.trim() === '纳入计算的明细：')) {
        for (const [i,row] of [...table.tBodies[0].rows].entries()) {
          const cell = row.cells[metric]
          if (/^-?\d+(?:\.\d+)?$/.test(cell?.textContent)) {
            link(cell.firstChild, 0, 'record', cell.textContent, column, '', String(i + 1))
          }
        }
      }
      const stem = column.includes('（' + unit + '）') || column.includes('(' + unit + ')') || !unit
        ? column : column + '（' + unit + '）'
      const kind = headers[1] === stem + '合计' ? 'total' : headers[1] === stem + '平均值' ? 'mean' : ''
      if (!kind || (headers.length !== 2 && headers[2] !== '占比')) continue
      for (const row of table.tBodies[0].rows) {
        const [key, amount, ratio] = row.cells
        if (!key?.textContent || !numeric.test(amount?.textContent)) continue
        link(amount.firstChild, 0, kind, amount.textContent, column, headers[0], key.textContent)
        if (headers[2] === '占比' && shares.test(ratio?.textContent)) {
          link(ratio.firstChild, 0, 'share', ratio.textContent, column, headers[0], key.textContent)
        }
      }
    }
  }
}

function weekAmount(text) {
  if (!/^-?\d{1,3}(?:,\d{3})*(?:\.\d{1,2})?$/.test(text)) return ''
  const [whole, parts = ''] = text.split('.')
  return whole + '.' + parts.padEnd(2, '0')
}

export const vNumberLinks = { mounted: bind, updated: bind }

