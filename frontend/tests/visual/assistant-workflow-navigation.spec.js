import { expect, test } from '@playwright/test'
import { hostDistFromDisk } from './support/static-site.js'

const filename = '二季度明细.csv'

async function workspace(page, testInfo) {
  if (testInfo.project.name === 'tablet-768') await page.setViewportSize({ width: 377, height: 844 })
  await hostDistFromDisk(page.context(), { apiReply: { status: 200, body: '{}' } })
  await page.route('**/api/v1/account', route => route.fulfill({ json: { username: 'workflow-tester', role: 'manager', must_change_password: false } }))
  await page.addInitScript(() => {
    localStorage.setItem('eb_token', 'workflow-fixture')
    localStorage.setItem('eb_user', 'workflow-tester')
    localStorage.setItem('eb_role', 'manager')
  })
}

function history(question, answer) {
  return { messages: [{ role: 'user', content: question }, { role: 'assistant', content: answer }] }
}

test('从原问答切到资料并准备分析，放弃后回到原题', async ({ page }, testInfo) => {
  await workspace(page, testInfo)
  await page.route('**/api/v1/**', route => {
    const path = new URL(route.request().url()).pathname
    if (path.endsWith('/sessions/working-question')) return route.fulfill({ json: history('原来的问题', '原问题的历史回答') })
    if (path.endsWith('/data-files')) return route.fulfill({ json: { files: [{ filename }] } })
    if (path.endsWith('/preview')) return route.fulfill({ json: {
      filename, version_id: 'detail:v2', columns: ['金额'], rows: [{ 金额: 100 }], profile: { columns: [{ name: '金额', dtype: 'int64' }] },
    } })
    return route.fallback()
  })
  await page.goto('/chat?session=working-question&lane=qa')
  await expect(page.getByText('原问题的历史回答', { exact: true })).toBeVisible()
  const input = page.getByTestId('chat-input')
  await input.fill('原问题里的未发送追问')
  await page.getByTestId(testInfo.project.name === 'tablet-768' ? 'mobile-nav-feed' : 'nav-feed').click()
  await page.getByRole('tab', { name: '经营数据', exact: true }).click()
  await page.getByTestId('data-prepare-analysis').click()
  await expect(input).toHaveValue(/请分析这份经营数据/)
  await expect(page.getByTestId('chat-data-table-face')).toContainText(filename)
  await input.fill('新分析先比较这张表的两个部门')
  await page.getByRole('button', { name: '选择分析模板', exact: true }).click()
  await page.getByTestId('assistant-template-trend').click()
  await expect(page.getByRole('button', { name: '返回原问题', exact: true })).toHaveCount(0)
  await input.clear()
  await page.getByRole('button', { name: '返回原对话', exact: true }).click()
  await expect(input).toHaveValue('新分析先比较这张表的两个部门')
  await expect(page.getByTestId('chat-data-table-face')).toContainText(filename)
  await page.getByRole('button', { name: '返回原问题', exact: true }).click()
  await expect(input).toHaveValue('原问题里的未发送追问')
  await expect(input).toBeFocused()
  await expect(page.getByText('原问题的历史回答', { exact: true })).toBeVisible()
  await expect(page).toHaveURL(url => url.searchParams.get('session') === 'working-question' && url.searchParams.get('lane') === 'qa')
})

