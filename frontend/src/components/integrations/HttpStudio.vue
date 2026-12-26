<script setup>
import {inject} from 'vue'
const departmentName=inject('integrationDepartmentName',key=>key)
import {accessSummary,approvedFor,previewDifferences} from './guidedProgress'
import {importReadiness} from './fieldAdvice'
import {useGrantExpiry} from './useGrantExpiry'
import {computed,ref,onMounted,onBeforeUnmount,watch,nextTick} from 'vue'
import {http} from '../../lib/http'
import HttpTemplateLibrary from './HttpTemplateLibrary.vue'
import HttpOperationEditor from './HttpOperationEditor.vue'
import HttpTargetApproval from './HttpTargetApproval.vue'
import {changes} from './planChanges'
import {displayFields} from './canvasHttp'
import {mutableQuote,purchaseGroups,changeSystem,quoteDescription,quoteIssue,quoteOperation} from './purchaseSystems'
import PurchaseBindings from './PurchaseBindings.vue'
import RuleSentence from './RuleSentence.vue'
import ReceiptProgress from './ReceiptProgress.vue'
import {receiptSteps} from './receiptSteps'
import BusinessPicker from './BusinessPicker.vue'
import SetupHelp from './SetupHelp.vue'
import {operation,label,templates} from './httpTemplates'
const props=defineProps({apps:Array})
const emit=defineEmits(['navigate'])
const base='/apps/http',get=async path=>(await http.get(base+path)).data,post=async(path,data)=>(await http.post(base+path,data)).data
const index=ref({targets:[],plans:[],reviews:[]}),page=ref('home'),busy=ref(false),error=ref(''),note=ref(''),top=ref()
const library=ref([]),portable=ref(),graph=ref(null),draft=ref({}),number=ref(''),preview=ref(),checked=ref([]),history=ref([]),candidates=ref([]),detail=ref(),selected=ref(),reason=ref(''),example=ref(false)
const copy=x=>JSON.parse(JSON.stringify(x))
const statuses={waiting:'等待复核',returned:'已退回',unknown:'对方结果待核实',sending:'发送中，请勿重复提交',confirmed:'已发送且对方确认',complete:'已查询，无需发送',changed:'原单变化，已停止'}
const can=role=>index.value.roles?.includes(role)
const params=new URLSearchParams(location.search)
const guided=ref(!!params.get('template'))
const locked=ref(false)
const activeVersion=ref()
const upgradeSource=ref(null)
function templateOf(data){
 if(!data)return null
 if(data.template_key)return templates.find(t=>t.template_key===data.template_key)
 return templates.find(t=>t.template_key&&t.steps.length===data.steps?.length&&t.steps.every((s,i)=>{
  const op=data.steps[i]
  return s.id===op.id&&s.method===op.method&&s.path===op.path&&!!s.write===!!op.write
 }))
}
function isNewer(data){
 return (templateOf(data)?.template_version||0)>(data.template_version||1)
}
function compareTemplate(row){
 upgradeSource.value={old:row.draft,next:templateOf(row.draft)}
}
function upgradeTemplate(){
 const {old,next}=upgradeSource.value
 upgradeSource.value=null
 start({...copy(next),name:old.name.slice(0,73)+' · 新版'})
}
const originalReceipt=computed(()=>detail.value?.state==='confirmed'&&!detail.value.receipts.length&&!!detail.value.preview.receipts)
async function restoreVersion(v){
 if(!window.confirm('将用第 '+v.revision+' 版替换当前草稿。线上版本不变，仍要重新预演和发布。'))return
 const restored=copy(v.definition.graph)
 const result=await post('/draft',{...draft.value,graph:restored})
 open(restored,result)
 note.value='已恢复为草稿。请核对连接和报价，重新预演。'
}
const conflict=ref(false)
const importGaps=ref([]),helpForm=ref()
const importIssues=ref([]),resume=ref(''),previewNotes=ref([]),proofError=ref('')
const currentTime=ref(Date.now())
let tick
const seconds=computed(()=>Math.max(0,Math.ceil(((preview.value?.valid_until||0)*1000-currentTime.value)/1000)))
const expiredProof=computed(()=>preview.value&&!preview.value.reconcile&&(!!proofError.value||seconds.value===0))
watch(preview,v=>{
 clearInterval(tick)
 currentTime.value=Date.now()
 if(v)tick=setInterval(()=>{currentTime.value=Date.now()},1000)
})
watch(expiredProof,v=>{if(v)checked.value=[]})
const approvalSteps=ref(null)
function rememberDraft(){
 if(!draft.value.id||locked.value)return
 const url=new URL(location.href)
 url.searchParams.delete('template')
 url.searchParams.delete('advice')
 url.searchParams.delete('compose')
 if(page.value!=='auth')url.searchParams.delete('auth')
 url.searchParams.set('draft',draft.value.id)
 if(guided.value)url.searchParams.set('simple','1')
 else url.searchParams.delete('simple')
 window.history.replaceState(window.history.state,'',url.href)
}
async function registerApp(){
 if(graph.value&&!locked.value){
   if(dirty||!draft.value.id)await save()
   emit('navigate','应用授权',{resume:draft.value.id})
 }else emit('navigate','应用授权')
}
function resumeStep(){
 const step=graph.value?.progress
 if(!step||step==='systems')return
 const title={authorization:'申请软件授权',products:'核对商品和报价',order:'选择原销售单',preview:'重新选择单据预演'}[step]
 resume.value=title
 nextTick(()=>{
   const field=top.value?.closest('.studio')?.querySelector('[data-stage="'+step+'"]')
   if(field){field.focus({preventScroll:true});field.scrollIntoView({block:'center'})}
 })
}
const recordsOnly=ref(params.has('records')||params.has('review'))
const startDate=ref(''),endDate=ref('')
const query=ref(''),statusFilter=ref(''),previousPages=ref([]),cursor=ref(''),more=ref('')
const recordError=ref(''),loadingRecords=ref(false)
let requestSeq=0
async function fetchRecords(token='',stack=[]){
 const seq=++requestSeq
 loadingRecords.value=true;recordError.value=''
 try{
  if(startDate.value&&endDate.value&&startDate.value>endDate.value){
   recordError.value='开始日期不能晚于结束日期，请调整日期。';return
  }
  const {data}=await http.post(base+'/reviews/search',{q:query.value,state:statusFilter.value,cursor:token,start:startDate.value,end:endDate.value,timezone:Intl.DateTimeFormat().resolvedOptions().timeZone})
  if(seq!==requestSeq)return
  previousPages.value=stack;cursor.value=token;more.value=data.next_cursor;index.value.reviews=data.items
 }catch{if(seq===requestSeq)recordError.value='读取记录失败，请重新查找。'}
 finally{if(seq===requestSeq)loadingRecords.value=false}
}
watch([query,statusFilter,startDate,endDate],()=>fetchRecords())
const filtered=computed(()=>index.value.reviews)
async function askHelp(data){
 if(dirty||!draft.value.id)await save()
 await post('/setup-requests',{draft_id:draft.value.id,revision:draft.value.revision,...data})
 emit('navigate','首页')
}

