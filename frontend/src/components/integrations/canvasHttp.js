// Insert the ordered, version-bound operations without replacing the old business steps.
export const httpTypes={
 'http.alternate':['执行另一业务','next'],'http.merge':['汇合本次结果','next'],
 'http.start':['指定单据','next'],'http.read':['查询外部系统','next'],
 'http.check':['是否需要发送','yes','no'],'http.review':['核对发送内容','approved','rejected'],
 'http.write':['写入接收方','next'],'http.end':['结束']
}
export function detachBusiness(edit){
 const g=edit.graph
 const added=new Set(g.nodes.filter(n=>httpTypes[n.type]).map(n=>n.id))
 const exits=new Map(g.edges.filter(e=>!['no','rejected'].includes(e[1])).map(e=>[e[0],e[2]]))
 g.edges=g.edges.filter(([src])=>!added.has(src)).flatMap(([src,port,to])=>{
  const seen=new Set()
  while(added.has(to)&&!seen.has(to)){seen.add(to);to=exits.get(to)}
  return to&&!added.has(to)?[[src,port,to]]:[]
 })
 g.nodes=g.nodes.filter(n=>!added.has(n.id))
 for(const id of added)delete edit.layout[id]
 delete g.plan_id
 delete g.plan_revision
 delete g.alternate_id;delete g.alternate_revision;delete g.merge_fields;delete g.calculations
 if(!g.nodes.length)g.reviewer=''
 if(g.purchase_policy){delete g.purchase_policy;delete g.policy_until;g.reviewer='';g.review_policy=[]}
 return g.nodes[0]?.id||''
}
export function insertBusiness(edit,entry,after){
 const g=edit.graph
 if(g.plan_id||g.nodes.some(n=>n.type==='http.action'))throw Error('请先移除原有的跨系统操作。')
 const standalone=!g.nodes.length
 const find=t=>g.nodes.find(n=>n.type===t)
 const anchor=g.nodes.find(n=>n.id===after)
 if(!standalone&&!anchor)throw Error('请先选择查询起点。')
 const ops=entry.graph.steps
 const writes=ops.filter(n=>n.write)
 const end=find('manual.stop')
 const tail=find('ticket.internal_note')||find('human.review')||find('ledger.summary')
 const attach=(id,port)=>g.edges.find(e=>e[0]===id&&e[1]===port)
 const outgoing=anchor&&attach(anchor.id,'next')
 if(!standalone&&(!outgoing||!tail))throw Error('请先完成原流程连线。')
 g.plan_id=entry.id;g.plan_revision=entry.revision
 const add=(type,operation)=>{
  let i=g.nodes.length+1
  while(g.nodes.some(n=>n.id==='ext'+i))i++
  const n={id:'ext'+i,type}
  if(operation)n.operation=operation.id
  g.nodes.push(n)
  return n.id
 }
 const chain=(ids,firstPort='next')=>{
  ids.slice(1).forEach((to,i)=>{
   const from=ids[i],type=g.nodes.find(n=>n.id===from).type
   const port=i===0?firstPort:type==='http.review'?'approved':type==='http.check'?'yes':'next'
   g.edges.push([from,port,to])
  })
 }
 const start=standalone?add('http.start'):anchor.id
 const reads=ops.filter(n=>!n.write).map(op=>add('http.read',op))
 const last=standalone?null:outgoing[2]
 if(outgoing)g.edges=g.edges.filter(e=>e!==outgoing)
 const path=[start,...reads]
 if(!standalone)chain([...path,last])
 if(writes.length||standalone){
  const ids=standalone?path:[tail.id]
  const check=writes.length&&entry.graph.condition?.left?add('http.check'):null
  if(check)ids.push(check)
  const review=writes.length?add('http.review'):null
  if(review)ids.push(review)
  ids.push(...writes.map(op=>add('http.write',op)))
  const stop=tail?.type==='human.review'?end.id:add('http.end')
  ids.push(stop)
  const port=standalone?'next':tail.type==='ticket.internal_note'?'verified':tail.type==='human.review'?'approved':'next'
  if(!standalone)g.edges=g.edges.filter(e=>e[0]!==tail.id||e[1]!==port)
  chain(ids,port)
  if(check)g.edges.push([check,'no',stop])
  if(review)g.edges.push([review,'rejected',stop])
 }
 arrange(edit)
 return reads[0]||start
}
function arrange(edit){
 const g=edit.graph
 const order=[]
 let cur=g.nodes.find(n=>['http.start','ticket.received','expense.received','ledger.read'].includes(n.type))?.id
 while(cur&&!order.includes(cur)){
  order.push(cur)
  cur=g.edges.find(e=>e[0]===cur&&!['no','rejected'].includes(e[1]))?.[2]
 }
 g.nodes.sort((a,b)=>order.indexOf(a.id)-order.indexOf(b.id))
 for(const n of g.nodes){
  const i=order.indexOf(n.id)
  edit.layout[n.id]=i<0?{x:244,y:325}:{x:24,y:24+i*104}
 }
}
export function placements(g,anchors){
 const rows=[]
 let node=anchors[0]
 const seen=new Set()
 let anchor
 while(node&&!seen.has(node.id)){
  if(anchors.includes(node))anchor=node
  else if(node.type==='http.read')rows.push({node,anchor})
  else break
  seen.add(node.id)
  const next=g.edges.find(e=>e[0]===node.id&&e[1]==='next')
  node=g.nodes.find(n=>n.id===next?.[2])
 }
 if(!node||seen.has(node.id)||rows.length!==g.nodes.filter(n=>n.type==='http.read').length)return []
 return rows.map((r,i)=>({...r,options:anchors.slice(i?anchors.indexOf(rows[i-1].anchor):0,rows[i+1]?anchors.indexOf(rows[i+1].anchor)+1:undefined)}))
}
export function reposition(edit,rows,index,anchorId){
 const g=edit.graph
 const row=rows[index]
 if(!row.options.some(n=>n.id===anchorId))return
 const id=row.node.id
 const previous=rows[index-1]
 const target=previous?.anchor.id===anchorId?previous.node.id:anchorId
 const before=g.edges.find(e=>e[2]===id)
 const after=g.edges.find(e=>e[0]===id&&e[1]==='next')
 const insert=g.edges.find(e=>e[0]===target&&e[1]==='next')
 if(!before||!after||!insert||insert===before)return
 before[2]=after[2]
 after[2]=insert[2]
 insert[2]=id
 arrange(edit)
}
const names={status:'处理状态',currency_id:'币种编号',company_id:'采购组织',picking_type_id:'收货作业',product_type:'商品类型',qty:'数量',product_qty:'采购数量',free:'可用库存',price:'单价',price_unit:'单价',subprice:'单价',code:'物料编码',product:'商品编号',label:'名称',number:'单号',name:'名称',fk_product:'商品编号',socid:'供应商编号',ref_supplier:'原单号',ref_fourn:'供应商物料码',desc:'商品说明',ids:'单据编号',tva_tx:'税率',fields:'查询字段',order_id:'订单编号',product_id:'商品编号',product_uom_qty:'订购数量',default_code:'物料编码',qty_available:'可用库存',origin:'来源单号',partner_id:'供应商',over_limit:'是否超额',has_evidence:'是否有依据',question:'客户问题'}
export function fieldName(path){
 const short=String(path||'').split('.').at(-1).replace(/\[\d+\]/g,'')
 return names[short]||short||'未选择'
}
export function displayFields(obj){
 const items=[]
 function walk(value,key){
  if(key==='order_line'&&Array.isArray(value)&&value.length===3&&value[0]===0&&value[1]===0&&value[2]?.product_id)walk(value[2],key)
  else if(Array.isArray(value))value.forEach(v=>walk(v,key))
  else if(value&&typeof value==='object')Object.entries(value).forEach(([k,v])=>walk(v,k))
  else items.push(fieldName(key)+' '+(value??'未提供'))
 }
 walk(obj,'')
 return items.join('，')
}

