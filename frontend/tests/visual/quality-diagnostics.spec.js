import { expect, test } from '@playwright/test'
import { distReady, hostDistFromDisk } from './support/static-site.js'

async function openAsAdmin(page, reply) {
  test.skip(!distReady(), 'Build frontend/dist first')
  await hostDistFromDisk(page.context(), { apiReply: { status: 200, body: '{}' } })
  await page.addInitScript(() => {
    localStorage.setItem('eb_token', 'quality-fixture')
    localStorage.setItem('eb_user', 'quality-tester')
    localStorage.setItem('eb_role', 'admin')
  })
  await page.route('**/api/v1/**', async route => {
    const url = new URL(route.request().url())
    if (url.pathname.endsWith('/account')) {
      return route.fulfill({ json: { username: 'quality-tester', role: 'admin', must_change_password: false } })
    }
    const json = reply(url, route.request())
    return json ? route.fulfill({ json }) : route.fallback()
  })
}

test('响应速度可在手机窄屏切换任务种类，并分清实测和记录太少', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 850 })
  const slot = { label: '结论完成', status: 'measured', target: 60000, target_status: 'target_set', n: 42,
    required_samples: 20, shortfall: 0, p50_ms: 28000, p95_ms: 46000,
    reason: 'raw implementation note from app/common/stage_timing.py',
    blockers: [{ code: 'cache_hits_are_not_traced', detail: 'internal database notes' }] }
  const missing = { ...slot, status: 'insufficient_samples', n: 8, shortfall: 12, p50_ms: null, p95_ms: null }
  await openAsAdmin(page, url => url.pathname.endsWith('/slo') ? {
    schema: 'slo-readonly-v1', sample_floor: 20,
    sample_population_note: 'backend notes',
    tiers: [
      { lane: 'qa', label: '问答档', observed_requests: 42, numbers: { end_to_end_p95_ms: slot } },
      { lane: 'analysis', label: '分析档', observed_requests: 8, numbers: { end_to_end_p95_ms: missing } },
    ],
  } : undefined)
  await page.goto('/slo')
  const panel = page.getByTestId('slo-panel')
  await expect(panel.getByRole('heading', { name: '大家通常要等多久？' })).toBeVisible()
  await expect(panel.getByText('28 秒', { exact: true })).toBeVisible()
  await expect(panel.getByText('约每 20 次中有 19 次在 46 秒内', { exact: true })).toBeVisible()
  await panel.getByText(/时间怎么算/).click()
  await expect(panel).not.toContainText(/cache_hits_are_not_traced|stage_timing\.py|P50|P95|百分位|码名/)
  await expect(panel.getByText(/等到第一行答案/)).toBeVisible()
  await panel.getByRole('button', { name: /数据分析/ }).click()
  await expect(panel.getByText('还差 12 条记录。', { exact: true })).toBeVisible()
  await expect(panel.getByText('28 秒', { exact: true })).not.toBeVisible()
  expect(await page.locator('body').evaluate(body => body.scrollWidth <= innerWidth)).toBe(true)
  await panel.getByRole('link', { name: '查看每次任务的用时 →' }).click()
  await expect(page).toHaveURL(/\/traces$/)
})

test('回答评测打开已完成的结果并查看未通过题目', async ({ page }) => {
  const results = [
    { id: 'q1', question: '费用报销需要哪些材料？', answer: '请提供凭据。', correct: false,
      requires_evidence: true, evidence_status: 'missing' },
    { id: 'q2', question: '销售额来自哪张表？', answer: '月度销售表。', correct: true },
    { id: 'q3', question: '商旅额度是多少？', answer: '按已找到的制度判断。', correct: true },
  ]
  const runs = [
    { run_id: 'first', status: 'completed', created_at: '2026-12-11T10:20:00Z' },
    { run_id: 'second', status: 'completed', created_at: '2026-12-09T14:35:00Z' },
  ]
  const startedRun = { run_id: 'new', status: 'queued', total: 3, processed: 0 }
  let requestedSuite
  await openAsAdmin(page, (url, request) => {
    if (url.pathname.endsWith('/evaluations')) return {
      status: 'no_reports', reports: [], evaluation_sets: [], reports_total: 0,
      execution: { command_template: 'python -m app.quality.runner', reason: 'raw evaluation explanation' },
    }
    if (url.pathname.endsWith('/evaluations/runs') && request.method() === 'POST') {
      requestedSuite = request.postDataJSON().suite_id
      runs.unshift(startedRun)
      return startedRun
    }
    if (url.pathname.endsWith('/evaluations/runs')) return { runs, suites: [{ id: 'standard', name: '经营场景合成题集 · 30 题' }] }
    if (url.pathname.endsWith('/runs/new')) return startedRun
    if (url.pathname.endsWith('/runs/first')) {
      return { ...runs.find(run => run.run_id === 'first'), total: 3, processed: 3, report: { answered: 3, failed: 0, questions: results,
        metrics: { answer_correctness: 2 / 3, evidence_coverage: 2 / 3 } } }
    }
    if (url.pathname.endsWith('/runs/second')) {
      return { ...runs.find(run => run.run_id === 'second'), total: 1, processed: 1,
        report: { answered: 1, failed: 0, questions: [results[1]], metrics: { answer_correctness: 1 } } }
    }
    return undefined
  })
  await page.goto('/evaluations')
  const panel = page.getByTestId('evaluations-panel')
  await expect(panel.getByRole('button', { name: '开始测试' })).toBeEnabled()
  await expect(panel.getByText('费用报销需要哪些材料？', { exact: true })).toBeVisible()
  await expect(panel.getByText('请提供凭据。', { exact: true })).not.toBeVisible()
  await panel.getByRole('region', { name: '需要先看的题' }).getByText('查看这道题', { exact: true }).click()
  await expect(panel.getByText('请提供凭据。', { exact: true })).toBeVisible()
  await panel.getByText('查看从服务器保存的报告', { exact: true }).click()
  await expect(panel.getByText('暂无已保存的报告', { exact: true })).toBeVisible()
  await expect(panel).not.toContainText(/app\.quality\.runner|raw evaluation explanation|内部字段/)
  await panel.getByRole('button', { name: /2026-12-09/ }).click()
  await expect(panel.getByText('费用报销需要哪些材料？', { exact: true })).not.toBeVisible()
  await expect(panel.getByText('这次已评分的题都通过了。', { exact: true })).toBeVisible()
  await panel.getByRole('button', { name: '开始测试' }).click()
  await expect(panel.getByTestId('evaluation-progress')).toContainText('排队中')
  expect(requestedSuite).toBe('standard')
  await expect(panel.getByRole('button', { name: '开始测试' })).toBeDisabled()
})