const pastDeadline=useGrantExpiry(()=>index.value.targets)
const expired=t=>t.state==='active'&&pastDeadline(t)
const suggestedId=ref('')
const suggestedSoftware=computed(()=>bindings.value.find(t=>t.id===suggestedId.value))
const active=t=>t.state==='active'&&!expired(t)
const missingGrant=steps=>steps?.some(op=>op.binding_id&&!index.value.targets.some(t=>t.id===op.binding_id&&active(t)))
const blockedDraft=computed(()=>missingGrant(graph.value?.steps))
watch(blockedDraft,blocked=>{
 if(blocked){
   number.value='';suggestedId.value='';checked.value=[];note.value='';previewNotes.value=[];library.value=[]
   priorReceipt.value=null;activeVersion.value=null
   if(page.value==='preview'){page.value='edit';clear();focus()}
 }
})
const bindings=computed(()=>index.value.targets.filter(t=>active(t)&&(!graph.value?.department||t.department===graph.value.department)))
const purchase=computed(()=>graph.value?.steps.find(s=>s.write&&s.id==='purchase'))
function stockChanged(){
 graph.value.remaining_clear=false
 for(const row of graph.value.supplies)row.confirmed=false
 clear()
}
function recheckPurchase(){
 graph.value.progress='order'
 if(groups.value.length){syncProducts();return}
 if(purchase.value.binding_id&&!accepted(purchase.value).some(t=>t.id===purchase.value.binding_id)){
   purchase.value.binding_id='';note.value='采购内容有变化，请重新选择获准的采购软件。'
 }
}
const sourceTarget=computed(()=>bindings.value.find(t=>t.id===graph.value?.steps[0]?.binding_id))
const orderLookup=computed(()=>graph.value?.steps[0]?.path==='/json/2/sale.order.line/read'?'odoo_order':graph.value?.steps[0]?.path==='/api/index.php/orders/{id}'?'doli_order':'')
const liveSteps=computed(()=>index.value.canvas?.find(c=>c.id===selected.value?.id)?.graph.steps)
const liveFirst=computed(()=>liveSteps.value?.[0])
const blockedRun=computed(()=>!liveSteps.value?.length||missingGrant(liveSteps.value))
const runTarget=computed(()=>index.value.targets.find(t=>t.id===liveFirst.value?.binding_id&&active(t)))
const runLookup=computed(()=>liveFirst.value?.path==='/json/2/sale.order.line/read'?'odoo_order':liveFirst.value?.path==='/api/index.php/orders/{id}'?'doli_order':'')
const pathname=()=>'/plans/'+draft.value.id
async function reload(){index.value=await get('');await fetchRecords(cursor.value,previousPages.value)}
function focus(){
 nextTick(()=>{
   top.value?.focus({preventScroll:true})
   const showMenu=page.value==='auth'&&!index.value.departments?.length
   const anchor=showMenu?document.querySelector('.hub .back'):top.value
   anchor?.scrollIntoView({block:'start'})
 })
}
async function act(fn){
 if(busy.value)return
 busy.value=true;error.value='';note.value=''
 try{if(backgroundSave)await backgroundSave;await fn()}catch(e){error.value=e.response?.data?.detail||'操作未确认，请检查网络并刷新记录。';focus()}
 finally{
  busy.value=false
  if(page.value==='home'&&lastRecord){
   await nextTick()
   const previous=document.querySelector('[data-record="'+CSS.escape(lastRecord)+'"] button')
   if(previous)previous.focus()
   else focus()
   lastRecord=''
  }
 }
}
onMounted(()=>act(async()=>{
 await reload()
 const review=new URL(window.location.href).searchParams.get('review')
 if(review){
  if(!/^[a-f0-9]{32}$/.test(review)){error.value='链接里的单据编号无效，请在下方重新查找。';return}
  return inspect(index.value.reviews.find(r=>r.id===review)||{id:review})
 }
 const id=params.get('draft')
 const row=index.value.plans.find(p=>p.id===id)
 if(row&&!row.published_only){
   open(row.draft,row)
   if(params.has('simple'))guided.value=params.get('simple')==='1'
   if(params.has('auth')){page.value='auth';focus();return}
   const requestId=params.get('advice')
   if(requestId&&/^[a-f0-9]{32}$/.test(requestId)){
     const advice=await get('/setup-requests/'+requestId)
     const recommendation=bindings.value.find(t=>t.id===advice.target_id)
     if(advice.requester===index.value.me&&advice.plan===row.id&&advice.revision===row.revision&&
        advice.state==='resolved'&&!advice.outdated&&advice.available&&recommendation){
       suggestedId.value=recommendation.id
     }
   }
   return
 }
 if(!id&&params.get('compose')==='1'&&can('configure')&&!recordsOnly.value)return operations()
 if(id){error.value='找不到有权访问的草稿，请联系创建人。';return}
 if(params.has('auth')&&(can('configure')||can('approve'))){page.value='auth';return}
 const choice=templates.find(t=>t.name===params.get('template'))
 if(choice&&can('configure')){
  open(choice);guided.value=true;await save()
  const url=new URL(location.href)
  url.searchParams.delete('template');url.searchParams.set('draft',draft.value.id);url.searchParams.set('simple','1')
  window.history.replaceState(window.history.state,'',url.href)
 }
}))
let timer,dirty=false,backgroundSave=null,grantCheck,refreshing=false
onMounted(()=>{grantCheck=setInterval(()=>{
 if(document.visibilityState==='visible'&&page.value==='preview')refreshGrants()
},15000)})
onBeforeUnmount(()=>{clearTimeout(timer);clearInterval(tick);clearInterval(grantCheck);window.removeEventListener('focus',refreshGrants)})
async function refreshGrants(){
 if(refreshing)return
 refreshing=true
 try{await checkAccess()}finally{refreshing=false}
}
async function checkAccess(){
 if(!busy.value&&['home','run'].includes(page.value)&&lastOrder.value){
   const prior=lastOrder.value
   try{
     const data=await get('')
     if(prior!==lastOrder.value||busy.value)return
     if(!canReuse(prior,data))forgetOrder()
     index.value=data
   }catch{forgetOrder()}
   return
 }
 const key=draft.value.id
 if(busy.value||!key||!['edit','preview'].includes(page.value))return
 try{
   const data=await get('')
   if(key!==draft.value.id||!graph.value||busy.value)return
   const visible=data.plans.find(r=>r.id===key&&!r.published_only)
   if(data.me!==index.value.me||!visible){
     dirty=false;clearTimeout(timer);clear();graph.value=null;draft.value={};number.value=''
     library.value=[];history.value=[];candidates.value=[];suggestedId.value='';activeVersion.value=null
     index.value=data;page.value='home';error.value='当前账号已不能访问此草稿，请返回我的业务。';focus();return
   }
   const changed=graph.value.steps.some(s=>s.binding_id&&
      data.targets.find(t=>t.id===s.binding_id)?.revision!==index.value.targets.find(t=>t.id===s.binding_id)?.revision)
   index.value.targets=data.targets
   index.value.roles=data.roles
   if(changed){
     number.value='';clear();library.value=[];activeVersion.value=null;suggestedId.value='';page.value='edit'
     error.value='软件授权已更新，请重新选择单据并预演。没有发送。';focus()
   }
 }catch{proofError.value='暂时无法确认授权，请重新预演。'}
}
onMounted(()=>window.addEventListener('focus',refreshGrants))
const priorReceipt=ref(null)
async function showPrior(){
 const current=preview.value
 const receipt=await get('/reviews/'+current.prior_review)
 if(preview.value===current&&page.value==='preview')priorReceipt.value=receipt
}
function clear(){preview.value=null;checked.value=[];priorReceipt.value=null;previewNotes.value=[];proofError.value=''}
watch(number,clear)
watch(graph,()=>{
 clear();clearTimeout(timer)
 if(locked.value||!graph.value||page.value!=='edit'||!index.value.roles?.includes('configure'))return
 dirty=true;note.value='草稿尚未保存'
 timer=setTimeout(autoSave,1300)
},{deep:true,flush:'sync'})
async function autoSave(){
 if(!dirty||locked.value||page.value!=='edit'||conflict.value)return
 if(busy.value||backgroundSave){timer=setTimeout(autoSave,500);return}
 const current=graph.value
 backgroundSave=save()
 try{await backgroundSave}
 catch(e){
  if(graph.value===current){
   error.value=e.response?.data?.detail||'本次未能保存。修改仍在本页，请检查连接后点“保存草稿”。'
   note.value='草稿尚未保存'
  }
 }finally{backgroundSave=null}
}
async function save(){
 clearTimeout(timer)
 if(locked.value)return
 const current=graph.value
 const snapshot=copy(current)
 try{
  const saved=await post('/draft',{...draft.value,graph:snapshot})
  if(current!==graph.value)return
  draft.value=saved;conflict.value=false
 }
 catch(e){if(e.response?.status===409)conflict.value=true;throw e}
 rememberDraft()
 dirty=JSON.stringify(snapshot)!==JSON.stringify(graph.value)
 note.value=dirty?'有新修改，请再次保存':'草稿已保存 · '+new Date().toLocaleTimeString('zh-CN',{hour12:false})
}
function open(t,row){
 forgetOrder()
 resume.value='';importIssues.value=[];importGaps.value=[];approvalSteps.value=null
 warehouseInput.value=warehouseError.value=''
 warehouseSource.value='body.lines.0.fk_warehouse'
 suggestedId.value=''
 removed.value=null
 conflict.value=false
 locked.value=!!row?.owner_id&&row.owner_id!==index.value.me
 guided.value=(!!row||t.category==='跨系统采购')&&t.steps.some(s=>s.id==='purchase'&&s.write)&&t.steps.every(s=>extraStep(s)||['order','stock','sku','purchase'].includes(s.id))
 clearTimeout(timer);dirty=false;clear();error.value='';note.value='';number.value='';history.value=[];candidates.value=[]
 library.value=[];draft.value=row?{id:row.id,revision:row.revision}:{}
 example.value=!row&&t.name==='订单缺货提醒'
 graph.value=copy({import_gaps:t.import_gaps||[],progress:t.progress||'systems',template_key:t.template_key||'',template_version:t.template_version||0,remaining_clear:!!t.remaining_clear,whole_order:!!t.whole_order,stock_includes_transit:t.stock_includes_transit??null,stock_includes_received:t.stock_includes_received??null,supplies:t.supplies||[],workflow_id:t.workflow_id||'',revision_from:t.revision_from||'',line_from:t.line_from||'',offset_from:t.offset_from||'',offset_param:t.offset_param||'',name:t.name,steps:t.steps,condition:t.condition||{},department:t.department||'',trigger:t.trigger||'manual',interval:t.interval||60,scheduled_number:t.scheduled_number||''})
 page.value='edit';focus()
 if(row&&row.owner_id)resumeStep()
}
function start(t){open(t);act(save)}
const lastOrder=ref(null)
let forgetTimer
function forgetOrder(){
 clearTimeout(forgetTimer)
 if(lastOrder.value&&page.value==='run')number.value=''
 lastOrder.value=null
}
onBeforeUnmount(forgetOrder)
function canReuse(order,data){
 return order&&order.until>Date.now()&&data.me===order.actor&&
  data.plans.some(p=>p.id===order.plan&&p.active===order.version)&&
  order.sources.every(([id,rev])=>data.targets.some(t=>t.id===id&&t.revision===rev&&active(t)))
}
async function useTested(row){
 if(lastOrder.value){
   const data=await get('')
   if(row.id!==lastOrder.value?.plan||!canReuse(lastOrder.value,data))forgetOrder()
   index.value=data
   row=data.plans.find(p=>p.id===row.id&&p.active===row.active)
   if(!row){error.value='业务版本已变化，请重新选择。没有发送。';return}
 }
 selected.value=row
 number.value=lastOrder.value?.number||''
 page.value='run';focus()
}
const removed=ref(null)
function restoreSteps(){
 graph.value.steps=removed.value;removed.value=null
}
function move(i,d){
 const steps=graph.value.steps
 if(i+d<0||i+d>=steps.length)return
 const next=[...steps]
 next.splice(i+d,0,...next.splice(i,1))
 const ids=new Set(['input'])
 let writing=false
 for(const op of next){
  if(writing&&!op.write){error.value='请先完成查询，再复核并写入。原顺序已保留。';return}
  if(op.inputs.some(r=>r.op!=='fixed'&&(r.args||[r.from]).some(k=>k&&!ids.has(k.split('.')[0])))){
   error.value=op.name+'需要先取得上一步的内容，原顺序已保留。';return
  }
  ids.add(op.id);writing=op.write
 }
 removed.value=copy(steps);graph.value.steps=next;error.value=''
}
function remove(i){
 if(graph.value.steps.length===1)return
 if(window.confirm('移除这一步后，请重新检查后续步骤的来源。')){
  removed.value=copy(graph.value.steps);graph.value.steps.splice(i,1)
 }
}
function link(){
 const url=new URL(window.location.href);url.searchParams.set('draft',draft.value.id)
 navigator.clipboard.writeText(url.href).then(()=>{note.value='链接已复制。接收人需要登录管理员账号才能继续。'}).catch(()=>{note.value='复制失败，请让同事从“我的业务”打开同名草稿。'})
}
function blank(){start({name:'新业务',steps:[operation('first','查询单据')]})}
async function home(){library.value=[];forgetOrder();if(dirty)await save();await reload();graph.value=null;locked.value=false;guided.value=false;page.value='home'
 const url=new URL(location.href)
 for(const k of ['draft','auth','simple','template','advice','review','compose'])url.searchParams.delete(k)
 window.history.replaceState(window.history.state,'',url.href)
 draft.value={};importIssues.value=[];importGaps.value=[];resume.value='';clear()
 if(!lastRecord)focus()
}
function sources(i){
 const vals=preview.value?.values||(example.value?{input:{number:'SO-1042'},order:{sku:'0018',quantity:8},stock:{available:3}}:{})
 return [{path:'input.number',label:'输入的单号',type:'string',value:number.value||vals.input?.number},...graph.value.steps.slice(0,i).filter(o=>!o.write).flatMap(o=>o.outputs.map(r=>({path:o.id+'.'+r.as,alias:r.label,code:r.code,currency:r.currency,label:o.name+' · '+(r.label||label(r.as))+(r.unit?'（'+r.unit+'）':''),value:vals[o.id]?.[r.as],type:r.type,unit:r.unit,level:r.level})))]
}
const groups=computed(()=>guided.value&&purchase.value?purchaseGroups(graph.value.steps,accepted):[])
const buyer=computed(()=>groups.value.find(g=>g.id==='buyer'))
const selectedBuyer=computed(()=>buyer.value?.options.find(t=>t.id===buyer.value.value))
const extraStep=step=>step.write&&/^supplier_[1-4]$/.test(step.id)
const extras=computed(()=>graph.value?.steps.filter(extraStep)||[])
const quoteTargets=computed(()=>selectedBuyer.value?.config.quote_codes?.length?
 [selectedBuyer.value,...extras.value.map(op=>buyer.value.options.find(t=>t.id===op.binding_id))]:[])
