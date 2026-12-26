const leaf=p=>String(p||'').split('.').at(-1)?.replace(/\[\]/g,'')||''
const norm=s=>String(s??'').trim().toLocaleLowerCase()
const same=(a,b)=>norm(a)===norm(b)

// Only caller-supplied, approved crosswalks can take precedence over field names.
export function recommend(row,sources=[],approved=[]){
 const key=leaf(row.to)
 if(!key)return {issue:'请先填写接收字段。'}
 if(row.op&&row.op!=='copy')return {issue:'已有计算或固定值，请逐项核对。'}
 const mappings=approved.filter(m=>m.approved===true&&m.to===row.to)
 let options,reason
 if(mappings.length){
  if(mappings.length!==1)return {issue:'已审批对照存在冲突，请人工核对。'}
  options=sources.filter(s=>s.path===mappings[0].from)
  reason='来自已审批对照'
  if(!options.length)return {issue:'已审批对照的来源已不存在，请重新核对。'}
 }else if(row.code){
  options=sources.filter(s=>s.code!=null&&String(s.code)===String(row.code))
  reason='业务编码唯一一致'
  if(!options.length)return {issue:'未找到相同业务编码，请人工核对。'}
 }else{
  options=sources.filter(s=>leaf(s.path)===key||row.label&&same(s.alias||s.label,row.label))
  reason='字段名称唯一一致'
 }
 if(options.length>1)return {issue:'存在同名或重复编码，请按来源人工核对。'}
 if(!options.length)return {issue:'未找到同名内容，请选择来源。'}
 const pick=options[0]
 if(pick.type!==row.type)return {issue:'类型不同，请核对编码和数字。'}
 if(!same(pick.unit||'',row.unit||''))return {issue:'单位不同或缺失。请核对来源和接收字段的单位。'}
 if((pick.level||1)>(row.level||1))return {issue:'原资料可见级别更高，需要管理员核对授权。'}
 if((row.type==='money'||/币种|金额|单价|含税|未税|price|amount|tax|currency/i.test((row.label||'')+key))&&!row.unit)return {issue:'请先核对双方的币种和计价单位。'}
 if(row.label&&(pick.alias||pick.label)&&!same(row.label,pick.alias||pick.label))return {issue:'双方名称不同，请核实含义。'}
 if(pick.confidence!=null&&Number(pick.confidence)<0.9)return {issue:'匹配把握不足，请人工核对。'}
 if(row.currency&&pick.currency&&row.currency!==pick.currency)return {issue:'币种不同，请人工核对。'}
 return {pick,reason:reason+'，类型和单位一致，可见级别符合要求。'}
}

export function visibleValue(s){
 if(!s||s.value==null)return '空值'
 if((s.level||1)>1)return '已隐藏'
 const value=typeof s.value==='object'?'结构化内容':String(s.value)
 return value.length>48?value.slice(0,48)+'…':value
}

export function importReadiness(op){
 const inputs=op.inputs||[], outputs=op.outputs||[]
 const unsupported=!['GET','POST','PUT','PATCH'].includes(op.method)||!op.path
 const missing=inputs.filter(r=>r.required&&!r.from&&!r.options?.value).map(r=>r.label||r.to)
 const items=[
  {label:'请求方式与路径',ready:!unsupported,detail:unsupported?'需管理员核对认证或协议':'可直接核对'},
  ...inputs.map(r=>({label:r.label||r.to,ready:!r.required||!!(r.from||r.options?.value),detail:r.required&&!r.from&&!r.options?.value?'需补来源':'可直接核对'})),
  {label:'返回字段',ready:!!outputs.length,detail:outputs.length?'可直接核对':'需补返回字段'}
 ]
 return {items,ready:items.every(i=>i.ready),missing}
}

export function issueFor(row,sources=[]){
 if(!row.to||row.to.endsWith('.'))return '缺少接收字段。'
 if(row.op==='fixed')return row.options?.value==null||row.options.value===''?'请填写固定内容。':''
 const refs=row.args||[row.from]
 const selected=refs.map(key=>sources.find(s=>s.path===key))
 if(selected.some(s=>!s))return '请补齐来源。'
 if(selected.some(s=>(s.level||1)>(row.level||1)))return '可见级别不匹配，请先核对授权。'
 if((!row.op||row.op==='copy')&&selected[0].unit&&row.unit&&!same(selected[0].unit,row.unit))return '单位不同，请选择换算方式。'
 if(row.op==='scale'&&(!Number.isFinite(Number(row.factor))||Number(row.factor)<=0))return '请填写已核实的正数换算倍数。'
 if(row.op==='enum'&&!Object.keys(row.options||{}).length)return '请补齐选项对应。'
 return ''
}
