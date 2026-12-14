import { describe, expect, it } from 'vitest'
import { analysisReuseDraft, nextWeekPeriod, weeklyQuestion } from '../analysis-reuse'

const record = overrides => ({ status: 'completed', parameters: { query: '精确问题？', filename: 'sales.csv' }, result: { columns: ['收入'] }, ...overrides })
const preview = overrides => ({ filename: 'sales.csv', version_id: 'v2', profile: { columns: [{ name: '收入', dtype: 'number' }, { name: '部门' }] }, ...overrides })
const metricBinding = overrides => ({ definition_id: 'metric:revenue:v3', metric_name: '收入', definition_version: '3', formula: '销售额 - 退款', ...overrides })
const boundRecord = () => record({
  calculation_run_id: 'run-17',
  metric_definition_id: 'metric:revenue:v3',
  parameters: { query: '精确问题？', filename: 'sales.csv', metric_binding: metricBinding() },
})
const reusePreview = overrides => preview({
  reuse: {
    calculation_run_id: 'run-17',
    metric_binding: metricBinding(),
    metric_binding_sha256: 'sha256:original-binding',
  },
  ...overrides,
})

describe('analysisReuseDraft', () => {
  it('keeps the exact question, permits added fields, and returns only a draft', () => {
    const draft = analysisReuseDraft(record(), preview())
    expect(draft).toEqual({ question: '精确问题？', filename: 'sales.csv', version_id: 'v2' })
    expect(draft).not.toHaveProperty('result')
  })
  it('refuses missing or unit-changed fields by exact name', () => {
    expect(() => analysisReuseDraft(record(), preview({ profile: { columns: ['部门'] } }))).toThrow('收入')
    const unitRecord = record({ result: { analysis_scope: { units: [{ column: '收入（万元）' }] } } })
    expect(() => analysisReuseDraft(unitRecord, preview({ profile: { columns: ['收入'] } }))).toThrow('收入（万元）')
  })
  it('refuses another filename and old records without verifiable fields', () => {
    expect(() => analysisReuseDraft(record(), preview({ filename: 'other.csv' }))).toThrow('同名')
    expect(() => analysisReuseDraft(record({ result: undefined }), preview())).toThrow('未记录')
  })
  it('preserves a bound metric only with matching server reuse metadata', () => {
    expect(analysisReuseDraft(boundRecord(), reusePreview())).toEqual({
      question: '精确问题？', filename: 'sales.csv', version_id: 'v2',
      metric_binding: metricBinding(), metric_binding_sha256: 'sha256:original-binding',
    })
  })
  it('rejects missing or mismatched binding metadata instead of downgrading to plain analysis', () => {
    const record = boundRecord()
    expect(() => analysisReuseDraft(record, preview())).toThrow('计算规则')
    expect(() => analysisReuseDraft(record, reusePreview({ reuse: { ...reusePreview().reuse, calculation_run_id: 'run-other' } }))).toThrow('计算规则')
    expect(() => analysisReuseDraft(record, reusePreview({ reuse: { ...reusePreview().reuse, metric_binding: null } }))).toThrow('计算规则')
    expect(() => analysisReuseDraft(record, reusePreview({ reuse: { ...reusePreview().reuse, metric_binding_sha256: '' } }))).toThrow('计算规则')
    expect(() => analysisReuseDraft(record, reusePreview({ reuse: { ...reusePreview().reuse, metric_binding: metricBinding({ definition_id: 'metric:other:v1' }) } }))).toThrow('计算规则')
  })
})

it('moves the recorded week across a year boundary without changing the metric or filter', () => {
  const row = record({
    parameters: { query: '2026-12-25至2026-12-31，按区域统计已批准的净销售额（元）。' },
    result: { analysis_scope: { period: '2026-12-25 至 2026-12-31（发生日期）' } },
  })
  const period = nextWeekPeriod(row)
  expect(period).toMatchObject({ start: '2027-01-01', end: '2027-01-07' })
  expect(weeklyQuestion(row.parameters.query, period, '2027-01-08').question)
    .toBe('2027-01-08至2027-01-14，按区域统计已批准的净销售额（元）。')
  expect(weeklyQuestion(row.parameters.query, period, '2027-02-30')).toBeNull()
})

it('offers no week shortcut when the known range is missing, differs or the question has extra dates', () => {
  const query = '2026-11-02至2026-11-08，汇总金额。'
  const row = record({ parameters: { query }, result: {} })
  expect(nextWeekPeriod(row)).toBeNull()
  row.result.analysis_scope = { period: '2026-11-01 至 2026-11-07（发生日期）' }
  expect(nextWeekPeriod(row)).toBeNull()
  row.result.analysis_scope.period = '2026-11-02 至 2026-11-08（发生日期）'
  row.parameters.query += '排除2026-11-05。'
  expect(nextWeekPeriod(row)).toBeNull()
})
