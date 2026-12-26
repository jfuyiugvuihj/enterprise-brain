import { test, expect } from '@playwright/test'
import { enter, tab, capture } from './login'

test('管理员从目录同步核对改名后的网盘文件、原知识库名和版本', async ({page}) => {
  test.skip(!process.env.EB_UC_CLOUD_FILE || !process.env.EB_UC_CLOUD_OLD)
  await enter(page)
  await tab(page, '目录同步')
  const folder = page.locator('article').filter({hasText: '· Nextcloud'}).first()
  await folder.getByRole('button', {name: '查看文件'}).click()
  const file = folder.getByText(process.env.EB_UC_CLOUD_FILE, {exact: true})
  await expect(file).toBeVisible()
  const row = file.locator('../..')
  await expect(row).toContainText(process.env.EB_UC_CLOUD_OLD)
  await expect(row).toContainText('第 2 版')
  await expect(row).toContainText('网盘文件编号')
  for (const [width, height] of [[1440, 980], [390, 844]]) {
    await page.setViewportSize({width, height})
    await row.scrollIntoViewIfNeeded()
    await expect(row).toBeVisible()
    await capture(page, 'cloud-v2-' + width)
  }
  await folder.getByRole('button', {name:'收起文件'}).click()
  await expect(file).not.toBeVisible()
})