const quoteError=computed(()=>quoteIssue(quoteTargets.value))
const otherQuotes=computed(()=>buyer.value?.options.filter(t=>t.config.quote_codes?.length&&
 t.config.origin===selectedBuyer.value?.config.origin&&!quoteTargets.value.some(q=>q?.id===t.id))||[])
const readyToCheck=computed(()=>!groups.value.length||(!quoteError.value&&
 groups.value.every(g=>g.value)&&graph.value.steps.every(op=>accepted(op).some(t=>t.id===op.binding_id))&&
 !purchase.value.inputs.some(x=>x.op==='enum'&&!Object.keys(x.options||{}).length)))
function addQuote(target){
 const id=[1,2,3,4].map(n=>'supplier_'+n).find(key=>!graph.value.steps.some(s=>s.id===key))
 if(!id||!otherQuotes.value.some(o=>o.id===target.id))return
 graph.value.steps.push(quoteOperation(purchase.value,target,id))
}
const warehouseInput=ref(''),warehouseError=ref('')
const warehouseName=code=>code==='默认仓'?code:code+' 号仓'
const warehouseField=computed(()=>graph.value?.steps[0].outputs.find(r=>r.as==='warehouse'))
const warehouses=computed(()=>graph.value?.steps[1]?.outputs.filter(r=>r.as.startsWith('bin_')).map(r=>r.as.slice(4))||[])
const warehouseSource=ref('body.lines.0.fk_warehouse')
function setWarehouse(remove=''){
 const [order,stock]=graph.value.steps
 const code=warehouseInput.value.trim()
 if(!remove&&(!/^[1-9][0-9]{0,8}$/.test(code)||warehouses.value.includes(code)||warehouses.value.length>=5)){
   warehouseError.value='请填未添加的正整数仓库编号，最多选择 5 个仓库。'
   return
 }
 if(remove&&!window.confirm('移除该仓库后需要重新预演。移除最后一个仓库会改回按总库存核算。确认移除吗？'))return
 if(remove){
   stock.outputs=stock.outputs.filter(r=>r.as!=='bin_'+remove)
   if(!warehouses.value.length)order.outputs=order.outputs.filter(r=>r.as!=='warehouse')
 }else{
   if(!warehouseField.value)order.outputs.push({from:warehouseSource.value,as:'warehouse',required:true,type:'string'})
   stock.outputs.push({from:'body.stock_warehouse.'+code+'.real',as:'bin_'+code,required:false,type:'integer'})
 }
 warehouseInput.value='';warehouseError.value=''
 for(const s of [order,stock])if(!accepted(s).some(t=>t.id===s.binding_id))s.binding_id=''
 number.value=''
}
function scopeChanged(){
 if(!graph.value.whole_order&&warehouses.value.length){
   if(!window.confirm('切回单行处理将移除分仓设置。是否继续？')){graph.value.whole_order=true;return}
   graph.value.steps[0].outputs=graph.value.steps[0].outputs.filter(r=>r.as!=='warehouse')
   graph.value.steps[1].outputs=graph.value.steps[1].outputs.filter(r=>!r.as.startsWith('bin_'))
 }
 const resetting=purchase.value?.binding_id&&!accepted(purchase.value).some(t=>t.id===purchase.value.binding_id)
 if(resetting)changeSystem({id:'buyer',ops:[purchase.value]},'')
 graph.value.steps=graph.value.steps.filter(s=>!extraStep(s))
 for(const s of graph.value.steps)if(!accepted(s).some(t=>t.id===s.binding_id))s.binding_id=''
 graph.value.department=bindings.value.find(t=>graph.value.steps.some(s=>t.id===s.binding_id))?.department||''
 number.value=''
}
function syncProducts(){
 const rule=purchase.value.inputs.find(x=>x.op==='enum')
 if(!rule)return
 for(const op of extras.value){
   const other=op.inputs.find(x=>x.to===rule.to)
   if(other)other.options=copy(rule.options)
 }
}
function selectSystem(group,event){
 const id=event.target.value
 if(group.value===id)return
 if(group.ops.some(s=>s.binding_id)&&!window.confirm(group.id==='buyer'?'更换采购系统后，请重新核对供应商、商品和报价。是否继续？':'更换销售系统后，请重新选择原销售单并核对商品。是否继续？')){
   event.target.value=group.value
   return
 }
 graph.value.progress='products'
 if(group.id==='seller'&&group.ops.some(op=>op.binding_id)){
   graph.value.remaining_clear=false;graph.value.supplies=[]
   graph.value.stock_includes_transit=null;graph.value.stock_includes_received=null
   for(const input of purchase.value.inputs)if(input.op==='enum')input.options={}
 }
 changeSystem(group,id)
 if(group.id==='buyer'){
   graph.value.steps=graph.value.steps.filter(s=>!extraStep(s))
   const target=group.options.find(t=>t.id===id)
   if(target?.config.quote_codes?.length){
     const changed=quoteOperation(purchase.value,target,'purchase')
     purchase.value.inputs=changed.inputs
   }
 }else syncProducts()
 graph.value.department=index.value.targets.find(t=>t.id===graph.value.steps.find(op=>op.binding_id)?.binding_id)?.department||''
 number.value='';example.value=false;clear()
}
function accepted(op,choosing=false){
 const deferred=k=>choosing&&op.id==='purchase'&&mutableQuote(k)
 const usable=bindings.value.filter(t=>(graph.value?.whole_order?t.config.purchase_limit>1:!t.config.quote_codes?.length)&&t.config.permissions.some(r=>
   Object.entries(r.constants||{}).every(([k,v])=>op.inputs.some(x=>x.to===k&&x.op==='fixed'&&(deferred(k)||x.options.value===v)))&&
   op.inputs.filter(x=>x.op==='fixed').every(x=>deferred(x.to)?Object.hasOwn(r.constants||{},x.to):r.constants?.[x.to]===x.options.value)&&
   r.method===op.method&&r.path===op.path&&r.write===op.write&&
   ['verify_path','absent_value','absent_field','record_path'].every(k=>(r[k]||'')===(op[k]||''))&&
   [op.absent_field,op.success_path,op.cursor_field,op.cursor_field&&'query.'+op.cursor_param]
    .filter(Boolean).every(k=>r.fields.includes(k))&&
   [...op.inputs,...op.outputs].every(x=>{const k=x.to||x.from;return r.fields.includes(k)&&(r.levels?.[k]||1)===(x.level||1)})
 ))
 return usable.map(t=>({...t,caption:usable.filter(o=>o.name===t.name).length>1?
 [t.name,props.apps?.find(a=>a.app_id===t.app_id)?.app_name,
   (t.config.purchase_limit>1?'整单最多 '+t.config.purchase_limit+' 行':t.config.purchase_limit===1?'单行':null),
   (t.config.permissions.find(r=>r.path===op.path)?.fields.length||0)+' 个字段',
   '有效至 '+new Date(t.expires_at).toLocaleString('zh-CN')].filter(Boolean).join(' · '):t.name}))
}
function apply(op,id){
 if(op.binding_id&&op.binding_id!==id&&!window.confirm('切换系统后，需要重新核对 '+op.inputs.map(r=>label(r.to)).join('、')+' 并预演。')){
   const current=op.binding_id
   op.binding_id='';nextTick(()=>{op.binding_id=current});return
 }
 example.value=false;number.value='';op.binding_id=id
 graph.value.department=index.value.targets.find(t=>t.id===graph.value.steps.find(s=>s.binding_id)?.binding_id)?.department||''
}
async function imported(e){
 const file=e.target.files[0];e.target.value=''
 if(!file)return
 if(file.size>262144){error.value='文件超过 256 KB，请拆分接口说明。';return}
 const text=await file.text()
 candidates.value=[];importIssues.value=[];importGaps.value=[]
 await act(async()=>{
   const report=await post('/import-report',{text})
   candidates.value=report.operations;importIssues.value=report.issues;importGaps.value=report.gaps||[]
   note.value='已识别 '+report.operations.length+' 项操作，需协助 '+report.issues.length+' 项。选择操作后还需核对字段和授权。'
 })
}
const operationList=ref()
const previousAllowed=ref(false)
const pickedOrder=computed(()=>{
 const values=page.value==='preview'?preview.value?.values:detail.value?.preview?.values
 if(values?.order?.number)return values.order
 if(page.value!=='preview'||!orderLookup.value)return
 const first=graph.value?.steps[0]
 const row=values?.[first?.id]
 return row?.number?row:null
})
const availableOps=computed(()=>library.value.filter(c=>previousAllowed.value||c.live))
function reasonFor(op,plan,version,binding){
 const def=version.definition
 if(plan.id===draft.value.id)return '不能引用正在编辑的业务本身。'
 if(def.graph.whole_order)return '整单采购需合并核算库存，请在工作流中插入完整业务。'
 if(op.source_plan)return '这一步源于其他业务，请从最初发布的业务选择。'
 if(!binding||binding.revision!==def.deps[op.binding_id])return '授权已变动，请先检查软件授权。'
 const steps=graph.value?.steps||[]
 if(steps.length>=12)return '已达到 12 步上限，请先精简步骤。'
 if(!steps.length&&op.write)return '先选择查询步骤，核对数据后再添加写入。'
 if(op.write&&steps.some(s=>s.write&&s.binding_id===op.binding_id&&s.method===op.method&&s.path===op.path))return '已经有相同的写入操作，不能重复添加。'
 return ''
}
async function operations(){
 previousAllowed.value=false
 const choices=[]
 for(const p of index.value.plans.filter(r=>r.active)){
  const versions=await get('/plans/'+p.id+'/versions')
  for(const v of versions){
   const source=v.definition.graph
   if(graph.value?.department&&source.department!==graph.value.department)continue
   for(const op of source.steps){
    const binding=bindings.value.find(b=>b.id===op.binding_id)
    choices.push({op,binding,live:v.revision===p.active,pin:{id:p.id,revision:v.revision},
     title:source.name+' · 第 '+v.revision+' 版',reason:reasonFor(op,p,v,binding)})
   }
  }
 }
 library.value=choices
 if(choices.length)await nextTick(()=>{
  operationList.value?.focus({preventScroll:true})
  operationList.value?.scrollIntoView({block:'start'})
 })
 if(!choices.length)note.value='暂无可复用的已授权操作。可以从接口说明导入。'
}
function reuse(choice){
 const op=copy(choice.op)
 if(choice.reason||!active(choice.binding)){error.value=choice.reason||'授权已到期，请重新申请。';return}
 op.source_plan=choice.pin.id
 op.source_revision=choice.pin.revision
 op.source_operation=op.id
 op.id='step'+Date.now()
 op.inputs=op.inputs.map(r=>{
  if(r.op==='fixed')return r
  const field={...r,from:r.from==='input.number'?'input.number':''}
  for(const key of ['op','args','options','factor','timezone','default'])delete field[key]
  return field
 })
 if(!graph.value){
  start({name:op.name+'组合',steps:[op],department:choice.binding.department})
  return
 }
 graph.value.department=choice.binding.department;example.value=false;number.value=''
 const write=graph.value.steps.findIndex(s=>s.write)
 graph.value.steps.splice(!op.write&&write>=0?write:graph.value.steps.length,0,op)
 library.value=[]
 note.value=op.name+'已加入，请核对下方来源字段，再预演。'
}
async function assistImport(){
 const gaps=[...importGaps.value]
 if(!graph.value){
   open({name:'接口资料核对',steps:[operation('first','待补充的查询')],import_gaps:gaps})
   await save()
 }else if(gaps.length)graph.value.import_gaps=gaps
 await nextTick()
 helpForm.value?.showImport()
}
function add(o={}){
 const next={...operation('step'+Date.now(),'新操作'),...o}
 if(!graph.value)start({name:next.name,steps:[next],import_gaps:[...importGaps.value]})
 else{
   graph.value.steps.push(next)
   if(o.method)graph.value.import_gaps=[...importGaps.value]
 }
 candidates.value=[]
}
async function trial(){
 const previous=preview.value
 if(previous)page.value='edit'
 example.value=false;clear()
 if(!locked.value&&can('configure')&&page.value==='edit')graph.value.progress='preview'
 if(index.value.roles.includes('configure')&&!locked.value&&(dirty||!draft.value.id))await save()
 else if(dirty)throw Error('草稿有未保存的修改')
 preview.value=await post(pathname()+'/preview',{revision:draft.value.revision,number:number.value})
 previewNotes.value=previewDifferences(previous,preview.value)
 const active=index.value.plans.find(p=>p.id===draft.value.id)?.active
 activeVersion.value=active?(await get(pathname()+'/versions')).find(v=>v.revision===active):null
 page.value='preview';focus()
}
async function publish(){
 const ids=preview.value.writes.map(x=>x.node)
 if(expiredProof.value)return
 try{await post(pathname()+'/publish',{revision:draft.value.revision,confirmed:ids.filter(x=>checked.value.includes(x))})}
 catch(e){
   if([403,409].includes(e.response?.status)){
     proofError.value=e.response.data?.detail||'办理条件有变化，请重新预演。'
     checked.value=[];focus();return
   }
   throw e
 }
 const next=guided.value&&orderLookup.value&&preview.value.values.order?.number&&graph.value.trigger==='manual'?{
   plan:draft.value.id,version:draft.value.revision,actor:index.value.me,until:preview.value.valid_until*1000,
   sources:graph.value.steps.map(op=>[op.binding_id,index.value.targets.find(t=>t.id===op.binding_id)?.revision]),
   label:preview.value.values.order.number,number:number.value
 }:null
 await home()
 if(canReuse(next,index.value)){
   lastOrder.value=next
   forgetTimer=setTimeout(forgetOrder,next.until-Date.now())
 }
 note.value='已发布。选择下方的“发起业务”才能提交正式单据。'
}
const initialAccess=ref('')
async function targets(mode='',ops=null){
 approvalSteps.value=ops
 if(graph.value&&!locked.value&&can('configure')&&page.value==='edit')graph.value.progress='authorization'
 if(dirty)await save()
 await reload()
 initialAccess.value=mode==='expired'&&index.value.targets.some(expired)?'expired':''
 page.value='auth'
 if(draft.value.id){
   const url=new URL(location.href);url.searchParams.set('auth','1')
   window.history.replaceState(window.history.state,'',url.href)
 }
 focus()
}
async function returnFromApproval(){
 await reload()
 page.value=graph.value?'edit':'home'
 if(graph.value&&!locked.value&&can('configure'))graph.value.progress='systems'
 approvalSteps.value=null
 rememberDraft()
 focus()
}
async function send(form){await post('/targets',form);await reload();note.value='申请已提交，请另一位管理员在系统授权中批准。'}
function change(t,action,credential){
 if(action==='revoke'&&!window.confirm('撤销后，依赖此系统的流程将不能继续，请确认。'))return
 const fields=t.config.auth==='mtls'?{cert:credential}:{credential}
 act(async()=>{await post('/targets/'+t.id+'/'+action,{revision:t.revision,...fields});await reload()
   note.value=action==='rotate'?'已为「'+t.name+'」重新申请，等待另一位管理员批准。原凭据已停用。':'授权状态已更新。'
   focus()})
}
const stopped=ref(null)
async function pause(plan){
 if(!window.confirm('暂停“'+plan.current_name+'”后不能发起或确认新发送。已经发给对方的单据不会撤回。'))return
 stopped.value=await post('/plans/'+plan.id+'/pause',{revision:plan.active})
 await reload()
 note.value='已暂停。重新启用前请先核对在途单据，再预演和发布。'
}
let lastRecord=''
watch(()=>page.value==='detail'&&detail.value?.state==='sending'&&selected.value?.id,(id,_,cleanup)=>{
 if(!id)return
 let active=true,timer,remaining=15
 cleanup(()=>{active=false;clearTimeout(timer)})
 async function refresh(){
  const current=detail.value
  try{
   const next=await get('/reviews/'+id)
   if(active&&current===detail.value)detail.value=next
  }catch{ return } // Keep manual refresh available if the connection drops.
  if(active&&--remaining>0&&detail.value.state==='sending')timer=setTimeout(refresh,2000)
 }
 timer=setTimeout(refresh,1000)
})
async function inspect(r){
 lastRecord=r.id
 selected.value=r;reason.value=''
 detail.value=await get('/reviews/'+r.id)
 selected.value={...r,requester:detail.value.requester||r.requester};page.value='detail';focus()
}
const hasConfirmed=computed(()=>detail.value&&receiptSteps(detail.value).some(r=>r.completed))
async function decide(action){
 if(action==='confirm'&&!window.confirm(hasConfirmed.value?'只继续尚未发送的步骤，已有回执的单据不会重发。确认继续？':'确认现在向列出的接收方发送这些字段？'))return
 if(action==='return'&&hasConfirmed.value&&!window.confirm('只退回剩余步骤，已确认的单据仍会保留。确认退回？'))return
 if(action==='retry'&&!window.confirm('将重新查询对方记录并核对原单。如果仍未登记，将向同一接收方补发一次。确认继续？'))return
 let result
 try{result=await post('/reviews/'+selected.value.id+'/'+action,{reason:reason.value,node:detail.value.retry_node})}
 catch(e){
  await inspect(selected.value)
  if(detail.value.state==='sending'&&action==='confirm')return
  if(detail.value.state==='unknown'&&action==='confirm'){note.value='对方可能已收到。请先查询记录，避免重复发送。';return}
  throw e
 }
 await inspect(selected.value)
 if(result.retry_node&&detail.value.state==='unknown')detail.value.retry_node=result.retry_node
}
async function exportTemplate(){
 const template=await post('/templates/export',{graph:graph.value})
 const link=document.createElement('a')
 link.href=URL.createObjectURL(new Blob([JSON.stringify(template,null,2)],{type:'application/json'}))
 link.download='业务字段模板.json';link.click();URL.revokeObjectURL(link.href)
 note.value='已导出字段与规则。模板不含系统地址、部门、账号或真实单号。'
}
async function loadTemplate(e){
 const file=e.target.files[0];e.target.value=''
 if(!file)return
 if(file.size>262144){error.value='模板文件过大。';return}
 await act(async()=>{portable.value=await post('/templates/import-preview',{text:await file.text()})})
}
function download(){
 const a=document.createElement('a')
 a.href=URL.createObjectURL(new Blob(['请提供内网 HTTPS 地址、测试账号的申请方式、查询与写入路径、允许字段、单位、成功标志和回执查询说明。请通过企业凭据系统单独交付密钥。'],{type:'text/plain'}))
 a.download='接口资料清单.txt';a.click();URL.revokeObjectURL(a.href)
}
</script>
<template>
<section class="studio" aria-label="自助接入">
<div class="line"><h2 ref="top" tabindex="-1">{{recordsOnly&&page==='home'?'查找单据与复核':({home:'添加应用',edit:'配置业务',auth:'申请与审批',detail:'执行详情',preview:'核对发送内容',history:'版本记录',run:'发起业务'})[page]}}</h2><button v-if="page!=='home'" @click="act(home)" :disabled="busy">{{recordsOnly?'返回查单列表':'保存并返回'}}</button>
<button v-if="!recordsOnly&&(can('configure')||can('approve'))&&['home','edit'].includes(page)" @click="act(targets)" :disabled="busy">系统授权</button>
<button v-if="page==='edit'&&draft.id" :disabled="busy" @click="act(async()=>{if(dirty)await save();link()})">复制草稿链接</button>
<button v-if="!recordsOnly&&can('configure')&&['home','edit'].includes(page)" @click="download">下载资料清单</button></div>
<p role="alert" v-if="error" class="bad">{{error}}</p>
<div v-if="conflict"><p>已保留本页修改，原草稿没有被覆盖。</p><button @click="act(async()=>{draft={};await save()})">另存为新草稿</button></div>
<p role="status" v-if="busy||note">{{busy?'正在处理，请稍候…':note}}</p>
<p v-if="page==='edit'&&suggestedSoftware" class="tip">管理员建议核对「{{suggestedSoftware.name}}」。请确认适用的步骤和字段，再自行选择。</p>
<fieldset :disabled="busy">
<template v-if="!recordsOnly&&!guided&&!locked&&(page==='home'||page==='edit')&&can('configure')">
<div class="line"><label class="upload">导入接口说明<input aria-label="导入接口说明" type="file" accept=".yaml,.yml,.json" @change="imported"></label>
<label class="upload" v-if="page==='home'">导入业务模板<input type="file" accept=".json" @change="loadTemplate"></label>
<button v-else @click="act(exportTemplate)">导出字段模板</button>
<button v-if="page==='home'" @click="blank">手动配置</button><button v-else @click="add()">＋ 添加操作</button></div>
<div class="line">
<button @click="act(operations)">{{page==='edit'?'复用已发布的操作':'从已批准的步骤开始'}}</button>
<button v-if="library.length" @click="library=[]">取消选择</button>
</div>
<section v-if="library.length" ref="operationList" tabindex="-1" style="scroll-margin-top:10rem" aria-label="选择已批准的步骤">
<h3>{{graph?'接下来做什么？':'从哪个步骤开始？'}}</h3>
<p>每步可以来自不同业务。先查资料，再决定是否写入。加入后会保留所选版本。</p>
<label v-if="library.some(c=>!c.live)"><input type="checkbox" v-model="previousAllowed">同时显示历史版本</label>
<article v-for="c in availableOps" :key="c.pin.id+'-'+c.pin.revision+'-'+c.op.id">
<b>{{c.op.name}} · {{c.binding?.name||'原授权已变更'}}</b> {{c.title}} · {{c.live?'当前版本':'历史版本'}} · {{c.op.write?'复核写入':'只读查询'}}
<p v-if="c.reason">{{c.reason}}</p>
<template v-else>
<p>可取得{{c.op.outputs.map(r=>r.label||label(r.as)).join('、')}}。</p>
<button @click="reuse(c)">{{graph?'复制到当前业务':'以此步骤新建'}}</button>
</template></article>
</section>
<article v-if="importIssues.length"><h3>需要管理员补资料</h3><p v-for="(issue,i) in importIssues" :key="i">{{issue}}</p>
<button @click="act(assistImport)">{{graph?'带当前草稿申请协助':'建草稿并申请协助'}}</button></article>
<article v-else-if="graph?.import_gaps?.length"><p>接口说明第 {{graph.import_gaps.join('、')}} 项需要补充资料。仅保留序号，未导入这些操作。</p>
<button @click="helpForm?.showImport()">带当前草稿申请协助</button>
<button @click="graph.import_gaps=[]">不需要这些操作</button></article>
<article v-for="o in candidates" :key="o.method+o.path"><b>{{o.name}}</b> {{o.method}} {{o.path}} · {{o.inputs.length}} 个输入，{{o.outputs.length}} 个返回字段 <ul><li v-for="(r,k) in importReadiness(o).items" :key="k">{{r.label}} · {{r.detail}}</li></ul><button type="button" @click="add(o)">采用此操作</button></article>
</template>
<template v-if="page==='home'">
<template v-if="!recordsOnly">
<article v-if="upgradeSource" aria-label="模板变化">
 <h3>升级“{{upgradeSource.old.name}}”前先核对</h3>
 <p>原模板第 {{upgradeSource.old.template_version||1}} 版 → 第 {{upgradeSource.next.template_version}} 版。另存后仍要选择连接、商品、部门和报价，原单和原流程不变。</p>
 <ul><li v-for="(item,i) in changes(upgradeSource.old,upgradeSource.next,index.targets)" :key="i">{{item}}</li></ul>
 <button @click="upgradeSource=null">取消升级</button>
 <button @click="upgradeTemplate">另存新版草稿</button>
