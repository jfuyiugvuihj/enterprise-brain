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

  await page.goto('/insights?assignee=manager-tester&unresolved=true')
  await expect(page.getByTestId('alert-rows')).toContainText(recent.message)
  await page.getByTestId('notification-trigger').click()
  const rows = page.getByTestId('notification-row')
  await expect(rows.filter({ hasText: '同号的文档通知' }).getByRole('button', { name: '查看告警' })).toHaveCount(0)
  const notice = rows.filter({ hasText: '需要核对的旧提醒' })
  await notice.getByRole('button', { name: '查看告警' }).click({ timeout: 5000 })
  await expect(page).toHaveURL(url => url.searchParams.get('alert') === '313'
    && url.searchParams.get('assignee') === 'manager-tester'
    && url.searchParams.get('unresolved') === 'true')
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
  await expect(page).toHaveURL(url => !url.searchParams.has('alert')
    && url.searchParams.get('assignee') === 'manager-tester'
    && url.searchParams.get('unresolved') === 'true')
})

test('通知可以组合筛选和翻页，批量清除只使用确认时的收件箱快照', async ({ page }) => {
  test.skip(!distReady(), '先构建 frontend/dist')
  await hostDistFromDisk(page.context(), { apiReply: { status: 200, body: '{}' } })
  await page.addInitScript(() => {
    localStorage.setItem('eb_token', 'inbox-browser-fixture')
    localStorage.setItem('eb_user', 'manager-tester')
    localStorage.setItem('eb_role', 'manager')
  })
  const item = (type, n, state = 'unread') => ({
    id: type + ':' + n,
    source_type: type,
    source_id: String(n),
    title: (type === 'alert' ? '告警 ' : '文档 ') + n,
    state,
  })
  let inbox = [
    item('alert', 'read', 'read'),
    item('document', '1'),
    ...Array.from({ length: 21 }, (_, index) => item('alert', String(index + 1).padStart(2, '0'))),
  ]
  const writes = []
  await page.route('**/api/v1/**', async route => {
    const request = route.request()
    const { pathname, searchParams } = new URL(request.url())
    if (pathname.endsWith('/account')) {
      return route.fulfill({ json: { username: 'manager-tester', role: 'manager', must_change_password: false } })
    }
    if (pathname.endsWith('/notifications')) {
      const source = searchParams.get('source') || 'all'
      const state = searchParams.get('state') || 'all'
      const limit = Number(searchParams.get('limit'))
      const offset = Number(searchParams.get('offset'))
      const matching = inbox.filter(row => (source === 'all' || row.source_type === source)
        && (state === 'all' || row.state === state))
      return route.fulfill({ json: {
        notifications: matching.slice(offset, offset + limit), offset, limit, state,
        has_more: offset + limit < matching.length, total: inbox.length,
        unread_total: inbox.filter(row => row.state === 'unread').length, is_exact: true,
      } })
    }
    if (pathname.endsWith('/notifications/dismiss')) {
      const { ids } = request.postDataJSON()
      writes.push(...ids)
      inbox = inbox.filter(row => !ids.includes(row.id))
      return route.fulfill({ json: {
        results: ids.map(id => ({ id, state: 'dismissed', changed: true, reason: 'applied' })),
      } })
    }
    return route.fallback()
  })

  await page.goto('/insights')
  await page.getByTestId('notification-trigger').click()
  await page.getByTestId('notification-source-filter').selectOption('alert')
  await page.getByTestId('notification-unread-filter').check()
  const panel = page.getByTestId('notification-panel')
  const list = page.getByTestId('notification-list')
  await expect(list).toContainText('告警 01')
  await expect(list).not.toContainText('文档 1')
  await expect(list).not.toContainText('告警 read')
  await expect(page.getByTestId('notification-badge')).toHaveText('22')

  await panel.getByRole('button', { name: '下一页' }).click()
  await expect(list).toContainText('告警 21')
  await expect(list).not.toContainText('告警 01')
  await panel.getByRole('button', { name: '上一页' }).click()
  await expect(list).toContainText('告警 01')

  await page.getByTestId('notification-dismiss-all').click()
  const confirm = page.getByTestId('notification-dismiss-all-confirm')
  await expect(confirm).toContainText('23')
  inbox.unshift(item('document', 'later'))
  await confirm.click()
  await expect(page.getByTestId('notification-badge')).toHaveText('1')
  expect(writes).toHaveLength(23)
  expect(writes).toContain('document:1')
  expect(writes).not.toContain('document:later')
  await page.getByTestId('notification-source-filter').selectOption('all')
  await expect(list).toContainText('文档 later')
})
