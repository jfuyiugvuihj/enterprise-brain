import { expect, it } from 'vitest'
import { weeklyScope, conflictsWithScope } from '../weekly-scope'

const period = '2026-11（日期）'
const row = (parts, sheet = '交付') => ({ result: { analysis_scope: {
  sheet, period, period_kind: 'requested',
  filter: '实际筛选：' + parts.join('；') + '；筛选前 72 行，筛选后 26 行。',
} } })

it('追问沿用明确的实际月份、分类、数值条件，不能将改问其他月份当作原范围', () => {
  const source = row([period, '部门仅包含销售、研发', '金额>=100元'])
  expect(weeklyScope([source, source])).toBe('日期为2026-11；只统计部门为「销售」、「研发」；金额>=100元')
  expect(conflictsWithScope('改看10月')).toBe(true)
  expect(conflictsWithScope('变化最大的是哪个项目')).toBe(false)
})

it('缺依据、混表、混条件或无法解释实际筛选时不自动扩大到全表', () => {
  const source = row([period])
  expect(weeklyScope([])).toBeNull()
  expect(weeklyScope([source, {}])).toBeNull()
  expect(weeklyScope([source, row([period], '销售')])).toBeNull()
  expect(weeklyScope([source, row([period, '金额>0'])])).toBeNull()
  expect(weeklyScope([row([period, '部门待定'])])).toBeNull()
  expect(weeklyScope([{ result: { analysis_scope: { period_kind: 'observed', filter: '未指定分类筛选' } } }])).toBe('')
})