</article>
<article v-if="portable"><h3>确认要导入的操作</h3><p v-for="s in portable.steps" :key="s.id">{{s.name}} · {{s.inputs.length}} 个输入，{{s.outputs.length}} 个输出</p>
<p>请重新填写接口路径、授权系统和接收方，再预演。</p><button @click="start(portable);portable=null">使用此结构</button><button @click="portable=null">取消</button></article>
<HttpTemplateLibrary v-if="can('configure')" :index="index" :bindings="bindings" @select="start" @run="r=>act(()=>useTested(r))" @review="id=>act(()=>inspect({id}))" @navigate="(...args)=>emit('navigate',...args)"/>
<p v-else>请选择已保存的业务或等待您处理的记录。修改配置需要接口管理员权限。</p>
<details v-if="can('configure')"><summary>第一次使用？看一张单如何完成</summary>
<p>① 选“订单缺货提醒”，告诉系统从哪里查订单、从哪里查库存、把缺货提醒发给谁。</p>
<p>② 用单号预演。订购 8 件、库存 3 件，页面应显示缺货 5 件。预演只查询，不通知采购。</p>
<p>③ 核对字段和数量后发布。点“发起业务”，由另一名管理员复核。回到本页查看接收方编号，或点“暂停”停止新业务。</p></details>
<div class="line"><h3>我的业务</h3><button @click="act(reload)">刷新记录</button></div>
<article v-if="stopped"><h3>暂停时仍需核对的单据</h3>
<p v-if="!stopped.pending.length">当前没有你需要处理的单据。</p>
<p v-if="stopped.more">已列出最近 20 张，更多请到运行记录查看。</p>
<div v-for="r in stopped.pending" :key="r.id" class="line">
 <span>第 {{r.revision}} 版 · {{new Date(r.created_at).toLocaleString('zh-CN')}}</span>
 <button @click="act(()=>inspect(r))">{{statuses[r.state]}} · 打开原单</button>