test('历史会话按最后一次选择打开，晚到的结果不会抢回页面', async ({ page }, testInfo) => {
  await workspace(page, testInfo)
  let completeOld
  const holdOld = new Promise(resolve => { completeOld = resolve })
  let beginOld
  const oldStarted = new Promise(resolve => { beginOld = resolve })
  await page.route('**/api/v1/**', async route => {
    const path = new URL(route.request().url()).pathname
    if (path.endsWith('/sessions')) return route.fulfill({ json: { sessions: [
      { id: 'slow-conversation', title: '较慢的会话', msg_count: 1 },
      { id: 'chosen-conversation', title: '最后点的会话', msg_count: 1 },
    ] } })
    if (path.endsWith('/sessions/slow-conversation')) {
      beginOld()
      await holdOld
      return route.fulfill({ json: history('较慢的会话', '迟到的历史答案') })
    }
    if (path.endsWith('/sessions/chosen-conversation')) return route.fulfill({
      json: history('最后点的会话', '最后选择的历史答案'),
    })
    return route.fallback()
  })
  await page.goto('/chat')
  await page.getByTestId('sidebar-toggle').click()
  await page.getByTestId('session-pull').click()
  const slow = page.locator('.session-item').filter({ hasText: '较慢的会话' })
  const chosen = page.locator('.session-item').filter({ hasText: '最后点的会话' })
  try {
    await slow.click()
    await oldStarted
    await chosen.click()
    await expect(chosen).toHaveClass(/active/)
    const response = page.waitForResponse(res => res.url().endsWith('/sessions/slow-conversation'))
    completeOld()
    await response
    await expect(page.getByTestId('chat-input')).toBeVisible()
    await expect(chosen).toHaveClass(/active/)
    await expect(page.getByText('最后选择的历史答案', { exact: true })).toBeVisible()
    await expect(page.getByText('迟到的历史答案', { exact: true })).toHaveCount(0)
    const input = page.getByTestId('chat-input')
    await input.fill('第二条会话的追问')
    await slow.click()
    await expect(input).toHaveValue('')
    await input.fill('第一条会话的追问')
    await chosen.click()
    await expect(input).toHaveValue('第二条会话的追问')
  } finally {
    completeOld()
  }
})

test('确认报告后连接中断，重新查看结果找回同一份报告', async ({ page }, testInfo) => {
  await workspace(page, testInfo)
  const session = 'report-recovery'
  const approval = 'report-recovery-approval'
  let approvalCalls = 0
  let disconnected = true
  let reportAvailable = false
  const completed = '费用简报完成。[下载报告](/api/v1/artifacts/recovered-report/download)'
  await page.route('**/api/v1/**', route => {
    const path = new URL(route.request().url()).pathname
    if (path.endsWith('/ask')) return route.fulfill({
      contentType: 'text/event-stream',
      body: 'event: hitl\n' + 'data: ' + JSON.stringify({ pending: ['export'], labels: ['生成报告'], approval_id: approval }) + '\n\n',
    })
    if (path.endsWith('/approve')) {
      approvalCalls += 1
      const submitted = route.request().postDataJSON()
      expect(submitted.approval_id).toBe(approval)
      return route.abort('internetdisconnected')
    }
    if (path.includes('/hitl/decision/')) {
      return disconnected ? route.abort('internetdisconnected') : route.fulfill({ json: { ledger_status: 'resumed' } })
    }
    if (path.includes('/sessions/')) {
      return route.fulfill({ json: reportAvailable ? history('生成费用简报', completed) : { messages: [] } })
    }
    return route.fallback()
  })
  await page.goto('/chat?session=' + session + '&lane=report')
  await page.getByTestId('chat-input').fill('生成费用简报')
  await page.getByTestId('chat-send').click()
  const confirm = page.getByTestId('hitl-approve-chat')
  await expect(confirm).toBeEnabled()
  await confirm.click()
  const refresh = page.getByRole('button', { name: '重新查看结果', exact: true })
  await expect(refresh).toBeEnabled()
  await expect(confirm).toBeDisabled()
  await expect(page.getByTestId('task-workflow')).toContainText('待核对操作结果')
  disconnected = false
  await refresh.click()
  await expect(page.getByText('已收到确认，暂时还没读到报告。可重新查看结果。')).toBeVisible()
  await expect(confirm).toBeDisabled()
  reportAvailable = true
  await refresh.click()
  await expect(page.getByTestId('task-workflow')).toContainText('报告已生成')
  await expect(page.getByTestId('workflow-open-report')).toBeVisible()
  await expect(page.getByText('费用简报完成。', { exact: false }).first()).toBeVisible()
  await expect(confirm).toHaveCount(0)
  await expect(page.getByTestId('report-activity-status')).toHaveCount(0)
  const preview = page.waitForRequest(request => request.url().endsWith('/artifacts/recovered-report/content'))
  await page.getByTestId('workflow-open-report').click()
  await preview
  await expect(page.getByTestId('chat-report-preview')).toBeVisible()
  expect(approvalCalls).toBe(1)
})
