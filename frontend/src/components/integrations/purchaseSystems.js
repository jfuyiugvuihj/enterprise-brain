// Only the four business inputs are chosen after the supplier directory is known.
// Transport constants, field clearance and the write scope must match up front.
const supplierFields=new Set(['body.socid','body.vals_list[0].partner_id'])
const priceFields=new Set(['body.lines[0].subprice','body.vals_list[0].order_line[0][2].price_unit'])
export function mutableQuote(key){return supplierFields.has(key)||priceFields.has(key)||key==='body.lines[0].tva_tx'}

export function purchaseGroups(steps, permitted){
 const extra=steps.filter(s=>s.write&&/^supplier_[1-4]$/.test(s.id))
 steps=steps.filter(s=>!extra.includes(s))
 const types=steps.map(s=>s.id).join('/')
 if(!['order/stock/sku/purchase','order/stock/purchase'].includes(types))return []
 const forward=steps[0].path==='/json/2/sale.order.line/read'
 if(!forward&&steps[0].path!=='/api/index.php/orders/{id}')return []
 const split=[steps.slice(0,2),steps.slice(2)]
 return split.map((ops,i)=>{
  const allowed=ops.map(op=>permitted(op,true))
  const options=allowed[0].filter(t=>allowed.every(list=>list.some(other=>other.id===t.id)))
  const name=(forward===(i===0))?'Odoo':'Dolibarr'
  const id=ops[0].binding_id
  const value=ops.every(s=>s.binding_id===id)&&options.some(t=>t.id===id)?id:''
  return {id:i?'buyer':'seller',label:(i?'采购系统':'销售系统')+' · '+name,
    text:i?'复核通过后，在这里生成采购草稿。':'从这里读取销售单和库存，不修改订单。',options,value,ops}
 })
}
export function changeSystem(group,id){
 if(id&&!group.options.some(t=>t.id===id))throw Error('未获授权的系统')
 if(group.id==='buyer'){
  for(const input of group.ops.at(-1).inputs){
   if(input.op==='fixed'&&mutableQuote(input.to))input.options.value=input.to.endsWith('.tva_tx')?'0':''
   if(input.op==='enum')input.options={}
  }
 }
 for(const op of group.ops)op.binding_id=id
}


export function quoteOperation(original, target, id){
 const operation=JSON.parse(JSON.stringify(original))
 const grant=target.config.permissions.find(p=>p.path===original.path&&p.write)
 if(!grant||!target.config.quote_codes?.length)throw Error('请重新选择物料报价。')
 operation.id=id
 operation.name='采购草稿 · '+target.name.slice(0,45)
 operation.binding_id=target.id
 for(const rule of operation.inputs){
  if(rule.op==='fixed'&&mutableQuote(rule.to))rule.options.value=grant.constants[rule.to]
 }
 return operation
}
export function quoteIssue(targets){
 const products=new Set()
 for(const target of targets){
  if(!target)return '原报价已失效，请移除或重新选择。'
  const c=target.config
  const today=new Date().toISOString().slice(0,10)
  if(today<c.quote_from||today>c.quote_until)return target.name+' 的报价不在有效期内，请重新选择。'
  for(const code of c.quote_codes||[]){
   const warehouse=c.stock_warehouse||'默认仓'
   const key=JSON.stringify([code,warehouse])
   if(products.has(key))return '物料 '+code+' 在'+warehouse+'同时有多份报价，请保留一份。'
   products.add(key)
  }
 }
 const currencies=new Map(),ids=new Map()
 if(new Set(targets.map(t=>t.config.quote_currency)).size>1)for(const {config:c} of targets){
   if(!c.odoo_currency||(currencies.has(c.quote_currency)&&currencies.get(c.quote_currency)!==c.odoo_currency)||
     (ids.has(c.odoo_currency)&&ids.get(c.odoo_currency)!==c.quote_currency))return '多币种拆单需要为每个币种授权唯一的采购系统币种编号。'
   currencies.set(c.quote_currency,c.odoo_currency);ids.set(c.odoo_currency,c.quote_currency)
 }
 return ''
}

export function quoteDescription(target){
 const c=target.config
 const fixed=c.permissions.find(p=>p.write&&Object.keys(p.constants||{}).some(k=>priceFields.has(k)))?.constants||{}
 const price=Object.entries(fixed).find(([key])=>priceFields.has(key))?.[1]
 const rate=fixed['body.lines[0].tva_tx']
 const tax=rate==null?'税额以采购系统为准':'税率 '+rate+'%'
 return '物料 '+c.quote_codes.join('、')+' · 未税单价 '+(price??'待确认')+' '+c.quote_currency+
   ' · '+tax+' · '+c.quote_from+' 至 '+c.quote_until+
   (c.quote_contract?' · 合同或报价单 '+c.quote_contract:'')+
   (c.odoo_company?' · 公司 '+c.odoo_company:'')+(c.odoo_receipt_type?' · 收货作业 '+c.odoo_receipt_type:'')+
   (c.stock_warehouse?' · 库存仓 '+c.stock_warehouse:'')+(c.odoo_currency?' · 币种编号 '+c.odoo_currency:' · 按默认币种')
}