</div><button @click="stopped=null">收起清单</button></article>
<p v-if="!index.plans.length">{{can('configure')?'选一个模板开始，离开后可在这里继续。':'没有可操作的业务。你可以在下方查找有权查看的单据。'}}</p>
<article v-for="r in index.plans" :key="r.id">
<div class="line"><b>{{r.current_name||r.draft.name}}</b>{{r.active?'使用版本 '+r.active:'未启用'}}
<small v-if="templateOf(r.draft)">模板第 {{r.draft.template_version||1}} 版</small>
<button v-if="can('configure')&&!r.published_only&&isNewer(r.draft)" @click="compareTemplate(r);nextTick(()=>top?.focus())">查看模板升级差异</button>
<button v-if="!r.published_only&&(can('configure')||can('publish'))" @click="open(r.draft,r);rememberDraft()">{{can('configure')?'继续配置':'预演与发布'}}</button>
<button @click="act(async()=>{open(r.draft,r);history=await get(pathname()+'/versions');page='history'})">版本历史</button>
<details v-if="r.active&&r.current_trigger==='event'"><summary>给接口管理员的事件信息</summary>流程标识 {{r.id}} · 修订 {{r.active}}。使用第一步的应用身份签名。</details>
<button v-if="can('publish')&&r.active" @click="act(()=>pause(r))">暂停</button>
<button class="primary" v-if="can('run')&&r.active&&r.current_trigger==='manual'" @click="act(()=>useTested(r))">发起业务</button>
</div></article>
</template>
<h3 v-if="!recordsOnly">执行记录与复核</h3>
<div class="line">
<input type="search" v-model="query" placeholder="业务名称、记录编号或日期" aria-label="查找执行记录">
<label>开始日期<input v-model="startDate" type="date" :max="endDate"></label>
<label>结束日期<input v-model="endDate" type="date" :min="startDate"></label>
<select v-model="statusFilter" aria-label="办理状态"><option value="">全部状态</option><option v-for="(label,value) in statuses" :value="value" :key="value">{{label}}</option></select>
</div>
<p v-if="recordError" role="alert">{{recordError}}<button @click="fetchRecords()">重新查找</button></p>
<p v-else-if="loadingRecords" role="status">正在查找记录…</p>
<p v-else-if="!filtered.length">{{query||statusFilter||startDate||endDate?'没有匹配记录，请更换关键词或日期。':'正式发起的单据会显示在这里。'}}</p>
<div v-if="!recordError&&!loadingRecords">
<div class="line record" :data-record="r.id" v-for="r in filtered" :key="r.id"><b>{{r.name}} · 版本 {{r.revision}}</b>{{new Date(r.created_at).toLocaleString('zh-CN',{hour12:false})}} <button @click="act(()=>inspect(r))">{{statuses[r.state]}} · 查看</button></div>
<div class="line" v-if="previousPages.length||more">
<button :disabled="!previousPages.length" @click="fetchRecords(previousPages.at(-1),previousPages.slice(0,-1))">上一页</button>
<span role="status">第 {{previousPages.length+1}} 页</span>
<button :disabled="!more" @click="fetchRecords(more,[...previousPages,cursor])">下一页</button></div>
</div>
</template>
<HttpTargetApproval :single-system="!!approvalSteps" :departments-allowed="index.departments" :initial-access="initialAccess" :expired="expired" :certificates="index.certificates||[]" :client-certificates="index.client_certificates||[]" v-if="page==='auth'" :apps="apps" :steps="approvalSteps||graph?.steps||[]" :targets="index.targets" :me="index.me" :roles="index.roles" :offset="graph?.offset_param" @send="x=>act(()=>send(x))" @change="change" @grant="act(registerApp)" @close="act(returnFromApproval)"/>
<template v-if="page==='history'">
<h3>历史版本</h3><p>恢复会创建草稿，重新预演发布后才生效。</p>
<article v-for="v in history" :key="v.revision">版本 {{v.revision}} · {{v.definition.graph.name}} · {{v.definition.graph.steps.map(x=>x.name).join(' → ')}}
<details><summary>对比当前草稿</summary>
<ul><li v-for="(item,i) in changes(v.definition.graph,graph,index.targets)" :key="i">{{item}}</li></ul></details>
<button v-if="can('configure')&&!locked" @click="act(()=>restoreVersion(v))">恢复为草稿</button></article>
<p v-if="!history.length">还没有发布过版本。</p>
</template>
<template v-if="page==='edit'||page==='preview'">
<ol><li>1 选业务</li><li :class="{here:page==='edit'}">2 连接与字段</li><li :class="{here:preview}">3 预演</li><li>4 发布</li></ol>
</template>
<template v-if="page==='edit'">
<p v-if="locked">这是同事的配置。可核对和预演，修改前请复制为自己的草稿。<button v-if="can('configure')" @click="locked=false;draft={};act(save)">复制为我的草稿</button></p>
<SetupHelp ref="helpForm" v-if="!locked&&can('configure')" :department="graph.department" :departments="index.departments" @ask="data=>act(()=>askHelp(data))"/>
<p v-if="resume" role="status">上次停在“{{resume}}”。已保留配置，业务单据须重新读取。</p>
<button v-if="guided" @click="guided=false">展开高级设置</button>
<button v-else-if="purchase&&purchaseGroups(graph.steps,accepted).length" @click="guided=true">返回简明向导</button>
<fieldset :disabled="locked||!can('configure')"><div class="grid"><label>业务名称<input v-model="graph.name"></label><label v-if="!guided||graph.trigger!=='manual'">如何启动<select v-model="graph.trigger"><option value="manual">手动输入单号</option><option value="event">收到已签名的事件</option><option value="workflow">工单或费用流程完成后</option><option value="timer">定时查询指定单号</option></select></label>
<label v-if="graph.trigger==='workflow'">从哪条流程取得单号<select v-model="graph.workflow_id"><option value="">选择已发布且未配置旧通知的流程</option><option v-for="u in index.upstream" :key="u.id" :value="u.id">{{u.name}} · {{departmentName(u.department)}}</option></select></label>
<template v-if="graph.trigger==='timer'"><label>下次从哪个标记继续（可选）<select v-model="graph.offset_from"><option value="">每次从头读取</option><option v-for="s in sources(graph.steps.length).slice(1)" :key="s.path" :value="s.path">{{s.label}}</option></select></label><label v-if="graph.offset_from">查询参数名<input v-model="graph.offset_param" placeholder="since"></label><label>每隔几分钟<input type="number" v-model.number="graph.interval" min="5"></label><label>查询单号<input v-model="graph.scheduled_number"></label></template></div>
<p v-if="guided&&graph.trigger==='manual'">由办理人选单后发起。保存或启用都不会自动发送。</p>
<p class="tip" v-if="example">示例演练 · 订购 8 件，库存 3 件，缺货 5 件。库存充足时不发送，查不到商品时停止处理。选择真实系统后清空示例。</p>
<div v-if="!guided" class="steps" aria-label="执行顺序"><span v-for="(o,i) in graph.steps" :key="o.id">{{i+1}} · {{o.name}} <small>{{o.write?'确认后发送':'只读'}}</small></span></div>
<p v-if="!guided&&bindings.length&&graph.steps.some(o=>!accepted(o).length)">有步骤还没有匹配的授权。请核对接口路径、字段与密级，再从“系统授权”申请。</p>
<div v-if="index.targets.some(t=>expired(t)&&(!graph.department||t.department===graph.department))&&!bindings.length" role="alert" class="expiry-warning">
  <strong>当前没有可用授权，已有授权已过期。</strong>
  <template v-if="can('configure')"><p>更新凭据并请另一位管理员批准，再回到这份草稿预演。</p>
  <button @click="act(()=>targets('expired'))">查看过期授权</button></template>
  <p v-else>请联系部门管理员更新授权，再回到这份草稿预演。</p>
