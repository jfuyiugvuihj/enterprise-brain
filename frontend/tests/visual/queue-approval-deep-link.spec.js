import { expect, test } from '@playwright/test'
import { distReady, hostDistFromDisk } from './support/static-site.js'

test('从排队报告进入对应的待确认操作，不代替用户做决定', async ({ page }, testInfo) => {
  if (testInfo.project.name === 'tablet-768') await page.setViewportSize({ width: 390, height: 850 })
  test.skip(!distReady(), 'Build frontend/dist first')
  await hostDistFromDisk(page.context(), { apiReply: { status: 200, body: '{}' } })
  await page.addInitScript(() => {
    localStorage.setItem('eb_token', 'queue-history-fixture')
    localStorage.setItem('eb_user', 'queue-history-tester')
    localStorage.setItem('eb_role', 'manager')
  })
  const session = 'queue-history'
  const requestId = 'queued-report'
  const approvalId = 'pending-report-confirmation'
  const decisions = []
  let checked
  await page.route('**/api/v1/**', async route => {
    const path = new URL(route.request().url()).pathname
    if (path.endsWith('/account')) {
      return route.fulfill({ json: { username: 'queue-history-tester', role: 'manager', must_change_password: false } })
    }
    if (path.endsWith('/approve')) decisions.push(route.request().method())
    if (path.endsWith('/expense-workflows/access')) return route.fulfill({ json: { can_review: false } })
    if (path.endsWith('/notifications')) return route.fulfill({ json: { notifications: [], unread_total: 0, total: 0, is_exact: true } })
    if (path.endsWith('/sessions')) {
      return route.fulfill({ json: { sessions: [{ id: session, title: '本月报告' }] } })
    }
    if (path.endsWith('/hitl/pending')) {
      const params = new URL(route.request().url()).searchParams
      checked = [params.get('session_id'), params.get('approval_id')]
      return route.fulfill({ json: { items: [
        { session_id: session, approval_id: approvalId, request_id: requestId, created_at: '2026-12-12T08:30:00+08:00', expires_at: '2026-12-12T09:30:00+08:00', parked_steps: ['export'], labels: ['导出报告'], status: 'awaiting' },
        { session_id: session, approval_id: 'other', labels: ['另一项待办'], status: 'awaiting' },
        { session_id: 'other-session', approval_id: approvalId, labels: ['其他对话'], status: 'awaiting' },
      ] } })
    }
    if (path.endsWith('/sessions/' + session)) {
      // Return history after the panel's initial queue restore has run.
      await new Promise(resolve => setTimeout(resolve, 350))
      return route.fulfill({ json: { messages: [
        { role: 'user', content: '请导出本月的费用报告。', steps: [{ type: 'queue_receipt', request_id: requestId }] },
        { role: 'assistant', content: '本轮在「导出」前等待你确认，确认后才会执行，目前尚未产出回答内容。' },
      ] } })
    }
    if (path.endsWith('/queue/status/' + requestId)) {
      return route.fulfill({ json: {
        status: 'awaiting_approval', result: null,
        approval: { approval_id: approvalId, session_id: session, ledger_status: 'awaiting', pending_steps: ['export'] },
      } })
    }
    return route.fallback()
  })

  await page.goto(`/chat?session=${session}&request=${requestId}&lane=report`)
  const card = page.locator('[data-testid="queue-face"][data-kind="parked-approval"]')
  const action = card.getByTestId('queue-action')
  await expect(action).toBeEnabled()
  await expect(action).toHaveText('查看待确认操作')
  await expect(card).toContainText('导出报告')
  await expect(card).toContainText('「待办事项」的「待确认操作」')
  await expect(card).not.toContainText(/export|后端|把手|审批与待办/)
  await expect(card.getByTestId('queue-cancel')).toHaveCount(0)
  await expect(card.getByTestId('queue-retry')).toHaveCount(0)
  await action.scrollIntoViewIfNeeded()
  if (process.env.ROLE_SCREENSHOTS) await page.screenshot({ path: process.env.ROLE_SCREENSHOTS + '/queue-open-' + page.viewportSize().width + '.png' })
  await expect(page.getByTestId('deep-link-badge')).toBeVisible()
  await expect(page.getByTestId('deep-link-note')).toHaveCount(0)
  await action.click()
  await expect(page).toHaveURL(`/approval?session=${session}&approval=${approvalId}`)
  const row = page.getByTestId('hitl-row')
  await expect(row).toHaveCount(1)
  await expect(row).toContainText('导出报告')
  await expect(row).toBeVisible()
  await expect(row).toContainText('发起时间')
  await expect(row).toContainText('确认期限')
  await expect(row).toContainText('批准后将导出报告')
  await expect(row).not.toContainText('请求 #')
  await expect(row.getByTestId('hitl-open')).toBeVisible()
  expect(checked).toEqual([session, approvalId])
  expect(decisions).toEqual([])
  if (process.env.ROLE_SCREENSHOTS) await page.screenshot({ path: process.env.ROLE_SCREENSHOTS + '/queue-pending-' + page.viewportSize().width + '.png' })
  await row.getByTestId('hitl-open').click()
  await expect(page).toHaveURL(`/chat?session=${session}&request=${requestId}`)
  await expect(page.getByText('请导出本月的费用报告。', { exact: true })).toBeVisible()
  await expect(action).toBeEnabled()
  expect(decisions).toEqual([])
})

