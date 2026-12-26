import {test,expect} from '@playwright/test'
import {enter,tab,capture} from './login'

test.skip(process.env.EB_HTTP_LAB!=='eb25lab','需要隔离的写后丢响应验收环境')

for(const [width,resend] of [[320],[390],[768],[1440],[390,true]]) test(resend?'未登记只查询，复核人取消后明确补发':'写后丢响应由复核人查询回执 '+width,async({page:p,browser,baseURL})=>{
 const reviewer=await browser.newPage({baseURL,viewport:{width,height:900}})
 test.skip(resend&&process.env.EB_HTTP_RETRY_LAB!=='eb25lab','需要明确未登记的验收接口')
 const number=resend?'RESEND':'LOST-'+width
 const s=p.locator('.studio'),r=reviewer.locator('.studio')
 const click=(el,name)=>el.getByRole('button',{name,exact:true}).first().click()
 const shot=async(page,name)=>{
  await capture(page,(resend?'retry-':'reconcile-')+width+'-'+name)
  expect(await page.locator('.studio').evaluate(el=>el.scrollWidth-el.clientWidth)).toBeLessThanOrEqual(2)
 }
 try{
  await p.setViewportSize({width,height:900})
  await enter(p);await tab(p,'添加应用')
  const plan=s.locator('article').filter({hasText:resend?'回执查证':'订单缺货提醒'}).filter({has:p.getByRole('button',{name:'发起业务',exact:true})}).first()
  await expect(plan).toBeVisible()
  await plan.getByRole('button',{name:'发起业务',exact:true}).click()
  await s.getByLabel('单号',{exact:true}).fill(number)
  await shot(p,'before')
  await click(s,'确认发起')
  await expect(s.getByText('等待复核',{exact:true})).toBeVisible()
  await expect(s.getByRole('heading',{name:'原始单据 '+number})).toBeVisible()
  await shot(p,'waiting')
  await reviewer.goto('/')
  await reviewer.getByPlaceholder('请输入用户名').fill('reviewer25')
  await reviewer.getByPlaceholder('请输入密码').fill(process.env.EB_TEST_PASS)
  await reviewer.getByRole('button',{name:'登录',exact:true}).click()
  if(width<600)await reviewer.getByRole('button',{name:'打开导航'}).click()
  await reviewer.getByText('外部应用管理',{exact:true}).first().click()
  await tab(reviewer,'添加应用')
  await click(r,'等待复核 · 查看')
  await expect(r.getByRole('heading',{name:'原始单据 '+number})).toBeVisible()
  reviewer.once('dialog',d=>d.accept())
  await click(r,'确认并发送')
  await expect(r.getByText('对方结果待核实',{exact:true})).toBeVisible()
  await shot(reviewer,'unknown')
  await click(r,'查询对方记录')
  if(resend){
   await expect(r.getByText(/尚未登记/)).toBeVisible()
   await shot(reviewer,'absent')
   reviewer.once('dialog',d=>d.dismiss())
   await click(r,'确认补发一次')
   await expect(r.getByText('对方结果待核实',{exact:true})).toBeVisible()
   await click(r,'查询对方记录')
   await expect(r.getByText(/尚未登记/)).toBeVisible()
   reviewer.once('dialog',d=>d.accept())
   await click(r,'确认补发一次')
   await expect(r.getByRole('link',{name:/打开接收方记录/})).toHaveAttribute('href','https://purchasing:8443/purchase/PO-101')
  }
  await expect(r.getByText('接收方回执 PO-101')).toBeVisible()
  await expect(r.getByText('已发送且对方确认',{exact:true})).toBeVisible()
  await shot(reviewer,'receipt')
  await click(r,'保存并返回')
  await expect(r.getByText('执行记录与复核',{exact:true})).toBeVisible()
 }catch(e){
  await capture(p,'reconcile-'+width+'-owner-failure')
  await capture(reviewer,'reconcile-'+width+'-review-failure')
  throw e
 }finally{await reviewer.close()}
})
test('全程 Tab 键接入、复核和丢回执查证',async({page,browser,baseURL})=>{
 test.setTimeout(90000)
 const other=await browser.newPage({baseURL})
 const order='LOST-KEY-'+Date.now()
 const button=(s,name)=>s.getByRole('button',{name,exact:true}).first()
 async function reach(p,target,key='Enter'){
  await expect(target).toBeVisible()
  for(let i=0;i<500;i++){
   if(await target.evaluate(el=>el.matches(':focus'))){
    if(key)await p.keyboard.press(key)
    return
   }
   await p.keyboard.press('Tab')
  }
  throw Error('Tab 无法到达 '+target)
 }
 async function login(p,user){
  await p.goto('/')
  await reach(p,p.getByPlaceholder('请输入用户名'),null)
  await p.keyboard.insertText(user)
  await reach(p,p.getByPlaceholder('请输入密码'),null)
  await p.keyboard.insertText(process.env.EB_TEST_PASS)
  await reach(p,button(p,'登录'))
  await reach(p,button(p,'外部应用管理'))
  await reach(p,button(p.getByRole('navigation',{name:'接入管理'}),'添加企业软件'))
  await reach(p,button(p.locator('.hub .sub'),'添加应用'))
  return p.locator('.studio')
 }
 try{
  const s=await login(page,'deliveryadmin')
  const select=name=>reach(page,button(s,name))
  await s.getByLabel('查找模板').fill('订单缺货提醒')
  await select('使用此模板')
  await expect(s.getByText('草稿已保存',{exact:false})).toBeVisible()
  for(const [i,name] of ['orders','storehouse','purchasing'].entries()){
   const f=s.getByLabel('使用哪个系统').nth(i)
   await reach(page,f,'Home');await page.keyboard.type(name);await page.keyboard.press('Enter')
   await expect(f).not.toHaveValue('')
  }
  await reach(page,s.getByLabel('真实业务单号'),null)
  await page.keyboard.type(order)
  await select('测试连接并预演')
  await reach(page,s.getByLabel('已核对接收方'),'Space')
  await select('发布到财务部')
  await expect(s.getByText('已发布。',{exact:false})).toBeVisible()
  await select('发起业务')
  await reach(page,s.getByLabel('单号',{exact:true}),null)
  await page.keyboard.type(order)
  await select('确认发起')
  await expect(s.getByText('等待复核',{exact:true})).toBeVisible()
  const r=await login(other,'reviewer25')
  const review=name=>reach(other,button(r,name))
  await review('等待复核 · 查看')
  await expect(r.getByText('原始单据 '+order)).toBeVisible()
  other.once('dialog',d=>d.accept())
  await review('确认并发送')
  await review('查询对方记录')
  await expect(r.getByText('接收方回执 PO-101')).toBeVisible()
  await capture(other,'keyboard-confirmed')
  await review('保存并返回')
  await expect(r.getByText('执行记录与复核',{exact:true})).toBeVisible()
 }finally{await other.close()}
})