</div>
<p v-else-if="blockedDraft" role="alert">草稿使用的软件授权已失效。请在系统授权里更新，或重新选择可用软件。</p>
<p v-else-if="!bindings.length&&!groups.length">没有可用系统？使用“系统授权”申请连接，或先保存草稿等同事处理。</p>
<article v-if="purchase">
 <h3>本次处理范围</h3>
 <label><input type="checkbox" v-model="graph.whole_order" @change="scopeChanged">按整张销售单核算缺货</label>
 <p v-if="!graph.whole_order">{{orderLookup==='odoo_order'?'只处理选中的一行。多行订单请选整单，避免重复使用库存。':'只接收一行商品。多行订单请选整单。'}}</p>
 <template v-else>
 <p>按行号依次分配同一商品的库存，库存足够的行不采购。按件核算。分仓时，原单和库存都要提供同一仓库。不同币种不合计，收单方必须能明确指定币种。可用统一报价，也可以按已授权的物料报价分别建立采购草稿。</p>
 <p v-if="!bindings.some(t=>t.config.purchase_limit>1)" role="alert">还没有整单授权。请让管理员在系统授权里为销售和采购分别设置可处理的行数。</p>
 <details v-if="orderLookup==='doli_order'" :open="warehouses.length>0">
  <summary>按仓库分别核算（可选）</summary>
  <p>适用于 Dolibarr 销售单逐行指定仓库，商品资料提供各仓实物库存的情况。添加前请核对软件授权，每个仓库单独选择报价和收货作业。</p>
  <div class="grid">
   <label>销售单上的仓库信息<select v-if="!warehouseField" v-model="warehouseSource">
    <option value="body.lines.0.fk_warehouse">明细行的仓库编号</option>
    <option value="body.lines.0.array_options.options_warehouse">明细行的自定义仓库字段</option>
   </select><span v-else> · {{warehouseField.from.endsWith('.fk_warehouse')?'明细行的仓库编号':'明细行的自定义仓库字段'}}（移除所有仓库后可改）</span></label>
   <label>销售系统仓库编号<input inputmode="numeric" maxlength="9" placeholder="例如 12" v-model="warehouseInput" @input="warehouseError=''" @keydown.enter.prevent="setWarehouse()"></label>
  </div>
  <button type="button" @click="setWarehouse()" :disabled="warehouses.length>=5">添加仓库</button>
  <p role="alert" v-if="warehouseError">{{warehouseError}}</p>
  <div class="line"><button v-for="id in warehouses" :key="id" type="button" @click="setWarehouse(id)">移除 {{id}} 号仓</button></div>
  <p v-if="warehouses.length">仅使用已选仓库的库存，缺少数据时停止。请为新增的库存字段申请授权，重新核对报价后再预演。</p>
  <p v-else>尚未分仓，按商品总库存核算。</p>
 </details>
<div>
 <h4>先核对库存包含哪些数量</h4>
 <p>按销售系统的库存记录选择。改动后，请重新核对下方补货数量，避免抵扣两次。</p>
 <label>库存是否包含仍在途的数量
  <select v-model="graph.stock_includes_transit" @change="stockChanged">
   <option :value="null">尚未核实</option><option :value="false">不包含</option><option :value="true">已包含</option>
  </select>
 </label>
 <label>库存是否包含已收货的数量
  <select v-model="graph.stock_includes_received" @change="stockChanged">
   <option :value="null">尚未核实</option><option :value="true">已包含</option><option :value="false">不包含</option>
  </select>
 </label>
 <p v-if="graph.stock_includes_transit===true" role="alert">此模板读取实存库存，与已包含在途的口径冲突。请核对来源后再预演。</p>
 <p v-if="graph.stock_includes_received===false" role="alert">请先更新库存来源，核对已收货数量后再预演。</p>
</div>
 <h4>核对已有补货</h4>
 <p v-if="graph.supplies.some(s=>!s.confirmed)" role="status" class="tip">有补货记录待核对。修改库存选项或补货数量后，请重新勾选对应记录。</p>
 <label><input type="checkbox" v-model="graph.remaining_clear">已查明下方未列出的物料都没有在途或待采购量</label>
 <small>此设置适用于这项业务后续处理的所有订单。情况变化请暂停业务并更新。</small>
 <small>按原单、仓库和物料各核定一次。没有补货也须填零。已收货和已取消的数量不计入在途，待采购仅填仍有效且未计入库存的草稿。</small>
 <div v-for="(s,i) in graph.supplies" :key="i" class="grid" @input="s.confirmed=false">
 <label>原销售单号<input maxlength="100" v-model.trim="s.order"></label><label>补货物料编码<input maxlength="80" v-model.trim="s.code"></label>
 <label>库存仓库（选填）<input maxlength="48" v-model.trim="s.warehouse" placeholder="默认仓"></label>
 <label>在途未入库（件）<input type="number" min="0" v-model.number="s.transit"></label><label>已有采购草稿（件）<input type="number" min="0" v-model.number="s.pending"></label>
 <label><input type="checkbox" v-model="s.confirmed" @input.stop>已核对到货、取消和未计入库存的有效草稿</label>
 <button @click="graph.supplies.splice(i,1)">移除此项</button></div>
 <button v-if="graph.supplies.length<20" @click="graph.supplies.push({order:'',code:'',transit:null,pending:null,confirmed:false})">添加已有补货</button>
 </template>
</article>
<article v-if="groups.length">
 <h3 data-stage="authorization" tabindex="-1">核对销售和采购软件</h3>
 <div class="grid">
  <div v-for="g in groups" :key="g.id">
    <label>{{g.label}}<select :aria-label="g.label" :value="g.value" @change="selectSystem(g,$event)">
      <option value="">选择已批准的软件</option>
      <option v-for="b in g.options" :key="b.id" :value="b.id">{{b.caption}} · {{departmentName(b.department)}}</option>
    </select></label>
    <small>{{g.text}}</small>
    <p class="tip">{{accessSummary(g,index.targets.filter(t=>!graph.department||t.department===graph.department),expired)}}</p>
    <button type="button" v-if="!g.options.length" @click="act(()=>targets('',g.ops))" :disabled="busy">只申请{{g.id==='seller'?'订单和库存读取':'采购所需权限'}}</button>

  </div>
 </div>
 <button v-if="groups.some(g=>!g.options.length)" type="button" @click="act(targets)" :disabled="busy">申请软件授权</button>
 <p v-if="!readyToCheck&&groups.every(g=>g.value)" role="status">请核对收单供应商和获批单价，确认无误后才能预演。</p>
