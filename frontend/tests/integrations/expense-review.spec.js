import {test,expect} from '@playwright/test'
import {capture} from './login'
test('结算部经理重启后核对不同发生日的限额并退回第二笔',async({page:p})=>{
 test.skip(!process.env.EB_COST_REVIEW)
 await p.goto('/')
 await p.getByPlaceholder('请输入用户名').fill('costmanager')
 await p.getByPlaceholder('请输入密码').fill(process.env.EB_COST_REVIEW)
 await p.getByRole('button',{name:'登录',exact:true}).click()
 await p.getByText('待办事项',{exact:true}).first().click()
 const rows=p.locator('.work article')
 const second=rows.filter({hasText:'OA-TAXI-004'})
 await expect(second).toContainText('超额 40.00',{timeout:45000})
 await expect(rows.filter({hasText:'OA-TAXI-003'})).toContainText('超额 10.00')
 await capture(p,'two-policies')
 await second.getByText('退回',{exact:true}).click()
 await p.getByText('确认复核',{exact:true}).click()
 await expect(p.getByText('已退回，没有写入。')).toBeVisible({timeout:35000})
 await expect(second).toHaveCount(0)
})
