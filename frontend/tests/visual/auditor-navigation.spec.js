import { expect, test } from '@playwright/test'
import { distReady, hostDistFromDisk } from './support/static-site.js'

const auditPath = '/api/v1/audit/events'

for (const [role, width] of [['admin', 1440], ['admin', 390], ['auditor', 1440], ['auditor', 390], ['manager', 1440], ['staff', 390]]) {
  test(`audit navigation for ${role} at ${width}px`, async ({ page }) => {
    test.skip(!distReady(), 'Build frontend/dist first')
    await page.setViewportSize({ width, height: 900 })
    await hostDistFromDisk(page.context(), { apiReply: { status: 200, body: '{}' } })
    const canRead = role === 'admin' || role === 'auditor'
    await page.addInitScript(role => {
      localStorage.setItem('eb_token', 'audit-navigation-fixture')
      localStorage.setItem('eb_user', role + '-tester')
      localStorage.setItem('eb_role', role)
    }, role)
    await page.route('**/api/v1/**', route => {
      const path = new URL(route.request().url()).pathname
      if (path.endsWith('/account')) {
        return route.fulfill({ json: { username: role + '-tester', role, must_change_password: false } })
      }
      if (path !== auditPath) return route.fallback()
      if (!canRead) return route.fulfill({ status: 403, json: { detail: 'permission_denied' } })
      return route.fulfill({
        json: {
          events: [{ event_id: 'sample-1', username: 'sample-audit-actor', action: 'resource:view', outcome: 'allowed' }],
          order: 'newest_first', filters: {}, event_count: 1, events_total: 1, recorded_total: 1, truncated: false,
          limits: { default_limit: 100, max_limit: 200, applied_limit: 100 },
        },
      })
    })

    await page.goto('/overview')
    if (width === 390) await page.getByTestId('mobile-menu-toggle').click()
    await expect(page.getByTestId('nav-overview')).toBeVisible()
    const entry = page.getByTestId('nav-audit-events')
    const roleManagement = page.getByTestId('nav-admin')
    const navigation = page.getByTestId('navigation')
    if (role === 'admin') {
      await expect(navigation.getByRole('heading', { name: '账号与系统管理' })).toBeVisible({ timeout: 3000 })
      for (const id of ['admin', 'expense-approval-settings', 'traces', 'slo', 'evaluations', 'audit-events']) {
        await expect(navigation.getByTestId(`nav-${id}`)).toBeVisible()
      }
      expect(await navigation.evaluate(element => element.scrollWidth <= element.clientWidth)).toBe(true)
      if (width === 1440) {
        await roleManagement.press('ArrowDown')
        await expect(navigation.getByTestId('nav-expense-approval-settings')).toBeFocused()
        await page.keyboard.press('Enter')
        await expect(page).toHaveURL(/\/admin\/expense-approval$/)
        await expect(page.getByTestId('workspace')).toBeFocused()
        await page.goto('/overview')
      }
    } else {
      await expect(navigation.getByRole('heading', { name: '账号与系统管理' })).toHaveCount(0)
      await expect(roleManagement).toHaveCount(0)
      await expect(page.getByTestId('nav-expense-approval-settings')).toHaveCount(0)
      await expect(page.getByTestId('nav-evaluations')).toHaveCount(0)
      await expect(page.getByTestId('nav-slo')).toHaveCount(0)
      await expect(page.getByTestId('nav-traces')).toHaveCount(0)
    }

    const panel = page.getByTestId('audit-panel')
    if (canRead) {
      await expect(entry).toBeVisible()
      await entry.click()
      await expect(page).toHaveURL(/\/audit\/events$/)
      await expect(panel.getByTestId('audit-events-table')).toContainText('sample-audit-actor')
    } else {
      await expect(entry).toHaveCount(0)
      await page.goto('/audit/events')
      await expect(panel).toHaveAttribute('data-face', 'denied')
      await expect(panel.getByTestId('audit-events-table')).toHaveCount(0)
    }
  })
}
