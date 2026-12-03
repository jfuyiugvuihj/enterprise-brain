import { test, expect } from '@playwright/test'
import { distReady, hostDistFromDisk } from './support/static-site.js'

test('从告警通知打开准确的当前记录，并安全处理权限变化', async ({ page }) => {
  test.skip(!distReady(), '先构建 frontend/dist')
  await hostDistFromDisk(page.context(), { apiReply: { status: 200, body: '{}' } })
  await page.addInitScript(() => {
    localStorage.setItem('eb_token', 'alert-browser-fixture')
    localStorage.setItem('eb_user', 'manager-tester')
    localStorage.setItem('eb_role', 'manager')
  })
  let accessible = true
  const notices = [
    { id: 'alert:313', source_type: 'alert', source_id: '313', detail: '需要核对的旧提醒' },
    { id: 'document:313', source_type: 'document', source_id: '313', detail: '同号的文档通知' },
  ].map(row => ({ ...row, title: row.detail, state: 'unread' }))
  const recent = { id: 419, message: '最近的另一条提醒', status: 'open' }
  await page.route('**/api/v1/**', async route => {
    const path = new URL(route.request().url()).pathname
    if (path.endsWith('/account')) {
      return route.fulfill({ json: { username: 'manager-tester', role: 'manager', must_change_password: false } })
    }
    if (path.endsWith('/notifications')) {
      return route.fulfill({ json: { notifications: notices, unread_total: 2, total: 2, is_exact: true } })
    }
    if (path.endsWith('/alerts')) return route.fulfill({ json: { alerts: [recent] } })
    if (path.endsWith('/alerts/313')) {
      if (!accessible) return route.fulfill({ status: 404, json: { detail: 'resource_not_found' } })
      return route.fulfill({ json: { alert: { id: 313, message: '这条旧提醒的最新记录', status: 'closed' } } })
    }
    return route.fallback()
  })

  await page.goto('/insights')
  await expect(page.getByTestId('alert-rows')).toContainText(recent.message)
  await page.getByTestId('notification-trigger').click()
  const rows = page.getByTestId('notification-row')
  await expect(rows.filter({ hasText: '同号的文档通知' }).getByRole('button', { name: '查看告警' })).toHaveCount(0)
  const notice = rows.filter({ hasText: '需要核对的旧提醒' })
  await notice.getByRole('button', { name: '查看告警' }).click({ timeout: 5000 })
  await expect(page).toHaveURL(/\/insights\?alert=313$/)
  const alertRows = page.getByTestId('alert-rows')
  await expect(alertRows).toContainText('这条旧提醒的最新记录')
  await expect(alertRows).not.toContainText(recent.message)
  await expect(notice).toHaveCount(0)
  await expect(page.getByRole('heading', { name: '告警详情' })).toBeFocused()

  accessible = false
  await page.getByTestId('notification-trigger').click()
  await notice.getByRole('button', { name: '查看告警' }).click()
  await expect(page.getByTestId('alerts-card')).toContainText('无法查看这条告警')
  await expect(alertRows).toHaveCount(0)
  await page.getByRole('link', { name: '返回异常记录' }).click()
  await expect(alertRows).toContainText(recent.message)
})
