import {httpTypes} from './canvasHttp'
export const types={
 ...httpTypes,
 'ticket.received':['读取客户来信','next'],'knowledge.ask':['查制度','next'],
 condition:['判断依据','yes','no'],'human.review':['人工复核','approved','rejected'],
 'manual.stop':['结束，不写入'],'ticket.internal_note':['写内部备注'],
 'ledger.read':['读取台账','next'],'ledger.summary':['按日核对汇总'],
 'directory.scan':['读取共享目录','next'],'directory.verify':['同步并核对版本'],
 'expense.received':['接收报销样例','next'],'expense.convert':['金额与日期映射','next'],
 'expense.check':['查发生日限额','next']
}
types['http.action']=['通知办公系统']
export const nodeLabel=(n,plan)=>plan?.steps.find(o=>o.id===n?.operation)?.name||types[n?.type]?.[0]||'未连接'
export const ports={verified:'已核实',next:'下一步',yes:'满足条件',no:'不满足条件',approved:'通过',rejected:'退回'}
export const templates={
 ticket:['客服内部建议','ticket.received','knowledge.ask','condition','human.review','ticket.internal_note','manual.stop'],
 ledger:['经营汇总','ledger.read','ledger.summary'],
 directory:['目录同步','directory.scan','directory.verify'],
 expense:['费用预审','expense.received','expense.convert','expense.check','condition','human.review','manual.stop'],
 blank:['空白流程']
}
export const sourceKind={ticket:'ticket',mysql:'ledger',postgres:'ledger',directory:'directory',nextcloud:'directory',expense:'expense'}
export const clone=value=>JSON.parse(JSON.stringify(value))
export const findRoot=g=>g.nodes.find(n=>['ticket.received','ledger.read','directory.scan','expense.received','http.start'].includes(n.type))
export function wire(g,source,pub,reviewer){
 const id=t=>g.nodes.find(n=>n.type===t)?.id||''
 const root=findRoot(g), ticket=root?.type==='ticket.received'
 if(root){
   root.binding_id=source?.binding_id||''
   if(ticket)root.group=source?.resource?.id||''
 }
 g.app_id=source?.app_id||''
 g.reviewer=id('human.review')?reviewer||'':''
 for(const n of g.nodes){
  if(n.type==='knowledge.ask')Object.assign(n,{publication:pub||'',question:{node:root?.id||'start',field:'question'}})
  if(n.type==='condition')Object.assign(n,{operator:'is_true',input:{node:id(ticket?'knowledge.ask':'expense.check')||'lookup',field:ticket?'has_evidence':'over_limit'}})
  if(n.type==='human.review')n.role='finance_reviewer'
  if(n.type==='expense.convert')Object.assign(n,{currency:'CNY',unit:source?.mapping?.unit||'fen'})
  if(n.type==='ticket.internal_note')Object.assign(n,{ticket_from:root?.id||'',approval_from:id('human.review'),suggestion_from:id('knowledge.ask'),binding_id:root?.binding_id||''})
 }
}
export function template(kind){
 const [name,...steps]=templates[kind],layout={},nodes=[],edges=[]
 steps.forEach((type,i)=>{
  const id='n'+(i+1)
  nodes.push({id,type})
  layout[id]={x:type==='manual.stop'?252:28,y:28+(type==='manual.stop'?i-1:i)*110}
  const last='n'+steps.length
  for(const port of types[type].slice(1)){
    const manual=['rejected','no'].includes(port)||kind==='expense'&&port==='approved'
    edges.push([id,port,manual?last:'n'+(i+2)])
  }
 })
 return {draft_revision:0,graph:{schema:2,name,nodes,edges},layout}
}

