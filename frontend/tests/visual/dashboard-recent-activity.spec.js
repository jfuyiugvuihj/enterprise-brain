import { expect, test } from '@playwright/test'
import { distReady, hostDistFromDisk } from './support/static-site.js'

const alertMessage = '销售差额需要负责人复核：本月多笔交付未结算，逐笔核对合同金额、结算日期和实收金额'
const documentName = '本季度经营复核与付款凭证对账说明-需要核对每个地区的全部记录和验收回执.pdf'

async function openDashboard(page, documentReplies) {
  await hostDistFromDisk(page.context(), { apiReply: { status: 200, body: '{}' } })
  await page.addInitScript(() => {
    localStorage.setItem('eb_token', 'dashboard-fixture')
    localStorage.setItem('eb_user', 'dashboard-tester')
    localStorage.setItem('eb_role', 'manager')
  })
  await page.route('**/api/v1/**', route => {
    const path = new URL(route.request().url()).pathname
    if (path.endsWith('/account')) {
      return route.fulfill({ json: { username: 'dashboard-tester', role: 'manager', must_change_password: false } })
    }
    if (path.endsWith('/dashboard/summary')) {
      return route.fulfill({ json: { documents: 42, documents_ready: 35, datasets: 3,
        pending_approvals: 0, alerts: { total: 8, unread: 2 } } })
    }
    if (path.endsWith('/dashboard/trend')) {
      return route.fulfill({ json: { period: 'month', buckets: 1, time_zone: 'Asia/Shanghai',
        series: [{ bucket: '2026-12', documents: 5, documents_ready: 4, datasets: 1, alerts: 3, alerts_open: 2 }],
        undated: { documents: 0, documents_ready: 0, datasets: 0, alerts: 0, alerts_open: 0 } } })
    }
    if (path.endsWith('/documents/catalog')) {
      return route.fulfill({ json: documentReplies.shift() })
    }
    if (path.endsWith('/alerts')) {
      return route.fulfill({ json: { alerts: [
        { id: 1, message: alertMessage, status: 'open', created_at: '2026-12-04 11:39' },
      ] } })
    }
    return route.fallback()
  })
  await page.goto('/overview')
}

test('the workbench preserves verified counts and provides a retry for incomplete recent documents', async ({ page }) => {
  test.skip(!distReady(), 'Build frontend/dist first')
  await openDashboard(page, [{}, { documents: [{ filename: documentName }, { parse_status: 'ready' }] }, { documents: [] }])
  const documents = page.locator('article').filter({ has: page.getByRole('heading', { name: '最新文档' }) })
  const retry = documents.getByRole('button', { name: '重新加载' })
  await expect(page.getByTestId('dashboard-kpi-documents')).toContainText('42')
  await expect(retry).toBeEnabled()
  await expect(documents.getByText('上传制度或业务文档后显示在这里')).toHaveCount(0)
  await retry.click()
  await expect(documents.getByText(documentName, { exact: true })).toBeVisible()
  await expect(retry).toBeEnabled()
  await retry.click()
  await expect(documents.getByText('上传制度或业务文档后显示在这里')).toBeVisible()
  await expect(retry).toHaveCount(0)
  await expect(page.getByTestId('dashboard-kpi-alerts')).toContainText('8')
  await expect(page.getByTestId('dashboard-risk-card')).toContainText('显示最近 1 条')
})

test('the narrow workbench keeps period context and wraps long recent records', async ({ page }) => {
  test.skip(!distReady(), 'Build frontend/dist first')
  await page.setViewportSize({ width: 377, height: 812 })
  await openDashboard(page, [{ documents: [{ filename: documentName }] }])
  const details = page.getByTestId('dashboard-trend-card')
  await expect(details).not.toHaveAttribute('open')
  await details.locator(':scope > summary').click()
  const trend = page.getByRole('region', { name: '资料与告警趋势' })
  await expect(trend.getByRole('columnheader', { name: '新增告警（条）' })).toBeVisible()
  const period = trend.getByRole('rowheader').first()
  const scrolled = await trend.evaluate(element => {
    element.scrollLeft = element.scrollWidth
    return element.scrollLeft
  })
  expect(scrolled).toBeGreaterThan(0)
  const viewportLeft = (await trend.boundingBox()).x
  const periodLeft = (await period.boundingBox()).x
  expect(Math.abs(viewportLeft - periodLeft)).toBeLessThan(2)
  const longAlert = page.getByTestId('dashboard-risk-row').getByText(alertMessage, { exact: true })
  await expect(longAlert).toBeVisible()
  expect(await longAlert.evaluate(element => {
    const text = document.createRange()
    text.selectNodeContents(element)
    return text.getClientRects().length
  })).toBeGreaterThan(1)
})
