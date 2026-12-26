import { describe, expect, it } from 'vitest'
import { expensePeriod, resolveMetric, selectPolicy, suggestionsFor } from '../dashboard-policy'

const accommodation = { metric_name: '住宿费标准', metric_id: 'expense.accommodation.standard' }
const travel = { metric_name: '差旅费', metric_id: 'expense.travel.total' }
const metrics = [accommodation, travel]
const files = [{ filename: '差旅管理制度.txt' }]
const first = {
  ...files[0], version: 1,
  text: '适用日期：2025-01-01 至 2025-11-11。\n杭州住宿每晚 321 元，苏州每晚 456 元。市内交通每天 75 元。',
}
const second = {
  ...files[0], version: 2,
  text: '适用日期：2025-11-12 起。\n杭州住宿每晚 555 元，苏州每晚 666 元。市内交通每天 80 元。',
}

describe('工作台查规则', () => {
  it('从可见的规则与文件中给出不同操作，换词不保留旧建议', () => {
    expect(suggestionsFor('住', metrics, files).map(row => row.kind)).toEqual(['rule', 'document', 'ask'])
    expect(suggestionsFor('预算', metrics, files).map(row => row.kind)).toEqual(['ask'])
    expect(suggestionsFor(' ', metrics, files)).toEqual([])
    expect(suggestionsFor('酒店', metrics, [])[0].label).toBe('住宿费标准')
  })

  it('名称优先于相同的别名，指标登记表不可用时也不把差旅费误说成住宿费', () => {
    const alias = { context: accommodation }
    expect(resolveMetric('差旅费', metrics, alias).context).toBe(travel)
    expect(resolveMetric('差旅费', [], alias).context).toBeUndefined()
  })

  it('按费用日期查原句，保留同一句不同城市的条件，排除下一句交通费', () => {
    for (const [day, version, clause] of [
      ['2025 年 11 月 11 日', 1, '杭州住宿每晚 321 元，苏州每晚 456 元。'],
      ['2025-11-12', 2, '杭州住宿每晚 555 元，苏州每晚 666 元。'],
    ]) {
      const { match } = selectPolicy(expensePeriod(day + '苏州住宿标准'), [first, second])
      expect(match.version).toBe(version)
      expect(match.clause.excerpt).toBe(clause)
    }
  })

  it('日期无效、跨版本、适用期不明、权限内没有适用旧版时都不猜数字', () => {
    expect(expensePeriod('2025年2月29日住宿')).toBeNull()
    expect(expensePeriod('去年11月住宿')).toBeNull()
    expect(selectPolicy(expensePeriod('2025年11月'), [first, second]).match).toBeUndefined()
    const date = expensePeriod('2025年11月11日')
    for (const previews of [[second], [first, { ...first, filename: '另一份规定' }],
      [first, { ...second, text: '' }], [{ ...first, truncated: true }]]) {
      expect(selectPolicy(date, previews).match).toBeUndefined()
    }
  })
})
