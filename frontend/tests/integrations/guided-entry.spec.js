import {test,expect} from '@playwright/test'
import {enter,tab,capture} from './login'
test('第一次接入可以从四个入口找到无写入示例',async ({page})=>{
  await enter(page)
  const nav=page.getByRole('navigation',{name:'接入管理'})
  await expect(nav.getByRole('button',{name:'运行记录'})).toBeVisible()
  await capture(page,'entry')
  await expect(nav.getByRole('button')).toHaveText(['添加企业软件','创建自动化流程','我的应用','运行记录'])
  await tab(page,'创建自动化流程')
  await page.getByRole('button',{name:'缺货时准备采购草稿'}).click()
  await page.getByRole('button',{name:'先用示例试一次'}).click()
  await expect(page.getByText('仅演练，不会创建采购单')).toBeVisible()
  await expect(page.getByRole('button',{name:'正式发起'})).toHaveCount(0)
  await page.getByRole('button',{name:'退出演练'}).click()
  await expect(nav).toBeVisible()
})
