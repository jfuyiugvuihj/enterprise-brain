import {it,expect} from 'vitest'
import {serviceStatus} from './templateStatus'

const record={name:'采购部',version:2,at:'2026-12-26T08:00:00Z'}
it.each([['ticket','written'],['expense','prechecked'],['directory','completed'],['ledger','completed']])(
 '%s 只有当前授权版本成功才可用',(key,state)=>{
   const check=(status,patch)=>serviceStatus(key,{[key]:status,[key+'_recent']:{...record,state,...patch}})
   expect(check('enabled').state).toBe('本企业可用')
   expect(check('enabled').last).toContain('第 2 版')
   for(const status of ['configured','missing','check','failed',undefined]){
     expect(check(status).last).not.toContain(record.name)
     expect(check(status).state).not.toBe('本企业可用')
   }
   for(const patch of [{version:null},{at:'无效日期'},{state:'failed'},{state:'received'}])
     expect(check('enabled',patch).state).toBe('已连接待核对')
   expect(serviceStatus(key,{[key]:'enabled'}).last).toContain('尚无')
 })
it('未核实写入和同步失败都不能作为成功展示',()=>{
 expect(serviceStatus('ticket',{ticket:'enabled',ticket_recent:{...record,state:'unknown'}}).state).toBe('有单待核实')
 expect(serviceStatus('directory',{directory:'check',directory_recent:{...record,state:'failed'}}).last).toContain('最近执行失败')
})