// The no path receives the original number only. Rejection always goes straight to the end.
export function branch(edit,entry){
 const {graph:g,layout}=edit
 const check=g.nodes.find(n=>n.type==='http.check'),end=g.nodes.find(n=>n.type==='http.end')
 if(!check||!end)throw Error('请选择有条件判断的独立业务。')
 const last=g.nodes.filter(n=>n.type==='http.write').at(-1)
 if(!last)throw Error('请先核对需要写入的步骤。')
 const removed=g.nodes.filter(n=>['http.alternate','http.merge'].includes(n.type)).map(n=>n.id)
 g.edges=g.edges.filter(([s,p,d])=>!removed.includes(s)&&!removed.includes(d)&&!(s===check.id&&p==='no')&&!(s===last.id&&p==='next'))
 g.nodes=g.nodes.filter(n=>!removed.includes(n.id))
 for(const id of removed)delete layout[id]
 delete g.alternate_id;delete g.alternate_revision
 if(!entry){
   g.edges.push([check.id,'no',end.id],[last.id,'next',end.id]);arrange(edit);return
 }
 g.schema=2
 g.alternate_id=entry.id;g.alternate_revision=entry.revision
 const free=prefix=>{while(g.nodes.some(n=>n.id===prefix))prefix+='x';return prefix}
 const alt=free('other'),join=free('join')
 g.nodes.splice(g.nodes.indexOf(end),0,{id:alt,type:'http.alternate'},{id:join,type:'http.merge'})
 g.edges.push([check.id,'no',alt],[alt,'next',join],[last.id,'next',join],[join,'next',end.id])
 arrange(edit)
 layout[alt]={x:250,y:layout[check.id].y+104}
 g.nodes=g.nodes.filter(n=>n.id!==alt)
 g.nodes.splice(g.nodes.findIndex(n=>n.id===join),0,{id:alt,type:'http.alternate'})
}