test('问答处理期间可离开再回来，并明确停止原任务', async ({ page }, testInfo) => {
  test.skip(!distReady(), 'Build frontend/dist first')
  const narrow = testInfo.project.name === 'tablet-768'
  if (narrow) await page.setViewportSize({ width: 390, height: 850 })
  await hostDistFromDisk(page.context(), { apiReply: { status: 200, body: '{}' } })
  await page.addInitScript(() => {
    localStorage.setItem('eb_token', 'running-task-fixture')
    localStorage.setItem('eb_user', 'running-task-tester')
    localStorage.setItem('eb_role', 'manager')
  })
  await page.route('**/api/v1/account', route => route.fulfill({
    json: { username: 'running-task-tester', role: 'manager', must_change_password: false },
  }))
  let submitted
  let cancelled
  let releaseAnswer
  const running = new Promise(resolve => { releaseAnswer = resolve })
  await page.route('**/api/v1/ask', async route => {
    submitted = route.request().postDataJSON().session_id
    await running
    await route.abort().catch(() => {})
  })
  await page.route('**/api/v1/ask/*/cancel', async route => {
    cancelled = new URL(route.request().url()).pathname.split('/').at(-2)
    await route.fulfill({ json: { cancelled: true } })
  })
  try {
    await page.goto('/chat')
    const input = page.getByTestId('chat-input')
    await input.fill('核对这个月的报销')
    await page.getByTestId('chat-send').click()
    await expect.poll(() => Boolean(submitted)).toBe(true)
    const nav = narrow ? 'mobile-nav-' : 'nav-'
    await page.getByTestId(nav + 'feed').click()
    await expect(page.getByTestId('feed-panel')).toBeVisible()
    expect(cancelled).toBeUndefined()
    await page.getByTestId(nav + 'chat').click()
    await expect(page.getByTestId('task-workflow')).toContainText('正在处理')
    await expect(page.getByText('核对这个月的报销', { exact: true })).toBeVisible()
    await page.getByTestId('chat-cancel').click()
    await page.getByTestId('chat-cancel-confirm-no').click()
    expect(cancelled).toBeUndefined()
    await page.getByTestId('chat-cancel').click()
    await page.getByTestId('chat-cancel-confirm-yes').click()
    await expect(page.getByTestId('chat-note')).toContainText('停止接收后续内容')
    await expect(input).toBeEnabled()
    expect(cancelled).toBe(submitted)
  } finally {
    releaseAnswer()
  }
})
