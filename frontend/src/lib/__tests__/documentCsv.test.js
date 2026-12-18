import { expect, it } from 'vitest'
import { documentCsv } from '../documentCsv'

const filename = '项目明细.csv'
const preview = {
  kind: 'text',
  text: '工作表：项目明细.csv\n编号,单位,备注\r\n001,"甲,乙","一行\n""两行"""\r\n',
  row_scope: { code: '', rows_visible: 1, limited: true },
}

it('预览保留原编号、引号、换行和可见记录范围', () => {
  const result = documentCsv(filename, preview)
  expect(result.columns).toEqual(['编号', '单位', '备注'])
  expect(result.rows).toEqual([{ 编号: '001', 单位: '甲,乙', 备注: '一行\n"两行"' }])
  expect(result.scope).toEqual(preview.row_scope)
})

it('内容不完整、标题重复、行列不齐或可见条数不符时不猜测表格结构', () => {
  const raw = text => ({ text: '工作表：项目明细.csv\n' + text })
  for (const change of [{ truncated: true }, { row_scope: null }, { row_scope: { code: '', rows_visible: 2 } },
    { row_scope: { code: 'row_scope_denied', rows_visible: 0 } },
    raw('姓名,姓名\n甲,乙\n'), raw('姓名,岗位\n甲\n'), raw('备注\n"未完\n'), raw('姓名\n甲,\n')]) {
    expect(documentCsv(filename, { ...preview, ...change })).toBeNull()
  }
  expect(documentCsv('其他.csv', preview)).toBeNull()
})