</article>
<article v-if="quoteTargets.length">
 <h3>按物料选择已核准报价</h3>
 <p>同一仓库的同一种物料只选一份。按报价分别生成草稿，预演后逐张核对接收方。</p>
 <div class="line" v-for="(q,i) in quoteTargets" :key="q?.id||i">
  <div v-if="q" class="quote-summary"><b>{{q.name}}</b><div>{{quoteDescription(q)}}</div></div>
  <span v-else>原授权不可用</span>
  <button v-if="i" type="button" @click="graph.steps.splice(graph.steps.indexOf(extras[i-1]),1)">移除此报价</button>
 </div>
 <div class="line" v-if="quoteTargets.length<5">
  <button v-for="q in otherQuotes" :key="q.id" type="button" @click="addQuote(q)">添加 {{q.name}} · {{q.config.quote_codes.join('、')}}{{q.config.stock_warehouse?' · '+q.config.stock_warehouse+' 号仓':''}}</button>
 </div>
 <p v-if="quoteError" role="alert">{{quoteError}}</p>
</article>
<span v-if="purchase" data-stage="products" tabindex="-1"></span>
<PurchaseBindings v-if="purchase&&(!groups.length||buyer?.value)" :key="(sourceTarget?.id||'')+'~'+buyer?.value" :op="purchase" :targets="bindings.filter(t=>(!groups.length||t.id===buyer?.value)&&(!graph.whole_order||t.config.purchase_limit>1))" @changed="recheckPurchase"/>
<template v-if="guided&&!groups.length"><article v-for="op in graph.steps" :key="op.id">
<h3>{{op.name}}</h3>
<label>使用哪个系统<select :value="op.binding_id" @change="apply(op,$event.target.value)"><option value="">选择已批准的软件</option><option v-for="b in accepted(op)" :key="b.id" :value="b.id">{{b.caption}} · {{departmentName(b.department)}}</option></select></label>
<p>{{op.write?'复核通过后才会写入':'只读取业务资料'}}</p>
</article>
<p v-if="graph.steps.some(s=>s.inputs.some(i=>i.op==='fixed'&&!i.options?.value||i.op==='enum'&&!Object.keys(i.options||{}).length))" role="status">商品或供应商还没有对应，请管理员协助，或展开高级设置核对。</p>
</template>
<template v-else-if="!guided">
<button v-if="removed" @click="restoreSteps">撤销上次步骤调整</button>
<HttpOperationEditor :approved-mappings="approvedFor(graph,index.canvas?.find(p=>p.id===draft.id)?.graph,i)" v-for="(op,i) in graph.steps" :key="op.id" :op="op" :bindings="accepted(op)" :sources="sources(i)" :index="i" :count="graph.steps.length" @move="d=>move(i,d)" @apply="id=>apply(op,id)" @remove="remove(i)" />
<details><summary>识别原单修订与明细行</summary><p>仅在对方能区分不同明细时填写。修订后先核对原单，避免重复采购。</p><div class="grid"><label v-for="(v,k) in {revision_from:'单据修订号',line_from:'明细行号'}" :key="k">{{v}}<select v-model="graph[k]"><option value="">不区分</option><option v-for="s in sources(graph.steps.length).slice(1)" :key="s.path" :value="s.path">{{s.label}}</option></select></label></div></details>
</template>
<RuleSentence :rule="graph.condition" :steps="graph.steps" :fields="sources(graph.steps.length)" :readonly="locked||graph.whole_order" :whole-order="graph.whole_order" @change="r=>graph.condition=r"/>
<p v-if="graph.steps.some(s=>s.write&&!s.verify_path)" class="tip">有接收方没有提供查证接口。如果发送超时，请人工核对原单，不要重复发起。</p>
</fieldset>
<span data-stage="order" tabindex="-1"></span>
<BusinessPicker v-if="orderLookup&&!blockedDraft" :key="sourceTarget?.id+'~'+buyer?.value" :target="sourceTarget" :operation="orderLookup" title="按销售单号查找" @choose="r=>number=r?.ref||''"/>
<p class="tip" v-if="guided&&orderLookup&&sourceTarget&&!sourceTarget.config.directories?.includes(orderLookup)">销售系统尚未授权按单号查找。请管理员开通订单目录，再选择原销售单。</p>
<div class="line actions" data-stage="preview" tabindex="-1"><label v-if="!guided||!orderLookup">{{guided?'查询内容':'真实业务单号'}}<input v-model.trim="number" placeholder="只读取这一张单"></label><button v-if="can('configure')" @click="act(save)">保存草稿</button><button class="primary" :disabled="!number||blockedDraft||!readyToCheck" @click="act(trial)">测试连接并预演</button></div>
</template>
<template v-if="page==='run'"><article><h3>{{selected.current_name}} · 正式发起</h3><p>运行已发布的版本 {{selected.active}}。涉及发送时，需由另一位管理员复核。</p><p v-if="blockedRun" role="alert">当前版本缺少有效授权，不能发起。请返回系统授权检查每套软件，再预演并发布。</p><template v-else><label v-if="!runTarget?.config.directories?.includes(runLookup)">单号<input v-model.trim="number"></label>
<p v-if="lastOrder" class="tip">沿用刚预演的销售单 <b>{{lastOrder.label}}</b>。确认发起时会重新读取订单和库存。<button type="button" @click="forgetOrder">换一张销售单</button></p>
<BusinessPicker v-else-if="runLookup" :target="runTarget" :operation="runLookup" title="查找原销售单" @choose="r=>number=r?.ref||''"/>
<button class="primary" :disabled="!number" @click="act(async()=>{const r=await post('/plans/'+selected.id+'/run',{revision:selected.active,number});forgetOrder();await inspect({...r,requester:index.me})})">确认发起</button></template></article></template>
<template v-if="page==='detail'||page==='preview'">
<h3>{{page==='preview'?(preview.reconcile?'待对账 · 未发送':'预演成功 · 未写入任何系统'):originalReceipt?'已找到原单回执，未重复发送':statuses[detail.state]}}</h3>
<p v-if="page==='preview'&&preview.reconcile">已暂停本次发送。请在采购软件中用原销售单号查找采购草稿，核实已下单数量后，再返回调整。</p>
<p v-else-if="page==='preview'&&graph.steps.some(o=>o.write)&&!preview.writes.length" class="tip">这张单没达到发送条件，没有发单。请返回调整，选择需要发送的单据再核对接收方。</p>
<p v-else-if="page==='preview'">{{graph.steps.some(o=>o.write)?(graph.steps.some(o=>!o.write)?'只读查询已通过。':'只核对了字段，未测试对方的写入权限。')+'写入仍需正式发起并复核。':'这项业务只查询资料，不会向对方写入数据。'}}预演结果 15 分钟内有效。</p>
<p v-if="page==='detail'&&detail.current!==detail.revision" class="tip">本单使用第 {{detail.revision}} 版。{{detail.current?'当前已发布第 '+detail.current+' 版，本单仍按发起时的版本复核。':'此业务已暂停，请核对历史记录或退回。'}}</p>
<article v-if="page==='preview'" aria-label="预演与复核">
 <b>{{departmentName(graph.department)}} · {{preview.writes.length?'由'+(preview.routing?.reviewer||'另一位有复核权限的管理员')+'复核':'本次无需复核'}}</b>
 <p v-if="expiredProof" role="alert">{{proofError||'预演已过期，这期间库存或单据可能发生了变化。'}} 尚未发送，请重新读取后核对。</p>
 <p v-else-if="!preview.reconcile">剩余 {{Math.floor(seconds/60)}} 分 {{seconds%60}} 秒 · 启用不会发送这张单</p>
 <button v-if="!preview.reconcile" @click="act(trial)">重新预演并对比</button>
 <ul v-if="previewNotes.length" aria-label="与上次预演的差异"><li v-for="s in previewNotes" :key="s">{{s}}</li></ul>
</article>
<template v-for="view in [page==='preview'?preview:detail.preview]">
<article><h3>{{pickedOrder?'原始单据':'查询内容'}} {{pickedOrder?.number||view.values.input.number}}</h3>
<div class="line" v-for="(fields,k) in view.values" :key="k" v-show="k!=='input'||!pickedOrder"><b>{{k==='input'?'输入':graph?.steps.find(s=>s.id===k)?.name||detail?.labels?.[k]||'上游单据'}}</b><span v-for="(v,f) in fields" :key="f">{{k==='order'&&f==='price'?'销售单价':label(f)}}　{{v}}</span></div></article>
<p v-if="view.values.order?.quantity!=null&&view.values.stock?.available!=null" class="tip">订购 {{view.values.order.quantity}} 件，库存 {{view.values.stock.available}} 件，缺货 {{Math.max(0,view.values.order.quantity-view.values.stock.available)}} 件。</p>
<p v-if="view.values.order?.qty!=null&&view.values.stock?.free!=null" class="tip">订购 {{view.values.order.qty}} 件，库存 {{view.values.stock.free}} 件，缺货 {{Math.max(0,view.values.order.qty-view.values.stock.free)}} 件。</p>
<p v-if="view.routing?.alternate">本次进入另一业务 · {{view.routing.alternate}}</p>
<p v-for="(v,k) in view.routing?.merged" :key="k">业务结果 · {{k}}　{{v??'未提供'}}</p>
<article v-if="view.routing?.reviewer">
 <h3>由 {{view.routing.reviewer}} 复核本单</h3>
 <p v-if="view.routing.net">未税 {{view.routing.net}} 元。{{view.routing.advice}}</p>
 <small v-for="c in view.routing.citations" :key="c.filename">《{{c.filename}}》第 {{c.version}} 版</small>
</article>
<article v-if="view.reconcile" role="alert">
 <h3>请先核对采购差额</h3>
 <p>{{view.reconcile.message}}</p>
 <p v-for="d in view.reconcile.changes" :key="[d.line,d.code,d.warehouse].join('-')">
  {{warehouseName(d.warehouse)}} · 物料 {{d.code}} · 原单行号 {{d.line}}，上次需 {{d.before}} {{d.unit}}，本次需 {{d.after}} {{d.unit}}，{{d.difference>0?'增加':'减少'}} {{Math.abs(d.difference)}} {{d.unit}}。
 </p>