export function portName(n,port){
 if(n.type==='condition'&&n.input?.field==='over_limit'){
  return port==='yes'?'超额或需人工核对':'核对通过且未超额'
 }
 if(n.type==='condition'&&n.input?.field==='has_evidence'){
  return port==='yes'?'有制度依据':'无制度依据'
 }
 return ports[port]||'继续'
}
export function connectionIssue(g,id,port,to){
 if(!to)return ''
 const source=g.nodes.find(n=>n.id===id),dest=g.nodes.find(n=>n.id===to)
 if(!source||!dest)return '找不到对应步骤，请重新选择。'
 const seen=new Set(),next=[to]
 while(next.length){
  const v=next.pop()
  if(v===id)return '这样会形成循环，请改连后面的步骤。'
  if(seen.has(v))continue
  seen.add(v)
  for(const [from,,end] of g.edges)if(from===v)next.push(end)
 }
 if(source.type==='http.check'&&port==='no'&&dest.type==='http.alternate'&&g.alternate_id)return ''
 if(['no','rejected'].includes(port)&&!['manual.stop','http.end'].includes(dest.type))
   return '未满足条件或退回只能结束，不能继续办理。'
 if(dest.type==='ticket.internal_note'&&(source.type!=='human.review'||port!=='approved'))
   return '写入内部建议前必须先由复核人通过。'
 if(dest.type==='http.write'&&!(source.type==='http.write'||source.type==='http.review'&&port==='approved'))
   return '写入接收方前必须核对发送内容。'
 if(source.type==='condition'&&port==='yes'&&dest.type!=='human.review')return '满足条件后需要人工复核。'
 return ''
}

// Use the actual trial path. A shared end may be reached from either branch.
export function skippedReason(graph,trace,id){
 if(!trace||trace[id]||!Object.keys(trace).length)return ''
 const queue=[id],seen=new Set()
 let decision=''
 while(queue.length){
  const target=queue.shift()
  if(seen.has(target))continue
  seen.add(target)
  for(const [from,port,to] of graph.edges){
   if(to!==target)continue
   const visited=trace[from]
   if(!visited){queue.push(from);continue}
   if(visited.status==='待复核')return '等待人工复核，试运行到此为止。'
   const upstream=graph.nodes.find(n=>n.id===from)
   if(upstream&&visited.port&&visited.port!==port)
    decision='本次走了“'+portName(upstream,visited.port)+'”分支。'
  }
 }
 return decision||'试运行未执行这一步，请核对上游结果。'
}

export function stepIssue(graph,node){
 if(!node)return ''
 for(const [from,port,to] of graph.edges){
  if(from!==node.id)continue
  const issue=connectionIssue(graph,from,port,to)
  if(issue)return issue
 }
 const missing=types[node.type]?.slice(1).find(port=>!graph.edges.some(e=>e[0]===node.id&&e[1]===port&&e[2]))
 if(missing)return '请为“'+portName(node,missing)+'”选择下一步。'
 const root=findRoot(graph)
 if(!root)return '请先添加接收单据或读取资料的起点。'
 const reached=new Set([root.id])
 for(const id of reached)for(const [from,,to] of graph.edges)if(from===id)reached.add(to)
 if(!reached.has(node.id))return '从起点无法到达这里，请在前一步选择此步骤。'
 if(node.type==='knowledge.ask'&&!node.publication)return '请在“制度助手”选择已发布的助手。'
 if(node.type==='human.review'&&!graph.reviewer)return '请先选择指定复核人。'
 return ''
}

const following={
 'ticket.received':'knowledge.ask','knowledge.ask':'condition',
 'ledger.read':'ledger.summary','directory.scan':'directory.verify',
 'expense.received':'expense.convert','expense.convert':'expense.check','expense.check':'condition'
}
export function insertionAdvice(graph,node){
 if(graph.plan_id||httpTypes[node.type])
  return {reason:'这组步骤已锁定业务版本。请在上方调整查询位置，或修改业务后选择新版本。'}
 const type=following[node.type]
 if(!type)return {reason:types[node.type].length>2?'这里有两条去向，请分别选择分支的下一步。':'这是最后一步，不能在后面插入。'}
 const label=types[type][0]
 if(graph.nodes.some(n=>n.type===type))
  return {reason:'流程中已有“'+label+'”，请检查下一步的连线，无需重复添加。'}
 if(graph.edges.some(e=>e[0]===node.id&&e[1]==='next'))
  return {reason:'这里已连接其他步骤，请先解除原连线，再添加“'+label+'”。'}
 return {type,label}
}
