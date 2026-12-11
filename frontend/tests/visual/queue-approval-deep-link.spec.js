import { expect, test } from '@playwright/test'
import { distReady, hostDistFromDisk } from './support/static-site.js'

test('a cold report link restores the pending confirmation from the queue receipt', async ({ page }) => {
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
  await page.route('**/api/v1/**', async route => {
    const path = new URL(route.request().url()).pathname
    if (path.endsWith('/account')) {
      return route.fulfill({ json: { username: 'queue-history-tester', role: 'manager', must_change_password: false } })
    }
    if (path.endsWith('/sessions/' + session)) {
      // Return history after the panel's initial queue restore has run.
      await new Promise(resolve => setTimeout(resolve, 350))
      return route.fulfill({ json: { messages: [
        { role: 'user', content: 'Generate the selected report.', steps: [{ type: 'queue_receipt', request_id: requestId }] },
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
  await expect(page.getByTestId('deep-link-badge')).toBeVisible()
  await expect(page.getByTestId('deep-link-note')).toHaveCount(0)
  await action.click()
  await expect(page).toHaveURL(`/approval?session=${session}&approval=${approvalId}`)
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
