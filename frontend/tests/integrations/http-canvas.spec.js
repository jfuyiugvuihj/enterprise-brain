import {test,expect} from '@playwright/test'
import {enter,tab,capture} from './login'
test.skip(process.env.EB_HTTP_LAB!=='eb26mix'||process.env.EB_TEST_URL!=='http://127.0.0.1:18861','独立 ERP 联调环境')
const btn=(p,name)=>p.getByRole('button',{name,exact:true})
for(const [width,template,plan,num,source,op] of [[1440,'空白流程','客户订单转询价','1','SALE-B-1042','读取商品库存'],[390,'费用预审','销售缺货转供应商采购','2','S00002','核对供应商商品']]){
 test('画布接入与预演 '+width,async({page:p})=>{
  await p.setViewportSize({width,height:950})
  p.on('pageerror',e=>console.log(e.message))
  await enter(p)
  await tab(p,'工作流')
  const wf=p.locator('.wf')
  try{
   await btn(wf,'新建工作流').click()
   await btn(wf,template).click()
   await wf.getByLabel('流程名称').fill(plan+width)
   if(width===390){
    await wf.getByLabel('指定复核人').selectOption({label:'reviewer26'})
    await wf.getByLabel('在哪一步后查询').selectOption({label:'金额与日期映射'})
   }
   await wf.getByLabel('接入已发布业务').selectOption({label:plan+' · 第 1 版 · 财务部'})
   await btn(wf,'插入查询与复核步骤').click()
   await expect(wf.locator('.steps').getByText(op,{exact:true})).toHaveCount(1)
   await wf.getByLabel('业务单号').fill(num)
   await wf.locator('.designer').scrollIntoViewIfNeeded()
   await expect(wf).not.toContainText('undefined')
   await capture(p,'canvas-'+width)
   await btn(wf,'试运行').click()
   await expect(wf.locator('.preview')).toContainText(source)
   await expect(wf.locator('.preview')).toContainText('0018')
   await expect(wf.locator('.preview')).toContainText('未发送')
   await wf.locator('.preview').scrollIntoViewIfNeeded()
   await capture(p,'trial-'+width)
   expect(await wf.evaluate(el=>el.scrollWidth-el.clientWidth)).toBeLessThanOrEqual(2)
   await btn(wf,'发布').click()
   await p.getByLabel('我已核对该高影响动作的目标、身份和字段').check()
   await capture(p,'publish-'+width)
   await btn(p,'确认').click()
   await expect(wf.getByRole('status')).toContainText('已发布第 1 版')
   await btn(wf,'运行第 1 版').click()
   await btn(p,'确认').click()
   await expect(p.getByText('返回记录',{exact:true})).toBeVisible()
   await expect(p.getByText(width===390?/请由 reviewer26/:/查看发送内容与复核/).first()).toBeVisible({timeout:16000})
   await capture(p,'run-'+width)
  }catch(e){
   console.log((await p.locator('[role=alert]').allTextContents()).slice(-2))
   await capture(p,'defect-'+width)
   throw e
  }
 })
}
for(const [width,name,source] of [[390,'销售缺货转供应商采购','S00002'],[1440,'客户订单转询价','SALE-B-1042']]){
 test('复核并核对 ERP 回执 '+width,async({page:p})=>{
  test.skip(process.env.EB_CONFIRM_ERP!=='eb26mix','需隔离的待复核 ERP 单据')
  await p.setViewportSize({width,height:960})
  await p.goto('/')
  await p.getByPlaceholder('请输入用户名').fill('reviewer26')
  await p.getByPlaceholder('请输入密码').fill(process.env.EB_TEST_PASS)
  await btn(p,'登录').click()
  if(width<600)await btn(p,'打开导航').click()
  await btn(p,'外部应用管理').first().click()
  await tab(p,'添加应用')
  const s=p.locator('.studio')
  await s.getByLabel('查找执行记录').fill(name)
  await btn(s,'等待复核 · 查看').click()
  await expect(s).toContainText(source)
  await expect(s).toContainText('0018')
  await expect(s).toContainText('数量 5')
  await btn(s,'确认并发送').scrollIntoViewIfNeeded()
  await capture(p,'before-'+width)
  p.once('dialog',d=>d.accept())
  const sent=p.waitForResponse(r=>r.url().endsWith('/confirm'))
  await btn(s,'确认并发送').click()
  const response=await sent
  if(!response.ok()){await capture(p,'confirm-error-'+width);throw Error('接收状态 '+response.status())}
  const rec=s.getByText(/接收方回执 [1-9]/)
  await expect(rec).toBeVisible()
  await rec.scrollIntoViewIfNeeded()
  await capture(p,'confirmed-'+width)
  console.log(source,await rec.innerText())
 })
}
for(const [width,title,vendor,systems,num,source] of [
 [390,'Odoo 销售明细转 Dolibarr 采购','1',['Odoo 销售与库存','Odoo 销售与库存','Dolibarr 供应商采购','Dolibarr 供应商采购'],'2','S00002'],
 [1440,'Dolibarr 客户订单转 Odoo 询价','6',['Dolibarr 订单仓库','Dolibarr 订单仓库','Odoo 采购询价'],'1','SALE-B-1042']
]){
 test('模板复验 '+width,async({page:p})=>{
  await p.setViewportSize({width,height:960})
  await enter(p)
  await tab(p,'添加应用')
  const s=p.locator('.studio')
  try{
   await s.getByLabel('查找模板').fill(title)
   await btn(s,'使用此模板').click()
   const supplier=s.getByLabel('供应商编号',{exact:true})
   await expect(supplier).toHaveValue('')
   await supplier.fill(vendor)
   if(width===1440){
    const codes=s.getByPlaceholder('A=已办,B=待办')
    await expect(codes).toHaveValue('')
    await codes.fill('0018=1')
    await codes.press('Tab')
   }
   for(const [i,name] of systems.entries()){
    await s.getByLabel('使用哪个系统').nth(i).selectOption({label:name+' · 财务部'},{timeout:3500})
   }
   await s.getByLabel('真实业务单号').fill(num)
   await btn(s,'测试连接并预演').click()
   await expect(s).toContainText('预演成功 · 未写入任何系统')
   for(const v of ['缺货 5 件',source,'数量 5','0018'])await expect(s).toContainText(v)
   await s.getByText('已核对接收方、字段和单位').scrollIntoViewIfNeeded()
   expect(await s.evaluate(el=>el.scrollWidth-el.clientWidth)).toBeLessThanOrEqual(2)
   await capture(p,'final-'+width)
  }catch(e){
   console.log((await s.locator('[role=alert]').allTextContents()).slice(-3))
   await capture(p,'error-'+width)
   throw e
  }
 })
}
test('混排拆分与撤销',async({page:p})=>{
 await p.setViewportSize({width:390,height:960})
 await enter(p)
 await tab(p,'工作流')
 const wf=p.locator('.wf')
 try{
  await btn(wf,'新建工作流').click()
  await btn(wf,'费用预审').click()
  await wf.getByLabel('流程名称').fill('费用与采购分步核对')
  await wf.getByLabel('指定复核人').selectOption({label:'reviewer26'})
  await wf.getByLabel('在哪一步后查询').selectOption({label:'金额与日期映射'})
  await wf.getByLabel('接入已发布业务').selectOption({label:'销售缺货转供应商采购 · 第 1 版 · 财务部'})
  await btn(wf,'插入查询与复核步骤').click()
  await wf.getByLabel('读取销售明细 · 在哪一步后查询').selectOption({label:'接收报销样例'},{timeout:3500})
  await wf.getByLabel('核对供应商商品 · 在哪一步后查询').selectOption({label:'查发生日限额'},{timeout:3500})
  await btn(wf,'移除接入步骤').click()
  await expect(wf.locator('.steps li')).toHaveCount(6)
  await btn(wf,'撤销').click()
  const order=await wf.locator('.steps li button').allTextContents()
  expect(order.slice(0,6)).toEqual(['接收报销样例','读取销售明细','金额与日期映射','核对可用库存','查发生日限额','核对供应商商品'])
  await wf.getByLabel('业务单号').fill('2')
  await wf.getByLabel('核对可用库存 · 在哪一步后查询').scrollIntoViewIfNeeded()
  await capture(p,'split-config')
  await wf.locator('.steps li').first().scrollIntoViewIfNeeded()
  await capture(p,'split-steps')
  await btn(wf,'试运行').click()
  await expect(wf.locator('.preview')).toContainText('S00002')
  await expect(wf.locator('.preview')).toContainText('0018')
  await btn(wf,'发布').click()
  await p.getByLabel('我已核对该高影响动作的目标、身份和字段').check()
  await btn(p,'确认').click()
  await expect(wf.getByRole('status')).toContainText('已发布第 1 版')
  await btn(wf,'运行第 1 版').click()
  await btn(p,'确认').click()
  await expect(p.getByText(/请由 reviewer26/).first()).toBeVisible({timeout:15000})
  await capture(p,'split-run')
 }catch(e){
  console.log((await p.locator('[role=alert]').allTextContents()).slice(-2))
  await capture(p,'split-error')
  throw e
 }
})
for(const width of [320,768]){
 test('补足库存后重开混排草稿 '+width,async({page:p})=>{
  await p.setViewportSize({width,height:960})
  await enter(p)
  await tab(p,'工作流')
  const wf=p.locator('.wf')
  const entry=wf.locator('article').filter({hasText:'费用与采购分步核对'}).filter({hasText:'第 1 版运行中'})
  await expect(btn(entry,'打开')).toBeEnabled()
  await btn(entry,'打开').press('Enter')
  const input=wf.getByLabel('业务单号')
  await input.fill('2')
  await expect(btn(wf,'试运行')).toBeEnabled()
  await btn(wf,'试运行').press('Enter')
  const preview=wf.locator('.preview')
  await expect(preview).toContainText('本次无需向接收方写入')
  await expect(preview).toContainText('可用库存 8')
  await expect(preview).toContainText('S00002')
  await preview.scrollIntoViewIfNeeded()
  await capture(p,'restock-'+width)
  expect(await wf.evaluate(el=>el.scrollWidth-el.clientWidth)).toBeLessThanOrEqual(2)
  await expect(btn(wf,'返回列表')).toBeEnabled()
  await btn(wf,'返回列表').press('Enter')
  await expect(btn(entry,'打开')).toBeVisible()
 })
}
