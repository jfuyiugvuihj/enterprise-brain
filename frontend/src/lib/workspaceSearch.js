import { http } from './http'
import { generatedReportSuffix } from './artifactNames'

export function projectIn(text) {
  return String(text).match(/(?<![a-z0-9_-])[a-z]{1,12}-\d{1,12}(?![a-z0-9_-])/i)?.[0] || ''
}

export const catalogs = {
  文档: ['/documents/catalog', 'documents'],
  数据表: ['/data-files', 'files'],
  对话: ['/sessions', 'sessions'],
  报告: ['/artifacts', 'artifacts', { artifact_type: 'report', limit: 100 }],
  业务记录: ['/expense-workflows/requests', 'requests', { view: 'own' }],
}

export async function readCatalog(kind, signal, offset = 0) {
  const [url, field, filter] = catalogs[kind]
  const { data } = await http.get(url, { params: filter ? { ...filter, offset } : {}, signal })
  if (!Array.isArray(data?.[field])) throw new Error('目录读取不完整')
  const next = data.has_more ? offset + data[field].length : data.next_offset
  return { rows: data[field], next: Number.isInteger(next) && next > offset ? next : null }
}

export async function projectTables(code, offset, signal) {
  const { data } = await http.get('/data-files/project-matches', { params: { code, offset }, signal })
  return data
}

function versionLabel(version) {
  const n = String(version || '').match(/(?:^|:v)(\d+)$/)?.[1]
  return n ? '第 ' + n + ' 版' : ''
}

const date = value => String(value || '').match(/^\d{4}-\d{2}-\d{2}/)?.[0] || ''
const encode = encodeURIComponent
export function lookup(catalog, text, hits) {
  const results = []
  const key = text.trim().toLowerCase()
  const found = value => Boolean(value && String(value).toLowerCase().includes(key))
  const add = (kind, title, href, why, meta = '', version = '', usable = false) =>
    results.push({ kind, title, href, why, meta, version, usable })
  for (const row of catalog.文档 || []) {
    if (!found(row.filename)) continue
    add('文档', row.filename, '/feed?tab=docs&document=' + encode(row.filename) + (row.version ? '&version=' + encode(row.version) : ''),
      row.index_status === 'indexed' ? '文档名称匹配' : '文档名称匹配，暂不能用于提问',
      versionLabel(row.version), row.version, row.index_status === 'indexed')
  }
  for (const row of catalog.数据表 || []) {
    const hit = hits.find(h => h.filename === row.filename && h.version_id === row.version_id)
    if (!hit && !found(row.filename)) continue
    add('数据表', row.filename, '/feed?tab=data&filename=' + encode(row.filename) + '&version=' + encode(row.version_id),
      hit ? '“' + hit.column + '”列含项目编号 ' + text.trim() : '数据表名称匹配',
      versionLabel(row.version_id), row.version_id, true)
  }
  const sessions = new Set()
  for (const row of catalog.对话 || []) {
    if (!found(row.title)) continue
    sessions.add(row.id)
    add('对话', row.title, '/chat?session=' + encode(row.id), '对话标题匹配', date(row.updated_at))
  }
  const tables = new Set(results.filter(r => r.kind === '数据表' && r.version).map(r => r.version))
  for (const row of catalog.报告 || []) {
    const direct = found(row.filename) || found(row.title)
    const conversation = sessions.has(String(row.session_id || '').split(':')[0])
    const sameTable = tables.has(row.source_version_id)
    if (!direct && !conversation && !sameTable) continue
    const periods = (row.business_periods || []).map(p => [p.start, p.end].filter(Boolean).join(' 至 ')).filter(Boolean)
    const title = row.title || String(row.filename || '分析报告').replace(generatedReportSuffix, '')
    add('报告', title, '/artifacts?artifact=' + encode(row.artifact_id),
      direct ? '报告名称匹配' : conversation ? '来自相关对话' : '使用了匹配的数据表，报告范围请查看原文', [...periods, versionLabel(row.source_version_id)].filter(Boolean).join(' · '))
  }
  for (const row of catalog.业务记录 || []) {
    if (!found(row.description) && !found(row.expense_type)) continue
    add('业务记录', row.description || row.expense_type, '/expense-approval?request=' + encode(row.id),
      found(row.description) ? '费用说明匹配' : '费用类型匹配 · ' + row.expense_type, [row.expense_date, row.amount + ' 元'].filter(Boolean).join(' · '))
  }
  return results
}
