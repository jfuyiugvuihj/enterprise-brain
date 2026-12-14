import { expect, test } from '@playwright/test'
import { distReady, hostDistFromDisk } from './support/static-site.js'

const auditPath = '/api/v1/audit/events'
const departmentPath = '/api/v1/admin/departments'
const unsigned = {
  username: 'anonymous', role: 'unknown', action: 'auth:unauthenticated', outcome: 'denied',
  reason: 'authentication_required', resource: departmentPath,
}
const initialRecords = [
  { ...unsigned, event_id: 'departments-get', after_summary: { request_method: 'GET', credential: 'absent' } },
  { ...unsigned, event_id: 'departments-post', after_summary: { request_method: 'POST', credential: 'invalid' } },
  { ...unsigned, event_id: 'departments-old' },
  { event_id: 'task-done', username: 'sample-audit-actor', action: 'resource:approve', outcome: 'failed',
    reason: 'operation_execution_result', request_id: 'operation-1' },
  { event_id: 'task-confirmed', username: 'sample-audit-actor', action: 'resource:approve', outcome: 'confirmed',
    reason: 'operation_confirmed', request_id: 'operation-1' },
  { event_id: 'expense-decision', username: 'sample-audit-actor', action: 'resource:approve', outcome: 'allowed',
    reason: 'expense_approval_decision', resource: '费用单 42', after_summary: { status: 'pending' } },
  { event_id: 'expense-final', username: 'sample-audit-actor', action: 'resource:approve', outcome: 'allowed',
    reason: 'expense_approval_decision', resource: '费用单 42', after_summary: { status: 'approved' } },
]

for (const [role, width] of [['admin', 1440], ['admin', 390], ['auditor', 1440], ['auditor', 390], ['manager', 1440], ['staff', 390]]) {
  test(`audit navigation for ${role} at ${width}px`, async ({ page }) => {
    test.skip(!distReady(), 'Build frontend/dist first')
    await page.setViewportSize({ width, height: 900 })
    await hostDistFromDisk(page.context(), { apiReply: { status: 200, body: '{}' } })
    const auditRequests = []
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
      auditRequests.push(route.request().url())
      if (!canRead) return route.fulfill({ status: 403, json: { detail: 'permission_denied' } })
      const deniedOnly = new URL(route.request().url()).searchParams.get('outcome') === 'denied'
      const events = deniedOnly
        ? [{ event_id: 'sample-2', timestamp: '2026-12-11T01:00:00Z', username: 'sample-denied-actor', action: 'resource:download', outcome: 'denied', reason: 'clearance_insufficient', resource: '费用报表.pdf' }]
        : initialRecords
      return route.fulfill({
        json: {
          events,
          order: 'newest_first', filters: deniedOnly ? { outcome: 'denied' } : {},
          event_count: events.length, events_total: events.length, recorded_total: initialRecords.length + 1, truncated: false,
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
      const records = panel.getByTestId('audit-events-table')
      const attempt = records.getByTestId('audit-record').filter({ hasText: '未登录 · 查看部门列表' })
      await expect(attempt.getByText('访问被拒绝', { exact: true })).toBeVisible()
      await attempt.getByText('查看详情', { exact: true }).click()
      await expect(attempt.getByText('登录后才能进行这项操作。', { exact: true })).toBeVisible()
      await expect(records.getByText('未登录 · 新增部门', { exact: true })).toBeVisible()
      await expect(records.getByText('未登录 · 访问部门管理', { exact: true })).toBeVisible()
      await expect(records.getByTestId('audit-record').filter({ hasText: '确认执行任务' })).toContainText('已确认')
      await expect(records.getByTestId('audit-record').filter({ hasText: '执行已确认的任务' })).toContainText('执行失败')
      await expect(records.getByText('等待下一步审批', { exact: true })).toBeVisible()
      await expect(records.getByText('审批已通过', { exact: true })).toBeVisible()
      await expect(records).not.toContainText(/anonymous|其他操作|\/api\/v1\/admin\/departments/)
      if (role === 'admin') {
        await panel.getByRole('combobox', { name: '处理结果' }).click()
        await panel.getByRole('option', { name: '访问被拒绝' }).click()
        await panel.getByRole('button', { name: '查找操作' }).click()
        const record = panel.getByTestId('audit-events-table')
        await expect(record).toContainText('sample-denied-actor')
        await expect(record).toContainText('下载资料')
        await expect(record).toContainText('费用报表.pdf')
        await expect(record.locator('time')).toHaveText('2026-12-11 09:00')
        await expect(record.getByText('clearance_insufficient', { exact: true })).not.toBeVisible()
        await record.getByText('查看详情', { exact: true }).click()
        await expect(record.getByText('当前账号权限不足', { exact: true })).toBeVisible()
        await panel.getByText('查询范围', { exact: true }).click()
        await expect(panel.getByText('处理结果 · 访问被拒绝', { exact: true })).toBeVisible()
        await expect(panel).not.toContainText(/clearance_insufficient|resource:download|原始结果|原因代码|outcome =/)
        const period = page.waitForRequest(req => new URL(req.url()).pathname === auditPath
          && new URL(req.url()).searchParams.has('from'))
        await panel.getByRole('button', { name: '近 24 小时', exact: true }).click()
        const query = new URL((await period).url()).searchParams
        expect(query.get('outcome')).toBe('denied')
        expect(Number.isFinite(Date.parse(query.get('from')))).toBe(true)
        await panel.getByRole('button', { name: '重置筛选', exact: true }).click()
        await expect(record).toContainText('sample-audit-actor')
      }
    } else {
      await expect(entry).toHaveCount(0)
      await page.goto('/audit/events')
      const blocked = page.getByTestId('page-unavailable')
      await expect(blocked).toContainText('当前账号不能查看')
      await expect(panel).toHaveCount(0)
      await blocked.getByRole('button', { name: '返回工作台' }).click()
      await expect(page.getByTestId('dashboard-panel')).toBeVisible()
      expect(auditRequests).toEqual([])
    }
  })
}
