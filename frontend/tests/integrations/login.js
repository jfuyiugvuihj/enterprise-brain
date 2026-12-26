import {expect} from '@playwright/test'
export async function enter(page) {
  await page.goto('/')
  await page.getByPlaceholder('请输入用户名').fill('deliveryadmin')
  await page.getByPlaceholder('请输入密码').fill(process.env.EB_TEST_PASS)
  await page.getByRole('button',{name:'登录',exact:true}).click()
  if(page.viewportSize().width<600)await page.getByRole('button',{name:'打开导航'}).click()
  await page.getByText('外部应用管理',{exact:true}).first().click()
  await expect(page.getByRole('navigation',{name:'接入管理'})).toBeVisible()
}
export async function tab(p,label){
  const group=({'添加应用':'添加企业软件','连接器':'添加企业软件','工作流':'创建自动化流程','业务流程':'创建自动化流程','经营助手':'创建自动化流程','事件映射':'创建自动化流程','连接管理':'我的应用','应用授权':'我的应用','目录同步':'我的应用','知识助手发布':'我的应用','问答记录':'运行记录'})[label]
  await p.getByRole('navigation',{name:'接入管理'}).getByRole('button',{name:group||label,exact:true}).click()
  if(group)await p.locator('.hub .sub').getByRole('button',{name:label,exact:true}).click()
}
export async function capture(page,name) {
  if(process.env.EB_SHOTS) await page.screenshot({path:process.env.EB_SHOTS+'/'+name+'.png'})
}
