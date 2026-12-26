// Keep original step order. A missing local receipt alone does not prove non-delivery.
export function receiptSteps(detail){
 const writes=detail.preview?.writes||[]
 const settled=detail.preview?.receipts||{}
 const local=new Map((detail.receipts||[]).map(r=>[r.node,r]))
 let blocked=false
 return writes.map(w=>{
  const raw=local.get(w.node)
  const proof=raw?(raw.state==='confirmed'?raw.result:null):settled[w.node]
  const receipt=Object.values(proof||{}).filter(v=>v!=null&&v!=='').join('、')
  const completed=!!receipt&&!!proof
  const pending=['unknown','sending'].includes(detail.state)
  const uncertain=!completed&&(!!raw||pending&&!blocked)
  let status='待复核'
  if(completed)status='对方已确认'
  else if(uncertain&&detail.state==='sending')status='等待回执'
  else if(uncertain)status=detail.retry_node===w.node?'已查证未登记':'待核实'
  else if(blocked)status='等上一步核实'
  else if(detail.state==='returned')status='已退回'
  else if(detail.state==='changed')status='原单有变动'
  else if(detail.state==='confirmed')status='请核对原回执'
  blocked=blocked||uncertain
  const canInspect=uncertain&&detail.verifiable?.includes(w.node)===true
  return {node:w.node,title:w.system+' · '+(w.names?.supplier||w.operation),receipt,status,completed,uncertain,canInspect}
 })
}

export function reconciliationText(detail){
 const preview=detail.preview
 const number=preview.values.order?.number||preview.values.input.number
 const lines=receiptSteps(detail).map((row,i)=>
  (i+1)+'. '+row.title+' · '+row.status+(row.receipt?' · 回执 '+row.receipt:''))
 return ['人工核对清单','原单 '+number+' · 第 '+detail.revision+' 版',...lines,
  '请由各接收方按原单号核对是否已经登记，记下接收单号、核对人和日期。',
  '已有回执的单据不得重发。核实前请勿重新发起或自行补单。'].join('\r\n')
}
