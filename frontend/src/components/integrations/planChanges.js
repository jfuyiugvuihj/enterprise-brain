import {fieldName} from './canvasHttp'

function normalized(value){
 if(Array.isArray(value))return value.map(normalized)
 if(value&&typeof value==='object')return Object.fromEntries(Object.keys(value).sort().map(k=>[k,normalized(value[k])]))
 return value
}
const equal=(a,b)=>JSON.stringify(normalized(a))===JSON.stringify(normalized(b))
const launch={manual:'手动',event:'外部事件',timer:'定时',workflow:'业务流程'}
export function changes(before,after,targets){
 const name=id=>targets.find(t=>t.id===id)?.name||'连接已不可见'
 const notes=[]
 const diff=(what,a,b)=>{if(a!==b)notes.push(what+'由“'+(a||'未设置')+'”改为“'+(b||'未设置')+'”')}
 if(!before)notes.push('首次发布到'+after.department)
 else{
  if(!!before.whole_order!==!!after.whole_order)notes.push(after.whole_order?'由单行改为整单采购，请核对每一行商品和总数。':'从整单改为仅处理单行。')
  if(!equal(before.supplies||[],after.supplies||[]))notes.push('在途或待采购量有变化，请核对重复补货风险。')
  diff('业务名称',before.name,after.name)
  diff('办理部门',before.department,after.department)
  diff('启动方式',launch[before.trigger],launch[after.trigger])
  if(!equal(before.condition,after.condition))notes.push('执行条件已更改，请核对哪些单据会发送。')
  if(before.interval!==after.interval||before.scheduled_number!==after.scheduled_number||before.workflow_id!==after.workflow_id)notes.push('启动来源、时间或指定单号有变化。')
  if(['line_from','revision_from','offset_from','offset_param'].some(k=>before[k]!==after[k]))notes.push('行号、修订或增量取值有变化，请核对重复登记风险。')
  for(const old of before.steps)if(!after.steps.some(s=>s.id===old.id))notes.push('移除'+(old.write?'接收方 '+name(old.binding_id)+' 的':'步骤 ')+old.name)
 }
 for(const [i,step] of after.steps.entries()){
  const old=before?.steps.find(s=>s.id===step.id)
  if(!old){
   notes.push(step.write?'新增接收方 '+name(step.binding_id)+' · '+step.name:'新增查询 '+step.name+' · '+name(step.binding_id))
   continue
  }
  const prefix=step.name+' · '
  if(before.steps.indexOf(old)!==i)notes.push(prefix+'移到第 '+(i+1)+' 步')
  diff('步骤名称',old.name,step.name)
  if(old.binding_id!==step.binding_id)notes.push(prefix+(step.write?'接收方':'查询系统')+'由 '+name(old.binding_id)+' 改为 '+name(step.binding_id)+'，请重新核对授权。')
  if(old.write!==step.write)notes.push(prefix+(step.write?'现在会写入对方系统':'改为只读'))
  if(!equal(old.outputs,step.outputs))notes.push(prefix+'返回内容或密级有变化')
  const prev=new Map(old.inputs.map(r=>[r.to,r]))
  for(const rule of step.inputs){
   const original=prev.get(rule.to)
   prev.delete(rule.to)
   if(equal(rule,original))continue
   const title=rule.label||fieldName(rule.to)
   if(original?.op==='fixed'&&rule.op==='fixed'&&original.options.value!==rule.options.value)diff(prefix+title,original.options.value,rule.options.value)
   else notes.push(prefix+(original?'修改':'新增')+'字段 '+title+'，请核对来源和单位。')
  }
  for(const row of prev.values())notes.push(prefix+'移除字段 '+(row.label||fieldName(row.to)))
  const settings=({id,name,inputs,outputs,binding_id,write,...rest})=>rest
  if(!equal(settings(old),settings(step)))notes.push(prefix+'接口、返回判断或查证设置已调整。')
 }
 if(!notes.length&&!equal(before,after))notes.push('其他配置已变化，请展开高级设置核对。')
 return notes.length?notes:['业务配置相同。重新发布仍需核对授权和单据。']
}
