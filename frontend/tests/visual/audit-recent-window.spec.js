import { expect, test } from '@playwright/test'
import { distReady, hostDistFromDisk } from './support/static-site.js'

test('an auditor can filter the recent window by resource and local time', async ({ page }) => {
  test.skip(!distReady(), 'Build frontend/dist first')
  await hostDistFromDisk(page.context(), { apiReply: { status: 200, body: '{}' } })
  await page.addInitScript(() => {
    localStorage.setItem('eb_token', 'audit-window-fixture')
    localStorage.setItem('eb_user', 'audit-window-tester')
    localStorage.setItem('eb_role', 'auditor')
  })
  const calls = []
  await page.route('**/api/v1/**', route => {
    const url = new URL(route.request().url())
    if (url.pathname.endsWith('/account')) {
      return route.fulfill({ json: { username: 'audit-window-tester', role: 'auditor', must_change_password: false } })
    }
    if (!url.pathname.endsWith('/audit/events')) return route.fallback()
    const filters = Object.fromEntries(url.searchParams)
    calls.push(filters)
    const beforeWindow = filters.to === '2026-11-01T01:00:00.000Z'
    const events = beforeWindow ? [] : [
      { event_id: 'audit-filter-sample', resource: 'report/42', username: 'sample-reviewer', outcome: 'allowed' },
    ]
    return route.fulfill({ json: { filters, events, event_count: events.length, events_total: events.length,
      recorded_total: 45, truncated: false, order: 'newest_first',
      window: { max_events: 20000, earliest_at: '2026-12-04T00:00:00Z', latest_at: '2026-12-04T02:00:00Z',
        before_window: beforeWindow },
    } })
  })

  await page.goto('/audit/events')
  const panel = page.getByTestId('audit-panel')
  await expect(panel.getByTestId('audit-events-table')).toContainText('report/42')
  await panel.getByText('查询范围', { exact: true }).click()
  await expect(panel.getByTestId('audit-window')).toContainText('2026-12-04 08:00 至 2026-12-04 10:00')
  await expect(panel.getByTestId('audit-window')).toContainText('20,000')
  await expect(panel.getByTestId('audit-recorded-total')).toHaveText('45 条')

  await panel.getByText('更多条件', { exact: true }).click()
  await panel.getByLabel('操作对象', { exact: true }).fill('report/42')
  const start = panel.getByLabel('开始时间')
  const end = panel.getByLabel('结束时间')
  await start.fill('2026-12-04T09:00')
  await end.fill('2026-12-04T10:00')
  const query = panel.getByTestId('audit-query')
  await query.click()
  await expect(panel.getByTestId('audit-events-table')).toContainText('sample-reviewer')
  expect(calls.at(-1)).toEqual({ resource: 'report/42', from: '2026-12-04T01:00:00.000Z', to: '2026-12-04T02:00:00.000Z' })

  await start.fill('')
  await end.fill('2026-11-01T09:00')
  await query.click()
  await expect(panel.getByTestId('audit-empty')).toContainText('所选时间早于可查询范围')
  await expect(panel.getByTestId('audit-recorded-total')).toHaveText('45 条')
  await panel.getByTestId('audit-clear').click()
  await expect(panel.getByTestId('audit-events-table')).toContainText('report/42')
  await expect(end).toHaveValue('')
  expect(calls.at(-1)).toEqual({})

  await page.setViewportSize({ width: 337, height: 820 })
  const bounds = await end.boundingBox()
  expect(bounds.x + bounds.width).toBeLessThanOrEqual(337)
  const list = panel.getByTestId('audit-events-table')
  await expect(list).toContainText('report/42')
  expect(await list.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true)
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(337)
})
