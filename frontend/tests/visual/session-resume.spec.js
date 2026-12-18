import { expect, test } from '@playwright/test'
import { distReady, hostDistFromDisk } from './support/static-site.js'

for (const [title, username, renewedRole, restores] of [
  ['同一管理员', 'first-admin', 'admin', true],
  ['另一位管理员', 'different-admin', 'admin', false],
  ['已失去权限的原账号', 'first-admin', 'staff', false],
]) {
  test(`登录过期后由${title}重新登录`, async ({ page }) => {
    test.skip(!distReady(), 'Build frontend/dist first')
    await hostDistFromDisk(page.context(), { apiReply: { status: 200, body: '{}' } })
    await page.addInitScript(() => {
      localStorage.setItem('eb_token', 'expired-preview-token')
      localStorage.setItem('eb_user', 'first-admin')
      localStorage.setItem('eb_role', 'admin')
    })
    let renewed = false
    await page.route('**/api/v1/**', route => {
      const pathname = new URL(route.request().url()).pathname
      if (pathname.endsWith('/account')) {
        return route.fulfill({ json: { username: renewed ? username : 'first-admin',
          role: renewed ? renewedRole : 'admin', must_change_password: false } })
      }
      if (pathname.endsWith('/login')) {
        renewed = true
        return route.fulfill({ json: { token: 'renewed-preview-token', username, role: renewedRole } })
      }
      if (pathname.endsWith('/audit/events')) {
        return renewed
          ? route.fulfill({ json: { events: [], event_count: 0, events_total: 0, recorded_total: 0 } })
          : route.fulfill({ status: 401, json: { detail: 'authentication_required' } })
      }
      return route.fallback()
    })
    await page.goto('/overview')
    await page.getByTestId('nav-audit-events').click()
    await expect(page.getByTestId('login-submit')).toBeVisible()
    await expect(page.getByText(/登录状态已失效/).first()).toBeVisible()
    await page.getByTestId('login-username').fill(username)
    await page.getByTestId('login-password').fill('test-password')
    await page.getByTestId('login-submit').click()
    if (restores) {
      await expect(page.getByTestId('audit-panel')).toBeVisible()
      await expect(page).toHaveURL(/\/audit\/events$/)
    } else {
      await expect(page.getByRole('main').getByRole('heading', { name: '工作台', exact: true })).toBeVisible()
      await expect(page).toHaveURL(/\/overview$/)
      if (renewedRole === 'staff') await expect(page.getByText('当前账号已无法打开刚才的页面。')).toBeVisible()
    }
  })
}
