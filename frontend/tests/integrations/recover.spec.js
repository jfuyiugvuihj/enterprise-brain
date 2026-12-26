import { test, expect } from '@playwright/test'
import { enter, tab, capture } from './login'

async function inspectRun(page, ticket) {
  test.skip(!ticket || !/^\d+$/.test(ticket), '需要指定隔离环境的工单号')
  await enter(page)
  await tab(page, '运行记录')
  await page.getByPlaceholder('搜索工单号').fill(ticket)
  const click = name => page.getByRole('button', {name, exact: true}).last().click()
  await click('查询记录')
  await page.locator('.work article').filter({hasText: ticket}).getByText('查看过程').click()
  return click
}

test('查证原单后只补未送达的通知', async ({page}) => {
  const click = await inspectRun(page, process.env.EB_UC_INTERRUPTED)
  await expect(page.locator('.work h3')).toContainText('等待原单查证')
  await expect(page.getByText('仅补发通知', {exact: true})).toHaveCount(0)
  await click('只读查证原单')
  await expect(page.getByText('仅补发通知', {exact: true})).toBeVisible()
  await capture(page, 'missing-notification')
  await click('仅补发通知')
  await click('返回')
  await click('仅补发通知')
  const sent = page.waitForResponse(r => r.url().endsWith('/retry-notice'))
  await click('确认补发')
  expect((await sent).status()).toBe(200)
  await expect(page.locator('.work h3')).toContainText('已核实原单与通知')
  await expect(page.getByText('仅补发通知', {exact: true})).toHaveCount(0)
  await capture(page, 'verified-retry')
})

test('重开已核实的记录不再显示补发操作', async ({page}) => {
  await inspectRun(page, process.env.EB_UC_VERIFIED)
  await expect(page.locator('.work h3')).toContainText('已核实原单与通知')
  await expect(page.getByText('仅补发通知', {exact: true})).toHaveCount(0)
  await capture(page, 'verified-notification')
})
