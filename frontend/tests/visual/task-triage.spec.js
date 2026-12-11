import { expect, test } from '@playwright/test'
import { distReady, hostDistFromDisk } from './support/static-site.js'

const failedId = 'trace-report-8edf'
const completedId = 'trace-ask-8ee1'

test('opens a recorded task without knowing its trace ID and keeps technical details optional', async ({ page }, testInfo) => {
  test.skip(!distReady(), 'Build frontend/dist first')
  if (testInfo.project.name === 'tablet-768') await page.setViewportSize({ width: 390, height: 900 })
  await hostDistFromDisk(page.context(), { apiReply: { status: 200, body: '{}' } })
  await page.addInitScript(() => {
    localStorage.setItem('eb_token', 'trace-fixture')
    localStorage.setItem('eb_user', 'admin-fixture')
    localStorage.setItem('eb_role', 'admin')
  })
  await page.route('**/api/v1/**', route => {
    const url = new URL(route.request().url())
    const path = url.pathname
    if (path.endsWith('/account')) {
      return route.fulfill({ json: { username: 'admin-fixture', role: 'admin', must_change_password: false } })
    }
    if (path.endsWith('/stage-latency')) {
      const id = url.searchParams.get('trace_id')
      if (id) {
        return route.fulfill({ json: {
          scope: 'trace', sample_count: 1, stages: { generate: { count: 1, total_ms: 650 } }, missing_stages: [],
        } })
      }
      return route.fulfill({ json: {
        scope: 'process', enabled: true,
        coverage: { requests: 2, per_request: {
          [failedId]: { end_to_end_ms: 850, segment_sum_ms: 650, within_one_percent: false },
          [completedId]: { end_to_end_ms: 700, segment_sum_ms: 700, within_one_percent: true },
        } },
      } })
    }
    if (path.endsWith('/sessions/available-session')) return route.fulfill({ json: { messages: [] } })
    if (path.endsWith('/sessions/unavailable-session')) return route.fulfill({ status: 404, json: { detail: 'resource_not_found' } })
    const traceId = path.split('/traces/')[1]
    if (traceId) {
      const isFailed = traceId === failedId
      return route.fulfill({ json: {
        trace_id: traceId, event_count: 3, events_total: 3, truncated: false,
        events: [
          { sequence: 1, timestamp: '2026-12-11T12:00:00+08:00', event_type: 'request.started', status: 'running',
            payload: { lane: isFailed ? 'report' : 'qa', session_id: isFailed ? 'available-session' : 'unavailable-session' } },
          { sequence: 2, timestamp: '2026-12-11T12:00:02+08:00', event_type: 'tool_call.finished', status: isFailed ? 'failed' : 'completed', payload: { tool_name: 'export_report', error_code: 'validation_error' } },
          { sequence: 3, timestamp: '2026-12-11T12:00:03+08:00', event_type: isFailed ? 'request.failed' : 'request.completed', status: isFailed ? 'failed' : 'completed' },
        ],
      } })
    }
    if (path.includes('/runs/')) return route.fulfill({ json: { found: false } })
    if (path.endsWith('/calculations')) return route.fulfill({ json: { items: [] } })
    return route.fallback()
  })

  await page.goto('/traces')
  const first = page.getByTestId('task-card-' + failedId)
  await expect(first).toContainText('任务失败', { timeout: 5000 })
  await expect(first).toContainText('850 毫秒')
  await expect(first).toContainText('生成报告')
  await page.getByRole('button', { name: '失败', exact: true }).click()
  await expect(page.getByTestId('task-card-' + completedId)).toHaveCount(0)
  await expect(page.getByLabel('任务编号')).toBeHidden()
  await first.getByRole('button', { name: /查看任务/ }).press('Enter')
  await expect(page).toHaveURL(url => url.searchParams.get('trace') === failedId)
  await expect(page.getByRole('heading', { name: '这次任务发生了什么' })).toBeFocused()
  await expect(page.getByTestId('trace-task-outcome')).toContainText('任务失败')
  await expect(page.getByTestId('trace-task-timeline')).toContainText('导出报告')
  await expect(page.getByRole('link', { name: '返回原对话' })).toHaveAttribute('href', '/chat?session=available-session')
  await expect(page.getByTestId('ledger-table')).toBeHidden()
  await page.getByText('查看分段耗时',{ exact: true }).click()
  await expect(page.getByTestId('ledger-table')).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)

  await page.goto('/traces?trace=' + completedId)
  await expect(page.getByTestId('trace-task-outcome')).toContainText('任务完成')
  await expect(page.getByRole('link', { name: '返回原对话' })).toHaveCount(0)
  await page.getByText('按编号查找',{ exact: true }).click()
  await page.getByLabel('任务编号').fill(failedId)
  await page.getByRole('button', { name: '打开任务', exact: true }).click()
  await expect(page.getByTestId('trace-task-outcome')).toContainText('任务失败')
})
