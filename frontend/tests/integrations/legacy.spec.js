import {test,expect} from '@playwright/test'
import {enter,tab,capture} from './login'
test('管理入口保留原有八个页面及授权列表',async({page})=>{
  await enter(page)
  for (const name of ['知识助手发布','事件映射','问答记录','目录同步','连接器','业务流程','经营助手','应用授权']) {
    await tab(page,name)
    await expect(page.locator('.hub .sub [aria-current=page]')).toHaveText(name)
    await page.waitForLoadState('networkidle')
    if(['经营助手','业务流程'].includes(name)) {
      await expect(page.getByText('版本历史',{exact:true})).toBeVisible()
      await capture(page,(process.env.EB_TEST_URL.endsWith('18801')?'baseline':'current')+name)
    }
  }
  await expect(page.getByRole('button',{name:'注册应用'})).toBeVisible()
})
test('进入连接管理后可返回应用授权',async({page})=>{
  await enter(page)
  await tab(page,'连接管理')
  await expect(page.getByRole('button',{name:'添加连接'}).first()).toBeVisible()
  await tab(page,'应用授权')
  await expect(page.getByRole('button',{name:'注册应用'})).toBeVisible()
})
