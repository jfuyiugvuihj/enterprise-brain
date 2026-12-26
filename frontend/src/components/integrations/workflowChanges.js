import {types,ports} from './graph'
import {fieldName} from './canvasHttp'
const triggerLabels={manual:'手动运行',event:'费用事件',incoming:'新客户来信',schedule:'定时检查'}
const display=t=>types[t]?.[0]||'原步骤'
function stable(value){
 if(Array.isArray(value))return value.map(stable)
 return value&&typeof value==='object'?
   Object.fromEntries(Object.keys(value).sort().filter(k=>value[k]!==''&&value[k]!=null).map(k=>[k,stable(value[k])])):value
}
export function describePolicy(rules=[],fallback){
 const bands=rules.map(r=>'不超过 '+(r.up_to??'待填')+' 元交给 '+(r.reviewer||'待选人员'))
 if(fallback!==undefined)bands.push((rules.length?'超过最高档交给 ':'复核人 ')+(fallback||'未指定'))
 return bands.join('，')||'未设金额档'
}
export function linkedCalculations(graph, field){
 const name=field.name.trim()
 return name?(graph.calculations||[]).filter(r=>r.left===name||r.right===name):[]
}
export function renameResult(graph, field, value){
 const name=value.trim()
 if(!name)return '请填写汇合结果名称。'
 if(graph.merge_fields.some(f=>f!==field&&f.name.trim()===name)||
    graph.calculations?.some(r=>r.name.trim()===name))return '这个名称已使用，请换一个名称。'
 const previous=field.name.trim()
 for(const rule of linkedCalculations(graph,field)){
   if(rule.left===previous)rule.left=name
   if(rule.right===previous)rule.right=name
 }
 field.name=name
}

function resultChanges(from,to,lines,plans){
 const describe=(g,path,other=false)=>{
   const id=other?g.alternate_id:g.plan_id
   const version=other?g.alternate_revision:g.plan_revision
   const [step,key]=path.split('.')
   const op=plans.find(p=>p.id===id&&p.revision===version)?.graph.steps.find(s=>s.id===step)
   const label=op?.outputs?.find(r=>r.as===key)?.label||fieldName(path)
   return op?op.name+'的'+label:label
 }
 const labels={add:'加上',subtract:'减去',min:'与其取较小值',max:'与其取较大值'}
 const diff=(key,title,display)=>{
   const before=from[key]||[],after=to[key]||[]
   for(const row of before)if(!after.some(r=>r.name===row.name))lines.push('移除'+title+'“'+row.name+'”')
   for(const row of after){
     const old=before.find(r=>r.name===row.name)
     const subject=title+'“'+row.name+'”'
     if(!old)lines.push('新增'+subject+'，'+display(to,row))
     else if(JSON.stringify(stable(old))!==JSON.stringify(stable(row))){
       const a=display(from,old),b=display(to,row)
       lines.push(subject+(a===b?'的同名来源已变更，请核对字段。':'由“'+a+'”改为“'+b+'”'))
     }
   }
 }
 diff('merge_fields','汇合结果',(g,r)=>'主路径取'+describe(g,r.primary)+'，另一路取'+describe(g,r.alternate,true))
 diff('calculations','计算',(g,r)=>{
   const source=k=>g.alternate_id?k:describe(g,k)
   return [source(r.left),labels[r.operation],source(r.right)].join(' ')
 })
}
export function workflowChanges(from,to,apps=[],plans=[]){
 const lines=[]
 resultChanges(from,to,lines,plans)
 const application=id=>apps.find(a=>a.app_id===id)?.app_name||(id?'原应用不可用':'未选择')
 const compare=(label,a,b)=>{if(a!==b)lines.push(label+'由“'+a+'”改为“'+b+'”')}
 compare('流程名称',from.name,to.name)
 compare('复核人',from.reviewer||'未指定',to.reviewer||'未指定')
 compare('金额复核规则',describePolicy(from.review_policy),describePolicy(to.review_policy))
 compare('触发方式',triggerLabels[from.trigger||'manual'],triggerLabels[to.trigger||'manual'])
 compare('汇总范围',from.metric==='total'?'仅合计':'分日与合计',to.metric==='total'?'仅合计':'分日与合计')
 if((from.app_id||'')!==(to.app_id||''))lines.push('执行应用从“'+application(from.app_id)+'”改为“'+application(to.app_id)+'”，请复查部门和授权。')
 if((from.plan_id||'')!==(to.plan_id||''))lines.push(to.plan_id?'跨系统业务已更换，请复查接收方。':'移除跨系统业务')
 if((from.alternate_id||'')!==(to.alternate_id||'')||from.alternate_revision!==to.alternate_revision)
   lines.push(to.alternate_id?'不满足条件时改走另一业务的第 '+to.alternate_revision+' 版，须复核接收方。':'不满足条件时改为直接结束。')
 if((from.purchase_policy||'')!==(to.purchase_policy||'')||from.policy_until!==to.policy_until)
   lines.push(to.purchase_policy?'采购制度或有效期变更，请核对截至 '+(to.policy_until||'待选日期')+' 的依据。':'移除采购制度分派，恢复原业务复核。')
 if(to.plan_id)compare('接入版本',from.plan_revision||'未绑定',to.plan_revision)
 const previous=new Map((from.nodes||[]).map(n=>[n.id,n]))
 for(const n of to.nodes){
   const old=previous.get(n.id)
   previous.delete(n.id)
   if(!old){lines.push('新增'+display(n.type));continue}
   if(JSON.stringify(stable(n))===JSON.stringify(stable(old)))continue
   const reason=(old.binding_id||'')!==(n.binding_id||'')?'连接或接收方':
    (old.unit||'')!==(n.unit||'')?'金额单位':(old.publication||'')!==(n.publication||'')?'制度助手':'步骤设置'
   lines.push(display(n.type)+' · '+reason+'有变化')
 }
 for(const n of previous.values())lines.push('移除'+display(n.type))
 for(const [a,b,label] of [[from,to,'移除'],[to,from,'新增']]){
   const edges=new Set((b.edges||[]).map(e=>JSON.stringify(e)))
   const name=id=>display(a.nodes.find(n=>n.id===id)?.type)
   for(const e of a.edges||[])if(!edges.has(JSON.stringify(e))){
     lines.push(label+'连线　'+name(e[0])+'（'+(ports[e[1]]||'继续')+'）→ '+name(e[2]))
   }
 }
 return lines
}