</article>
<section v-if="page==='preview'&&view.prior_review" aria-label="原采购记录">
 <p v-if="!view.reconcile">这张单已办理过，发送内容相同。可直接核对已有回执。</p>
 <button v-if="!priorReceipt" :disabled="busy" @click="act(showPrior)">查看原采购回执</button>
 <template v-else>
  <button @click="priorReceipt=null">收起原回执</button>
  <ReceiptProgress :detail="priorReceipt" :reviewable="false"/>
  <p v-if="priorReceipt.state!=='confirmed'">请从运行记录打开原销售单，核实未完成的步骤。此处仅供查看。</p>
 </template>
</section>
<article v-if="view.purchase">
 <h3>共需采购 {{view.purchase.total}} 件 · 已核对 {{view.purchase.lines.length}} 行</h3>
 <p>同仓同物料的库存和补货只抵扣一次。报价有效至 {{view.purchase.until}}。</p>
 <div class="line" v-for="(item,i) in view.purchase.lines" :key="item.line">
 <b>原单行号 {{item.line}} · 物料 {{item.code}} · {{warehouseName(item.warehouse)}}</b><span>订购 {{item.qty}} 件</span>
 <span v-if="view.purchase.lines.findIndex(x=>x.code===item.code&&x.warehouse===item.warehouse)===i">库存 {{item.stock}} · 在途 {{item.transit}} {{item.stock_includes_transit?'（已含在库存）':''}} · 待采购 {{item.pending}}</span>
 <span v-else>沿用同物料的剩余库存</span>
 <strong>{{item.needed?'补购 '+item.needed+' 件':'无需采购'}}</strong>
 </div>
</article>
<p v-if="!view.writes.length">本次无需向外部系统发送数据。<span v-if="page==='preview'&&!view.reconcile&&graph.steps.some(o=>o.write)">请返回调整，选择一张能触发写入的单据再发布。</span></p>
<article v-for="w in view.writes" :key="w.node"><h3>{{w.system}} · {{w.operation}}</h3>
<p v-if="w.names?.supplier">收单供应商　<strong>{{w.names.supplier}}</strong></p>
<template v-if="view.purchase">
 <div class="line" v-for="(item,i) in view.purchase.lines.filter(x=>x.needed&&(!w.source_lines||w.source_lines.includes(x.line)))" :key="item.line">
 <b>原单行号 {{item.line}} · 物料 {{item.code}} · {{warehouseName(item.warehouse)}} · 采购数量 {{item.needed}} 件</b>
 <span>单价 {{w.fields.body.lines?.[i]?.subprice??w.fields.body.vals_list?.[0]?.order_line?.[i]?.[2]?.price_unit}}</span>
 </div>
 <p v-if="w.quote?.quote_contract">合同或报价单 {{w.quote.quote_contract}} · {{w.quote.quote_from}} 起生效</p>
 <p v-if="w.quote?.odoo_company||w.quote?.odoo_receipt_type">公司 {{w.quote.odoo_company||'默认'}} · 收货作业 {{w.quote.odoo_receipt_type||'默认'}}</p>
 <p v-if="w.quote" class="tip">{{w.quote.currency}} · 未税 {{w.quote.net}}<template v-if="w.quote.tax!=null"> · 税额 {{w.quote.tax}} · 含税 {{w.quote.gross}}（逐行四舍五入到分）</template><template v-else> · 请在询价单核对税额</template> · 报价有效至 {{w.quote.until}}</p>
 <details><summary>逐项核对发送字段</summary><p>{{displayFields(w.fields.body)}}</p></details>
</template>
<template v-else><template v-for="(group,k) in w.fields" :key="k"><p v-for="(value,f) in group" :key="f"><template v-if="typeof value==='object'">{{displayFields({[f]:value})}}</template><template v-else>{{label(f)}} → <b>{{value}}</b></template></p></template></template>
<label v-if="page==='preview'&&!preview.reconcile"><input type="checkbox" :disabled="expiredProof" v-model="checked" :value="w.node">已核对接收方、字段和单位</label>
</article>
</template>
<details v-if="page==='preview'" :open="!!activeVersion"><summary>{{activeVersion?'与使用中的第 '+activeVersion.revision+' 版比较':'查看首次发布范围'}}</summary>
<ul><li v-for="(item,i) in changes(activeVersion?.definition.graph,graph,index.targets)" :key="i">{{item}}</li></ul></details>
<p v-if="page==='preview'&&!preview.reconcile&&preview.writes.length!==graph.steps.filter(s=>s.write).length" role="status">本次没有覆盖全部接收方。请用能触发每张草稿的订单逐项核对后发布。</p>
<p v-if="page==='preview'&&!preview.reconcile&&!can('publish')">预演成功。请发布管理员打开本草稿，核对同一张单据后发布。</p>
<p v-if="page==='preview'&&blockedDraft" role="alert">授权已失效，请返回调整并重新预演。</p>
<div class="line" v-if="page==='preview'"><button @click="page='edit';clear()">返回调整</button><button v-if="index.roles.includes('publish')" class="primary" :disabled="expiredProof||!!preview.reconcile||blockedDraft||checked.length!==graph.steps.filter(x=>x.write).length" @click="act(publish)">发布到{{departmentName(graph.department)}}</button></div>
<template v-else>

<a v-for="(link,node) in detail.preview.links" :key="node" :href="link" target="_blank" rel="noopener noreferrer">打开接收方记录 · {{detail.labels[node]}}</a>
<p v-if="detail.reason">退回原因 {{detail.reason}}</p>
<p v-if="detail.state==='returned'&&!hasConfirmed" class="tip">本次未发送。{{selected.requester===index.me?'请先按退回原因核对原单。修正后到“添加应用”找到这项业务，点“发起业务”重新选单，系统会重新读取库存并交给另一位管理员复核。':'请发起人核对原单。重新提交前，无需再次办理。'}}</p>
<ReceiptProgress :detail="detail" :key="selected.id" :reviewable="can('review')&&['unknown','sending'].includes(detail.state)" @inspect="act(()=>decide('inspect'))" @refresh="act(()=>inspect(selected))"/>
<p v-if="detail.state==='waiting'&&detail.can_confirm===false&&detail.preview.routing?.reviewer">这张单已交给 {{detail.preview.routing.reviewer}}。你可以查看，不能代为办理。</p>
<template v-else-if="can('review')&&detail.state==='waiting'&&selected.requester!==index.me"><label>退回原因<input v-model="reason"></label><button :disabled="!reason" @click="act(()=>decide('return'))">退回</button><button v-if="detail.current&&detail.can_confirm!==false" class="primary" @click="act(()=>decide('confirm'))">确认并发送</button></template>
<p v-else-if="detail.state==='waiting'&&detail.current">请另一位管理员打开“运行记录”，查找此单并复核。</p>
<p v-if="detail.retry_node" class="tip">对方确认「{{detail.labels[detail.retry_node]}}」尚未登记。请核对原单，补发前系统会再次查证。
<button v-if="can('review')&&detail.can_confirm!==false&&selected.requester!==index.me" @click="act(()=>decide('retry'))">确认补发一次</button><span v-else>请另一位复核人查证后处理。</span></p>
</template>
</template>
</fieldset>
</section>
</template>
<style scoped>
.quote-summary{flex:1 1 16rem;overflow-wrap:anywhere;line-height:1.65}.quote-summary>div{font-size:14px;color:#475569}
.studio{color:#192c4b;max-width:1180px;margin:auto;overflow-wrap:anywhere;line-height:1.6;padding:12px}
.studio fieldset{min-width:0;margin:0;border:0;padding:0}
.studio :deep(article),.actions{background:white;border:1px solid #dce4f2;border-radius:14px;padding:20px;margin:16px 0}
.studio :deep(.line),ol{display:flex;flex-wrap:wrap;align-items:center;gap:12px;margin:12px 0}
.studio :deep(.line>:first-child){margin-right:auto}
.studio :deep(.grid),.studio :deep(.pair){display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(min(200px,100%),1fr));align-items:start;margin:14px 0}
.studio :deep(.pair){background:#f6f8fd;border-radius:10px;padding:14px}
.studio :deep(label){display:block;min-width:0;font-size:14px;font-weight:500}
.studio :deep(select),.studio :deep(input:not([type=checkbox])),.studio :deep(button){font:inherit;color:inherit;border:1px solid #bdcce1;background:#fff;border-radius:8px;min-height:41px;padding:7px 12px;max-width:100%;box-sizing:border-box}
.studio :deep(select),.studio :deep(input:not([type=checkbox])){display:block;width:100%;margin:4px 0}
.studio :deep(summary),.studio :deep(button){cursor:pointer;color:#2253bc}
.studio :deep(button.primary){color:white;background:#2358db;border-color:#2358db}
.studio :deep(button:disabled){opacity:.55;cursor:not-allowed}
.studio :deep(:focus-visible){outline:3px solid #659af7;outline-offset:2px}
.steps{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-top:14px}.steps span{border-radius:8px;background:#e7f0ff;padding:9px 12px;color:#1c478b}.steps span+span:before{content:'→ ';font-weight:700}
.upload{cursor:pointer;position:relative;overflow:hidden;padding:8px 14px;background:white;border:1px solid #bdcce1;border-radius:8px;color:#2253bc}
.upload:focus-within{outline:3px solid #659af7}.upload input[type=file]{position:absolute;inset:0;opacity:0;cursor:pointer}
.studio :deep(output){color:#126755;font-weight:700}
.studio :deep(button),.studio :deep(select),.studio :deep(input:not([type=checkbox])){min-height:44px}
.expiry-warning{margin:14px 0;padding:14px;color:#783d0c;background:#fff6e9;border-left:3px solid #bb670e;border-radius:8px}
.expiry-warning p{margin:6px 0 10px}
.studio .bad{color:#992023;background:#fff0ed;padding:14px}
ol{list-style:none;padding:0;font-size:14px}li{border-bottom:3px solid #e6eaf2;flex:1;padding:8px}li.here,.tip{background:#eef5ff;color:#184dbb;border-color:#245bea;padding:12px}
.record{padding:10px;border-bottom:1px solid #dfe6ef}
@media(max-width:680px){.studio{padding:4px}.studio :deep(article){padding:12px}.studio :deep(.pair),.studio :deep(.grid){grid-template-columns:minmax(0,1fr)}.actions{position:static;padding:10px;margin-bottom:76px}.actions>*{flex:1 1 auto}ol{gap:3px;font-size:12px}li,li.here{padding:4px}}
</style>
