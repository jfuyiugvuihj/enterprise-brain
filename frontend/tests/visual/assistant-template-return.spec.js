import { expect, test } from '@playwright/test'
import { distReady, hostDistFromDisk } from './support/static-site.js'

test('返回原问答并保留各分析模板的未发送内容', async ({ page }, testInfo) => {
  test.skip(!distReady(), 'Build frontend/dist first')
  if (testInfo.project.name === 'tablet-768') await page.setViewportSize({ width: 390, height: 850 })
  await hostDistFromDisk(page.context(), { apiReply: { status: 200, body: '{}' } })
  await page.addInitScript(() => {
    localStorage.setItem('eb_token', 'template-return-fixture')
    localStorage.setItem('eb_user', 'template-return-tester')
    localStorage.setItem('eb_role', 'staff')
  })
  await page.route('**/api/v1/account', route => route.fulfill({
    json: { username: 'template-return-tester', role: 'staff', must_change_password: false },
  }))
  await page.route('**/api/v1/sessions/previous-question', route => route.fulfill({
    json: { messages: [
      { role: 'user', content: '上一条问答' },
      { role: 'assistant', content: '这是一条历史回答。' },
    ] },
  }))

  await page.goto('/chat?session=previous-question&lane=qa')
  const input = page.getByTestId('chat-input')
  await expect(page.getByText('这是一条历史回答。', { exact: true })).toBeVisible()
  await input.fill('还没有发送的问题')
  await page.getByRole('button', { name: '选择分析模板', exact: true }).click()
  await page.getByTestId('assistant-template-trend').click()
  await expect(input).toHaveValue(/请分析变化趋势/)
  await input.fill('')
  await expect(input).toHaveValue('')
  await expect(page.getByRole('button', { name: '返回原对话', exact: true })).toBeVisible()
  await page.getByRole('button', { name: '更换模板', exact: true }).click()
  await page.getByTestId('assistant-template-breakdown').click()
  await input.fill('只比较华东和华南')
  await page.getByRole('button', { name: '返回原对话', exact: true }).click()
  await expect(input).toHaveValue('还没有发送的问题')
  await expect(page.getByText('这是一条历史回答。', { exact: true })).toBeVisible()
  await expect(page).toHaveURL(url => url.searchParams.get('session') === 'previous-question'
    && url.searchParams.get('lane') === 'qa')
  await page.getByRole('button', { name: '选择分析模板', exact: true }).click()
  await page.getByTestId('assistant-template-breakdown').click()
  await expect(input).toHaveValue('只比较华东和华南')
  await page.getByRole('button', { name: '更换模板', exact: true }).click()
  await page.getByTestId('assistant-template-trend').click()
  await expect(input).toHaveValue('')
  const navigationPrefix = testInfo.project.name === 'tablet-768' ? 'mobile-nav-' : 'nav-'
  await page.getByTestId(navigationPrefix + 'feed').click()
  await expect(page.getByTestId('feed-panel')).toBeVisible()
  await page.getByTestId(navigationPrefix + 'chat').click()
  await expect(input).toHaveValue('')
  await page.getByRole('button', { name: '返回原对话', exact: true }).click()
  await expect(input).toHaveValue('还没有发送的问题')
})
