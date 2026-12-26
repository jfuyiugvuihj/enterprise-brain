// Summarize only capabilities granted for this department and this operation.
export function accessSummary(group, targets, isExpired) {
 const chosen=group.options.find(t=>t.id===group.value)
 if(chosen){
  const proof=chosen.tested_at?'最近成功读取 '+new Date(chosen.tested_at).toLocaleString('zh-CN',{hour12:false}):'尚未验证登录和读取，请先预演'
  const scope=group.id==='seller'?'可查订单和库存，本步只读':'有权创建采购草稿，发送前仍需复核'
  return scope+'。'+proof+'。'
 }
 if(group.options.length)return '请选择本部门已批准的软件。'
 const related=targets.filter(t=>group.ops.some(s=>t.config.permissions.some(p=>p.path===s.path&&p.method===s.method)))
 if(related.some(t=>isExpired(t)))return '授权已到期，请更新凭据并由另一人批准。'
 if(related.some(t=>t.state==='pending'))return '已申请，等待另一位管理员批准。'
 if(related.some(t=>t.state==='active')){
   return group.id==='seller'?'读取范围不完整，请核对订单和库存的读取权限。':'缺少采购写入权限或获批字段不匹配，请核对接收范围。'
 }
 return '尚无可用的'+group.label+'授权。可在下方申请，或请管理员协助。'
}

export function previewDifferences(before,after){
 if(!before||!after)return []
 const notes=[]
 const pick=(v,names)=> names.map(k=>v?.[k]).find(x=>x!=null)
 const compare=(name,x,y)=>{if(x!==y)notes.push(name+'从 '+(x??'未提供')+' 变为 '+(y??'未提供'))}
 for(const [name,step,keys] of [['订单数量','order',['quantity','qty']],['可用库存','stock',['available','free']],['原单修订','order',['revision']]]){
   compare(name,pick(before.values?.[step],keys),pick(after.values?.[step],keys))
 }
 const quantities=v=>new Map((v.purchase?.lines||[]).map(l=>[l.line+' · '+l.code,l.needed]))
 const left=quantities(before),right=quantities(after)
 for(const key of new Set([...left.keys(),...right.keys()]))compare('原单行 '+key+' 的补购数量',left.get(key),right.get(key))
 if(JSON.stringify(before.writes)!==JSON.stringify(after.writes))notes.push('接收方或准备发送的内容有变化，请逐行检查。')
 if(!notes.length&&JSON.stringify(before.values)!==JSON.stringify(after.values))notes.push('查询结果已变化，请核对原单和返回字段。')
 return notes.length?notes:['本次读取的内容和发送计划与上次相同。']
}

// A saved correspondence is reusable only on the same published plan and bindings.
export function approvedFor(graph, published, index){
 if(!published||published.department!==graph.department)return []
 const op=graph.steps[index],old=published.steps.find(s=>s.id===op.id)
 const identical=(x,y)=>x&&y&&x.binding_id&&x.binding_id===y.binding_id&&x.method===y.method&&x.path===y.path
 if(!identical(op,old))return []
 return old.inputs.flatMap(r=>{
  if(!r.from||(r.op&&r.op!=='copy'))return []
  const [step]=r.from.split('.')
  if(step!=='input'&&!identical(graph.steps.slice(0,index).find(s=>s.id===step),published.steps.find(s=>s.id===step)))return []
  return [{approved:true,from:r.from,to:r.to}]
 })
}
