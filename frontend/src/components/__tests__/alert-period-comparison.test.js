import { describe, expect, it } from 'vitest'
import { h } from 'vue'
import { renderToString } from 'vue/server-renderer'

import { ruleRequestBody, validateRuleForm } from '../../lib/alerts'
import AlertPeriodComparison from '../AlertPeriodComparison.vue'

describe('告警上期比较', () => {
  it('发送开关并显示增量和两期记录', async () => {
    const rule = { name: '费用', metric: '金额（元）', op: 'gt', threshold: '2500', comparePrevious: true,
      query: '2026-11-09至2026-11-15' }
    expect(validateRuleForm({ ...rule, query: '' }).errors.query).toContain('日期')
    expect(ruleRequestBody(rule).compare_previous).toBe(true)
    const evidence = {
      current: 2600, unit: '元', dimension: '部门', version_id: 'v1', records: [{ 部门: '销售部', 金额: 1450 }], rows: 1,
      comparison: {
        period: '2026-11-02 至 2026-11-08', current: 2000, delta: 600, percent_change: 30,
        contributions: [{ label: '销售部', delta: 450, current: 1450, previous: 1000 }],
        records: [{ 部门: '销售部', 金额: 1000 }], rows: 1,
      },
    }
    const html = await renderToString(h(AlertPeriodComparison, { evidence }))
    expect(html).toContain('+600')
    expect(html).toContain('销售部 +450')
    expect(html).toContain('本期明细')
    expect(html).toContain('上期明细')
  })
})
