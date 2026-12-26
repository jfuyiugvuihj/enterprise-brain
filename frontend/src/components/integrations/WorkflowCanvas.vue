<script setup>
import {inject} from 'vue'
const departmentName=inject('integrationDepartmentName',key=>key)
import {computed,ref,onMounted,onUnmounted,watch,nextTick} from 'vue'
import {useRoute} from 'vue-router'
import {UiButton,UiDialog} from '../ui'
import {http} from '../../lib/http'
import {types,templates,template,wire,findRoot,sourceKind,clone} from './graph'
import {branch,httpTypes,insertBusiness,detachBusiness,placements,reposition,fieldName} from './canvasHttp'
import {nodeLabel,connectionIssue,portName,skippedReason,stepIssue,insertionAdvice} from './graph'
import {workflowChanges,describePolicy,linkedCalculations,renameResult} from './workflowChanges'
import WorkflowSteps from './WorkflowSteps.vue'
import NodeInspector from './NodeInspector.vue'
import HttpActionForm from './HttpActionForm.vue'
import RunPreview from './RunPreview.vue'
import BusinessPicker from './BusinessPicker.vue'
import './integration.css'
import './workflow.css'

const props=defineProps({apps:Array,selfService:Boolean})
const route=useRoute()
const emit=defineEmits(['navigate'])
const base='/apps/workflows'
const rows=ref([]),sources=ref([]),pubs=ref([]),users=ref([]),tickets=ref([]),versions=ref([])
const plans=ref([]),business=ref(''),anchor=ref(''),number=ref('')
const orderEntry=ref(null),missingOrder=ref(false)
const ruleText=computed(()=>{
 const condition=currentPlan.value?.condition
 if(!condition?.left)return '满足条件'
 const op={gt:'大于',ge:'不小于',lt:'小于',le:'不大于',eq:'等于',ne:'不等于'}[condition.op]
 return fieldName(condition.left)+op+fieldName(condition.right)
})
const currentPlan=computed(()=>plans.value.find(p=>p.id===g.value?.plan_id&&p.revision===g.value?.plan_revision)?.graph)
const grantedTargets=ref([])
const reviewConnections=computed(()=>{
 const steps=[...(currentPlan.value?.steps||[]),...(alternate.value?.graph.steps||[])]
 const names=steps.map(s=>grantedTargets.value.find(t=>t.id===s.binding_id)?.name||'原连接不可用')
 return [...new Set(names)].join('、')
})
const salesSearch=computed(()=>{
 const op=currentPlan.value?.steps[0]
 const directory=op?.path==='/json/2/sale.order.line/read'?'odoo_order':op?.path==='/api/index.php/orders/{id}'?'doli_order':''
 const target=directory&&grantedTargets.value.find(t=>t.id===op.binding_id&&t.state==='active'&&t.config?.directories?.includes(directory))
 return target?{target,directory}:null
})
function selectOrder(row){
 number.value=row?.ref||''
 trial.value=null
}
const anchors=computed(()=>g.value.nodes.filter(n=>['expense.received','expense.convert','expense.check','ticket.received','knowledge.ask','ledger.read'].includes(n.type)))
const readRows=computed(()=>anchors.value.length>1?placements(g.value,anchors.value):[])
const alternate=computed(()=>plans.value.find(x=>x.id===g.value?.alternate_id&&x.revision===g.value?.alternate_revision))
const named=n=>n.type==='http.alternate'?(alternate.value?.graph.name||'请重新选择业务'):nodeLabel(n,currentPlan.value)
const alternatives=computed(()=>plans.value.filter(x=>x.id!==g.value?.plan_id&&x.graph.department===currentPlan.value?.department&&!x.graph.offset_from&&
 (!g.value.purchase_policy||!x.graph.steps.some(s=>s.write))))
const purchaseAssistants=computed(()=>pubs.value.filter(x=>x.enabled&&x.channel==='service'&&x.department===currentPlan.value?.department))
function outputs(plan){
 return (plan?.steps||[]).filter(s=>!s.write).flatMap(s=>s.outputs.filter(r=>(r.level||1)===1).map(r=>({
   key:s.id+'.'+r.as,label:s.name+' · '+(r.label||fieldName(r.as)),signature:JSON.stringify([r.type||'string',r.unit||'',r.currency||''])
 })))
}
const leftFields=computed(()=>outputs(currentPlan.value))
function rightFields(key){
 const selected=leftFields.value.find(r=>r.key===key)
 return outputs(alternate.value?.graph).filter(r=>r.signature===selected?.signature)
}
const numericSources=computed(()=>{
 const numeric=leftFields.value.filter(x=>['money','number','integer'].includes(JSON.parse(x.signature)[0]))
 if(!g.value.alternate_id)return numeric
 return (g.value.merge_fields||[]).flatMap(m=>{
   const source=numeric.find(x=>x.key===m.primary)
   if(!m.name.trim()||!source||!rightFields(m.primary).some(x=>x.key===m.alternate))return []
   return [{key:m.name.trim(),label:m.name.trim(),signature:source.signature}]
 })
})
function compatibleSources(left){
 const first=numericSources.value.find(x=>x.key===left)
 return numericSources.value.filter(x=>x.signature===first?.signature)
}
function editCalculation(i,part){
 change(()=>Object.assign(g.value.calculations[i],part))
}
function linkField(index,part){
 change(()=>Object.assign(g.value.merge_fields[index],part))
}
function renameField(field,input){
 if(field.name===input.value)return
 try{
   change(()=>{
     const issue=renameResult(g.value,field,input.value)
     if(issue)throw Error(issue)
   })
   error.value=''
 }catch(e){error.value=e.message}
 input.value=field.name
}
const pendingBranch=ref(null)
function requestBranch(event){
 const id=event.target.value
 event.target.value=g.value.alternate_id||''
 if(id===(g.value.alternate_id||''))return
 if(g.value.merge_fields?.length||g.value.calculations?.length){
   pendingBranch.value=id
   return
 }
 chooseOther(id)
}
function chooseOther(id){
 pendingBranch.value=null
 const choice=alternatives.value.find(item=>item.id===id)
 try{change(()=>{branch(edit.value,choice);g.value.merge_fields=[];g.value.calculations=[];selected.value=g.value.nodes.find(n=>n.type==='http.check').id})}
 catch(e){error.value=e.message}
}
function choosePolicy(id){
 change(()=>{
   g.value.schema=2;g.value.purchase_policy=id
   if(!id){delete g.value.policy_until;g.value.reviewer='';g.value.review_policy=[]}
 })
}
function insert(){
 const item=plans.value.find(p=>p.id===business.value)
 if(!item)return
 try{change(()=>{selected.value=insertBusiness(edit.value,item,anchor.value||anchors.value[0]?.id)})}
 catch(e){error.value=e.message}
}
const selected=ref(''),edit=ref(null),query=ref(''),mode=ref(''),message=ref(''),error=ref(''),busy=ref(false),confirm=ref('')
const g=computed(()=>edit.value?.graph)
const root=computed(()=>g.value&&findRoot(g.value))
const kind=computed(()=>root.value?.type.split('.')[0])
const node=computed(()=>g.value?.nodes.find(n=>n.id===selected.value))
const choices=computed(()=>sources.value.filter(x=>sourceKind[x.kind]===kind.value))
const choiceKey=x=>x.kind==='expense'?x.app_id+'/'+x.binding_id:x.binding_id
const source=computed(()=>choices.value.find(x=>x.binding_id===root.value?.binding_id&&(x.kind!=='expense'||x.app_id===g.value.app_id)))
const assistants=computed(()=>pubs.value.filter(p=>p.enabled&&p.channel==='service'&&p.app_id===source.value?.app_id&&p.department===source.value.department))
const standaloneReview=computed(()=>g.value?.nodes.some(n=>n.type==='http.start')&&g.value.nodes.some(n=>n.type==='http.review'))
const reviewers=computed(()=>users.value.filter(u=>['manager','admin'].includes(u.role)&&u.department===(source.value?.department||currentPlan.value?.department)&&(!standaloneReview.value||u.role==='admin')))
const filtered=computed(()=>rows.value.filter(x=>x.graph.name.includes(query.value.trim())))
const lookup=computed(()=>g.value?.nodes.find(n=>n.type==='knowledge.ask'))
const trial=ref(null),ticket=ref(''),amount=ref('16000'),date=ref(new Date().toLocaleDateString('sv-SE')),end=ref(date.value)
const scale=ref(1),past=ref([]),future=ref([]),dirty=ref(false),list=ref(false),conflict=ref(false)
const narrow=window.matchMedia('(max-width: 720px)')
const compact=ref(narrow.matches)
function resize(){compact.value=narrow.matches}
onMounted(()=>narrow.addEventListener('change',resize))
onUnmounted(()=>narrow.removeEventListener('change',resize))
let timer,drag
function trouble(e){
 const d=e.response?.data?.detail
 error.value=typeof d==='string'?d:d?.message||d?.reason||'请检查必填字段和服务状态，刷新核对后再操作。'
 if(d?.node_id)selected.value=d.node_id
 nextTick(()=>document.querySelector('.wf [role=alert]')?.scrollIntoView({block:'nearest'}))
}
async function task(fn){
 if(busy.value)return
 busy.value=true;error.value='';message.value=''
 try{await fn()}catch(e){trouble(e)}finally{busy.value=false}
}
watch(()=>[g.value?.plan_id,g.value?.plan_revision].join(':'),()=>{number.value='';trial.value=null})
const get=async url=>(await http.get(url)).data
async function load(){
 const nextRows=(await get(base)).items
 if(props.selfService){
   const catalog=await get('/apps/http')
   plans.value=catalog.canvas||[]
   grantedTargets.value=catalog.targets||[]
 }
 sources.value=(await get('/apps/connections')).items.filter(x=>x.active_revision===x.revision)
 pubs.value=(await get('/apps/publications')).items
 users.value=(await get('/users')).users
 for(const a of props.apps.filter(x=>x.enabled&&x.allowed_actions.includes('events')&&x.allowed_actions.includes('approval'))){
   const mappings=(await get('/apps/'+a.app_id+'/mappings')).mappings
   sources.value.push(...mappings.filter(m=>m.enabled).map(m=>({...m,app_id:a.app_id,kind:'expense',name:a.app_name+' · '+(m.connection_id==='default'?'市内交通费用表':m.connection_id),binding_id:m.connection_id})))
 }
 rows.value=nextRows
}
function summary(graph){
 const name=sources.value.find(x=>x.binding_id===findRoot(graph)?.binding_id&&(x.kind!=='expense'||x.app_id===graph.app_id))?.name
 const plan=plans.value.find(p=>p.id===graph.plan_id&&p.revision===graph.plan_revision)
 return [name,graph.plan_id&&(plan?.graph.name||'请核对接入版本')].filter(Boolean).join(' → ')||'待配置'
}
const notify=computed(()=>g.value?.nodes.find(x=>x.type==='http.action'))
const operations=ref([]),review=ref(null),confirmed=ref([])
watch(()=>notify.value?.binding_id,async key=>{
 operations.value=[]
 if(!key)return
 try {const data=await get('/apps/connections/'+key+'/operations');if(notify.value?.binding_id===key)operations.value=data.items}
 catch(e){trouble(e)}
})
const targets=computed(()=>sources.value.filter(x=>x.kind==='http'&&x.department===source.value?.department))
function notification(id){
 const write=g.value.nodes.find(x=>x.type==='ticket.internal_note')
 if(notify.value){
   delete edit.value.layout[notify.value.id]
   g.value.edges=g.value.edges.filter(e=>!e.includes(notify.value.id))
   g.value.nodes=g.value.nodes.filter(n=>n.type!=='http.action')
 }
 if(id&&write){
  g.value.nodes.push({id:'office',type:'http.action',binding_id:id,action:'',fields:{}})
  edit.value.layout.office={x:at(write.id).x,y:Math.min(4900,at(write.id).y+110)}
  g.value.edges.push([write.id,'verified','office'])
  selected.value='office'
 }
}
const compare=(from,to)=>workflowChanges(from,to,props.apps,plans.value)
const restoring=ref()
const shownPath=computed(()=>trial.value?.path?.reason)
const trace=computed(()=>Object.fromEntries((trial.value?.path?.steps||[]).map(x=>[x.id,x])))
function showPath(){
 requestAnimationFrame(()=>document.querySelector('.wf .steps')?.scrollIntoView({block:'start'}))
}
function restoreDraft(){
 const r=restoring.value
 change(()=>{
   edit.value.graph=clone(r.graph)
   edit.value.graph.schema=2
   edit.value.graph.review_policy ||= []
   edit.value.layout=Object.fromEntries(r.graph.nodes.map((n,i)=>[n.id,edit.value.layout[n.id]||{x:30,y:25+i*105}]))
   selected.value=r.graph.nodes[0]?.id||''
   versions.value=[]
 })
 confirm.value=''
 message.value='第 '+r.version+' 版已取回为草稿。请重新核对授权和试运行。'
}
const captions={source_revision:'来源操作版本',calculations:"计算结果",merge_fields:"汇合字段",policy_until:'制度有效至',operation:'业务操作',version:'锁定版本',mapping:'发送字段',binding_id:'连接与目标',publication:'知识助手',group:'工单组',fields:'发送字段',action:'接口操作',role:'复核岗位',input:'判断依据',question:'读取字段',ticket_from:'原单来源',suggestion_from:'建议来源',approval_from:'复核来源',operator:'判断方式',currency:'币种',unit:'单位',review_policy:'金额复核规则'}
function reviewValue(key,value){
 if(key==='calculations')return value.map(x=>x.name+' = '+fieldName(x.left)+' '+({subtract:'减去',add:'加上',min:'取较小值',max:'取较大值'})[x.operation]+' '+fieldName(x.right)).join('，')||'无'
 if(key==='merge_fields')return value.map(x=>x.name+' ← '+fieldName(x.primary)+' 或 '+fieldName(x.alternate)).join('，')||'无' 
 if(key==='review_policy')return describePolicy(value)
 if(key==='unit')return value==='fen'?'分':'元'
 if(key==='currency'&&value==='CNY')return '人民币'
 if(key==='mapping')return value.map(fieldName).join('、')
 if(key==='input'||key==='question')return fieldName(value.field)
 if(key==='operator'&&value==='is_true')return '满足条件时继续'
 if(key==='binding_id')return sources.value.find(x=>x.binding_id===value)?.name||'连接已停用'
 if(key==='publication')return pubs.value.find(x=>x.id===value)?.title||'已发布服务助手'
 if(key==='action')return operations.value.find(x=>x.id===value)?.label||'接口操作已变更'
 if(key==='fields'&&value&&typeof value==='object')return Object.entries(value).map(([name,ref])=>name+' ← '+(ref.endsWith('.number')?'原工单号':ref.endsWith('.status')?'已确认的写入状态':'步骤结果')).join('，')
 if(key==='ticket_from')return '已选工单'
 if(key==='suggestion_from')return '已发布制度助手的答复'
 if(key==='approval_from')return '指定复核人的批准'
 if(key==='group')return '获授权的工单组'
 if(key==='role')return value==='finance_reviewer'?'财务复核岗位':value
 return typeof value==='object'?JSON.stringify(value):value
}
function selectOperation(id){
 const op=operations.value.find(o=>o.id===id)
 const write=g.value.nodes.find(n=>n.type==='ticket.internal_note')
 if(!notify.value||!write)return
 change(()=>{
  notify.value.action=id
  notify.value.fields=Object.fromEntries(Object.entries(op?.fields||{}).map(([k,v])=>[k,v==='number'?root.value.id+'.number':write.id+'.status']))
 })
}
async function preparePublish(){
 await task(async()=>{
  await save()
  review.value=(await http.post(base+'/'+edit.value.id+'/review',{draft_revision:edit.value.draft_revision})).data
  confirmed.value=[]
  confirm.value='publish'
 })
}
function configure(id){
 if(notify.value)notification('')
 if(g.value.review_policy?.length)g.value.review_policy=[]
 const x=choices.value.find(x=>choiceKey(x)===id)
 wire(g.value,x,pubs.value.find(p=>p.enabled&&p.app_id===x?.app_id&&p.channel==='service'&&p.department===x.department)?.id,
   '')
}
watch(()=>root.value?.binding_id,async key=>{
 tickets.value=[];ticket.value=''
 if(kind.value!=='ticket'||!key)return
 try{
   const data=await get('/apps/connections/'+key+'/resources')
   if(root.value?.binding_id===key)tickets.value=data.items
 }catch(e){trouble(e)}
})
watch([ticket,date,end,amount,number],()=>trial.value=null)
watch(number,()=>{if(missingOrder.value){missingOrder.value=false;error.value=''}})
const upgradeVisible=ref(false)
const legacy=computed(()=>!!edit.value?.id&&(g.value?.schema??1)===1)
function upgrade(){
 if(!legacy.value)return
 const upgraded=clone(edit.value)
 upgraded.id=null;upgraded.active=null;upgraded.draft_revision=0
 upgraded.graph.schema=2;upgraded.graph.name=upgraded.graph.name.slice(0,43)+' · 新版'
 open(upgraded);changed();task(save)
}
function open(r){
 missingOrder.value=false
 pendingBranch.value=null
 upgradeVisible.value=false
 number.value=business.value=anchor.value=''
 clearTimeout(timer);edit.value=clone(r);if(r.id&&(r.graph.schema??1)===1)list.value=true;edit.value.graph.review_policy ||= [];selected.value=g.value.nodes[0]?.id||''
 versions.value=[];mode.value='';trial.value=null;past.value=[];future.value=[]
 conflict.value=dirty.value=false;message.value=error.value=''
}
function create(k,id){
 open(template(k));configure(id||(choices.value.length===1?choiceKey(choices.value[0]):''));changed()
}
function addReviewRule(){change(()=>{g.value.review_policy ||= [];g.value.review_policy.push({up_to:null,reviewer:''})})}
function setReviewRule(index,key,value){change(()=>{g.value.review_policy[index][key]=key==='up_to'?(value===''?null:Number(value)):value})}
function removeReviewRule(index){change(()=>g.value.review_policy.splice(index,1))}
onMounted(()=>task(async()=>{
 await load()
 const x=sources.value.find(x=>x.binding_id===route.query.binding)
 if(x)create(sourceKind[x.kind],choiceKey(x))
 else if(route.query.new)mode.value='new'
}))
onUnmounted(()=>clearTimeout(timer))
function changed(){
 pendingBranch.value=null
 trial.value=null;dirty.value=true;clearTimeout(timer);message.value='尚未保存'
 timer=setTimeout(()=>{if(dirty.value&&!conflict.value&&!busy.value&&g.value?.name.trim())task(save)},1200)
}
function snapshot(){return clone({graph:g.value,layout:edit.value.layout})}
function change(fn){
 if(legacy.value){error.value='旧版只读，请先确认差异并另存新版。';return}
 const before=snapshot()
 try{fn()}catch(e){Object.assign(edit.value,before);throw e}
 past.value.push(before);if(past.value.length>40)past.value.shift()
 future.value=[];changed()
}
function shiftStep(id,direction){
 const neighbors=g.value.nodes
 const i=neighbors.findIndex(n=>n.id===id)
 const next=neighbors[i+direction]
 const row=readRows.value.findIndex(r=>r.node.id===id)
 if(!next||row<0||!anchors.value.includes(next)){
   error.value='这一步的先后顺序由字段来源和复核要求决定。查询必须在判断之前，写入必须在复核之后。原流程已保留。'
   return
 }
 const anchor=direction>0?next:anchors.value[anchors.value.indexOf(next)-1]
 if(!anchor||!readRows.value[row].options.includes(anchor)){
  error.value='上游数据还没有取得。保留原顺序，请先完成前面的查询。';return
 }
 error.value=''
 const op=currentPlan.value?.steps.find(s=>s.id===neighbors[i].operation)
 change(()=>reposition(edit.value,readRows.value,row,anchor.id))
 message.value='已移动到“'+named(anchor)+'”后。请核对'+(op?.outputs.map(f=>f.label||fieldName(f.as)).join('、')||'下游字段')+'，可撤销。'
}
function insertStep(id,type){
 const graph=g.value,from=graph.nodes.find(n=>n.id===id)
 const edge=graph.edges.find(e=>e[0]===id&&e[1]==='next')
 if(from&&insertionAdvice(graph,from).reason){error.value=insertionAdvice(graph,from).reason;return}
 if(!from||!types[from.type].includes('next')||httpTypes[from.type]||graph.plan_id||
    graph.nodes.some(n=>n.type===type)||edge&&!types[type].includes('next')){
   error.value='这里不能直接插入。请在普通查询后添加单出口步骤，分支请在步骤库中连线。';return
 }
 const candidate='n'+Date.now(),pos=graph.nodes.indexOf(from)+1
 const copy=clone(graph)
 copy.nodes.splice(pos,0,{id:candidate,type})
 copy.edges=copy.edges.filter(e=>e[0]!==id||e[1]!=='next')
 const issue=connectionIssue(copy,id,'next',candidate)||(edge&&connectionIssue(copy,candidate,'next',edge[2]))
 if(issue){error.value=issue;return}
 change(()=>{
   if(edge)copy.edges.push([candidate,'next',edge[2]])
   copy.edges.push([id,'next',candidate]);edit.value.graph=copy
   for(const [j,n] of copy.nodes.entries())edit.value.layout[n.id]={x:24,y:24+j*104}
   wire(copy,source.value||(choices.value.length===1?choices.value[0]:null),lookup.value?.publication,copy.reviewer)
   selected.value=candidate
 })
 error.value='';message.value='已插入'+types[type][0]+'。请核对来源、字段和下一步。'
}
function undo(a,b){if(a.length){b.push(snapshot());Object.assign(edit.value,a.pop());changed()}}
function add(type,x=30,y=g.value.nodes.length*105+25){
 if(g.value.nodes.some(n=>n.type===type)){error.value='已添加该步骤，请直接选择。';return}
 change(()=>{
   const id='n'+Date.now()
   g.value.nodes.push({id,type});edit.value.layout[id]={x,y};selected.value=id
   wire(g.value,source.value||(choices.value.length===1?choices.value[0]:null),lookup.value?.publication,g.value.reviewer)
 })
}
function remove(id){
 change(()=>{
  g.value.nodes=g.value.nodes.filter(n=>n.id!==id)
  g.value.edges=g.value.edges.filter(e=>e[0]!==id&&e[2]!==id)
  delete edit.value.layout[id];selected.value=''
 })
}
function connect(id,port,to){
 if(g.value.alternate_id){error.value='请在“安排后续步骤”调整另一条业务。';return}
 const issue=connectionIssue(g.value,id,port,to)
 if(issue){error.value=issue;selected.value=id;return}
 error.value=''
 change(()=>{
  g.value.edges=g.value.edges.filter(e=>e[0]!==id||e[1]!==port)
  if(to)g.value.edges.push([id,port,to])
 })
}
const at=id=>edit.value.layout[id]||{x:30,y:25}
const size=computed(()=>({width:Math.max(485,...Object.values(edit.value.layout).map(p=>p.x+320)),
 height:Math.max(460,...Object.values(edit.value.layout).map(p=>p.y+105))}))
const connectors=computed(()=>g.value.edges.map(([from,p,to])=>{
 const a=at(from),b=at(to),second=['no','rejected'].includes(p)
 const x=a.x+(second?120:70),y=a.y+64,X=b.x+85,Y=b.y
 const active=trace.value[from]?.port===p
 const bypass=second&&Math.abs(b.x-a.x)<175&&Y-y>80
 const lane=Math.max(a.x,b.x)+(p==='no'?290:221)
 const join=g.value.nodes.find(n=>n.id===from)?.type==='http.alternate'&&a.x>b.x+175
 const reject=bypass&&p==='rejected'&&g.value.alternate_id&&Math.min(a.x,b.x)>=16
 const d=join?`M${x} ${y} V${Y+32} H${b.x+170}`:
   reject?`M${x} ${y} v20 H${Math.min(a.x,b.x)-14} V${Y+32} H${b.x}`:
   bypass?`M${x} ${y} v16 H${lane} V${Y+(p==='no'?42:20)} H${b.x+170}`:
   `M${x} ${y} C${x} ${y+24} ${X} ${Y-24} ${X} ${Y}`
 return {key:[from,p,to].join('-'),d,active,second,label:second?portName(g.value.nodes.find(n=>n.id===from),p):'',
   x:reject?a.x+56:bypass?lane-6:(x+X)/2+30,y:y+12}
}).sort((a,b)=>Number(a.active)-Number(b.active)))
function drop(e){
 if(!drag)return
 const rect=e.currentTarget.getBoundingClientRect(),fix=v=>Math.min(4800,Math.max(0,Math.round(v)))
 const x=fix((e.clientX-rect.left)/scale.value-80),y=fix((e.clientY-rect.top)/scale.value-26)
 if(drag.type)add(drag.type,x,y)
 else if(drag.id)change(()=>edit.value.layout[drag.id]={x,y})
 drag=null
}
async function save(){
 clearTimeout(timer)
 const r=edit.value
 if(!dirty.value&&r.id)return
 const body={draft_revision:r.draft_revision,...snapshot()}
 try{
  const {data}=r.id?await http.put(base+'/'+r.id+'/draft',body):await http.post(base,body)
  r.id=data.id;r.draft_revision=data.draft_revision
  if(JSON.stringify({graph:body.graph,layout:body.layout})!==JSON.stringify(snapshot())){changed();return}
  dirty.value=false;message.value='已保存草稿 · 第 '+r.draft_revision+' 版'
 }catch(e){conflict.value=e.response?.status===409;throw e}
}
function sample(){
 if(!source.value?.mapping)throw Error('请先选择已授权的费用来源。')
 const m=source.value.mapping
 const sample={[m.type_field]:m.city_code,[m.date_field]:m.date_format==='YYYYMMDD'?date.value.replaceAll('-',''):date.value,[m.amount_field]:amount.value}
 if(m.currency_field)sample[m.currency_field]='CNY'
 return {sample}
}
function input(){
 if(kind.value==='ticket')return {ticket_id:ticket.value||null}
 const extra=g.value.plan_id?{number:number.value.trim()}:{}
 if(kind.value==='ledger')return {...extra,start:date.value,end:end.value}
 if(kind.value==='expense')return {...extra,...sample()}
 if(kind.value==='http')return extra
 return {}
}
function action(op){
 task(async()=>{
  confirm.value=''
  missingOrder.value=false
  if(['run','preview'].includes(op)&&g.value.plan_id&&kind.value!=='ticket'&&!number.value.trim()){
   selected.value=root.value?.id||''
   error.value=salesSearch.value?'请按销售单号查找并选择一张原单。':'请先填写业务单号，再核对这张单。'
   missingOrder.value=true
   requestAnimationFrame(()=>orderEntry.value?.querySelector('input')?.focus())
   return
  }
  if(['run','preview'].includes(op)&&kind.value==='expense'&&!source.value?.mapping){
   error.value='请先选择已授权的费用来源。'
   return
  }
  if(op==='copy'){edit.value.id=null;edit.value.draft_revision=0;edit.value.active=null;conflict.value=false;trial.value=null;dirty.value=true}
  if(op!=='discard')await save()
  const r=edit.value
  if(op==='back'||op==='discard'){clearTimeout(timer);edit.value=null;await load();return}
  const url=base+'/'+r.id+'/'
  if(op==='history'){versions.value=(await get(url+'versions')).items;return}
  if(op==='copy'||op==='save')return
  const rev={draft_revision:r.draft_revision}
  const body=op==='publish'?{...rev,trial_id:trial.value.trial_id,confirmed:confirmed.value}:op==='run'?{version:r.active,...input()}:op==='pause'?{version:r.active}:op==='preview'?{...rev,...input()}:rev
  const {data}=await http.post(url+op,body,{timeout:180000})
  if(op==='preview'){trial.value=data;nextTick(()=>document.querySelector('.wf .preview')?.scrollIntoView({block:'center',behavior:'instant'}))}
  if(op==='publish'){r.active=data.version;trial.value=null;message.value='已发布第 '+r.active+' 版'}
  if(op==='validate')message.value='校验通过 · '+data.department
  if(op==='pause'){r.active=null;message.value='已暂停，后续动作已停止'}
  if(op==='run')emit('navigate','运行记录',{run:data.id})
 })
}
</script>
<template>
<section class="work wf">
 <p v-if="error" role="alert">{{error}}</p>
 <p role="status" v-if="busy||message">{{busy?'正在处理，请稍候…':message}}</p>
 <fieldset v-if="!edit" class="box" :disabled="busy">
  <div class="bar"><h2>工作流</h2><UiButton v-if="selfService" @click="emit('navigate','添加应用')">跨系统查询与写入</UiButton><UiButton v-if="selfService" @click="emit('navigate','添加应用',{compose:'1'})">按步骤组合不同软件</UiButton><UiButton variant="primary" @click="mode=mode?'':'new'">{{mode?'收起模板':'新建工作流'}}</UiButton></div>
  <div v-if="mode" class="templates">
   <button v-for="(info,k) in templates" :key="k" @click="create(k)">{{info[0]}}</button>
  </div>
  <input v-model="query" type="search" placeholder="搜索工作流">
  <p v-if="!filtered.length&&!busy">没有匹配的工作流，可从模板或空白开始。</p>
  <article class="bar" v-for="r in filtered" :key="r.id">
    <div><b>{{r.graph.name}}</b><p v-if="r.issue" role="alert">{{r.issue}}</p><p>{{summary(r.graph)}} · {{r.active?'第 '+r.active+' 版运行中':'未启用'}} · 草稿 {{r.draft_revision}}</p></div>
    <UiButton @click="open(r)">打开</UiButton>
  </article>
 </fieldset>
 <fieldset v-else class="box" :disabled="busy">
  <div class="bar">
   <UiButton @click="action('back')">返回列表</UiButton>
   <input :disabled="legacy" aria-label="流程名称" maxlength="48" :value="g.name" @input="change(()=>g.name=$event.target.value)">
   <template v-if="!legacy"><UiButton @click="action('save')">保存草稿</UiButton><UiButton @click="action('copy')">另存</UiButton></template>
   <UiButton v-if="conflict" @click="action('discard')">放弃更改</UiButton>
   <UiButton v-if="edit.id" @click="action('history')">历史版本</UiButton>
  </div>
  <article v-if="legacy">
    <b>旧版流程 · 只读</b><p>可查看步骤、历史和原单。需要编辑时另存，原流程继续按原版本运行。</p>
    <button v-if="!upgradeVisible" @click="upgradeVisible=true">查看升级差异</button>
    <template v-else>
      <p>保留 {{g.nodes.length}} 个步骤、{{g.edges.length}} 条连线和复核人。新版使用独立草稿，不复制原单或启用状态。发布前将重新核对授权和试运行。</p>
      <button @click="upgradeVisible=false">取消</button><button @click="upgrade">确认并另存新版</button>
    </template>
  </article>
  <details v-for="r in versions" :key="r.version">
   <summary>第 {{r.version}} 版 · {{new Date(r.created_at).toLocaleString('zh-CN')}} · {{r.actor}}</summary>
   <p>{{r.graph.name}} · {{r.graph.nodes.length}} 个步骤 · {{describePolicy(r.graph.review_policy,r.graph.reviewer)}}</p>
   <b>取回后，当前草稿会有哪些变化</b>
   <ul v-if="compare(g,r.graph).length"><li v-for="(line,i) in compare(g,r.graph)" :key="i">{{line}}</li></ul>
   <p v-else>与当前草稿的业务设置相同。</p>
   <UiButton v-if="!legacy" @click="restoring=r;confirm='restore'">取回为草稿</UiButton>
  </details>
  <fieldset :disabled="legacy" style="border:0;padding:0;min-width:0;margin:0">
  <div class="config">
   <label v-if="root&&kind!=='http'">业务来源<select :value="source?choiceKey(source):''" @change="change(()=>configure($event.target.value))">
    <option value="">请选择</option><option v-for="x in choices" :key="choiceKey(x)" :value="choiceKey(x)">{{x.name}} · {{departmentName(x.department)}}</option>
   </select></label>
   <label v-if="kind&&!['ledger','http'].includes(kind)">触发方式<select :value="g.trigger||'manual'" @change="change(()=>g.trigger=$event.target.value)">
     <option value="manual">手动运行</option>
     <option v-if="kind==='ticket'" value="incoming">客户新来信（每 30 秒检查）</option>
     <option v-if="kind==='directory'" value="schedule">每 5 分钟同步</option>
     <option v-if="kind==='expense'" value="event">签名费用事件</option>
   </select></label>
   <HttpActionForm v-if="!g.plan_id&&kind==='ticket'&&g.nodes.some(n=>n.type==='ticket.internal_note')" :targets="targets" :value="notify?.binding_id" :action="notify?.action" :operations="operations" @select="id=>change(()=>notification(id))" @operation="selectOperation"/>
   <label v-if="lookup">制度助手<select :value="lookup.publication" @change="change(()=>lookup.publication=$event.target.value)">
    <option value="">请选择</option><option v-for="x in assistants" :key="x.id" :value="x.id">{{x.title}}</option></select></label>
   <label v-if="g.nodes.some(n=>n.type==='human.review')||standaloneReview">{{g.review_policy?.length?'超过最高金额时由谁复核':'指定复核人'}}<select :value="g.reviewer" @change="change(()=>g.reviewer=$event.target.value)">
    <option value="">{{standaloneReview&&!g.purchase_policy?'另一位有复核权的管理员':'请选择'}}</option><option v-for="u in reviewers" :key="u.username">{{u.username}}</option></select></label>
   <small v-if="standaloneReview&&!g.purchase_policy">可指定同部门有复核权限的采购主管。需要写入时交给此人，发起人不能复核自己的单据。</small>
   <div v-if="(kind==='expense'&&g.nodes.some(n=>n.type==='human.review'))||g.purchase_policy" class="review-policy" aria-label="费用金额复核规则">
    <div class="policy-head"><b>{{g.purchase_policy?'采购金额复核规则':'费用金额复核规则'}}</b><small>{{g.purchase_policy?'按人民币未税总额分派。缺制度、过期或混合币种转人工核对，不自动发送。':'仅在需要复核时按人民币金额分派。原单用分时，系统自动换算成元。'}}</small><button type="button" :disabled="g.review_policy.length>=8" @click="addReviewRule">添加金额档</button></div>
    <div v-for="(rule,i) in g.review_policy" :key="i" class="policy-row">
     <label>{{i?"超过 "+(g.review_policy[i-1].up_to??"上一档")+" 元，":""}}不超过（元）<input type="number" min="0.01" step="0.01" :value="rule.up_to" @input="setReviewRule(i,'up_to',$event.target.value)"></label>
     <label>由谁复核<select :value="rule.reviewer" @change="setReviewRule(i,'reviewer',$event.target.value)"><option value="">请选择</option><option v-for="u in reviewers" :key="u.username" :value="u.username">{{u.username}}</option></select></label>
     <button type="button" @click="removeReviewRule(i)">删除</button>
    </div>
    <small v-if="!g.review_policy.length">所有需要复核的单据都交给指定复核人。</small>
   </div>
  </div>
  <div v-if="selfService&&(!g.nodes.length||anchors.length||g.plan_id)" class="config">
   <template v-if="!g.plan_id">
    <label>接入已发布业务<select v-model="business"><option value="">选择跨系统业务</option>
     <option v-for="p in plans.filter(x=>!source||x.graph.department===source.department)" :key="p.id" :value="p.id">{{p.graph.name}} · 第 {{p.revision}} 版 · {{departmentName(p.graph.department)}}</option>
    </select></label>
    <label v-if="anchors.length">在哪一步后查询<select v-model="anchor"><option value="">默认跟随单据来源</option><option v-for="n in anchors" :key="n.id" :value="n.id">{{named(n)}}</option></select></label>
    <UiButton :disabled="!business" @click="insert">插入查询与复核步骤</UiButton>
    <small v-if="!plans.length">请先在“添加应用”中发布手动业务。</small>
   </template>
   <template v-else>
    <strong>{{currentPlan?.name||'原业务已暂停或更新，请重新选择'}} · 第 {{g.plan_revision}} 版</strong>
    <span>先查询，复核通过后才向接收方写入。修改接口请返回“添加应用”。</span>
    <label v-for="(row,i) in readRows" :key="row.node.id">{{named(row.node)}} · 在哪一步后查询
     <select :value="row.anchor.id" @change="change(()=>reposition(edit,readRows,i,$event.target.value))">
      <option v-for="opt in row.options" :key="opt.id" :value="opt.id">{{named(opt)}}</option>
     </select>
    </label>
    <UiButton @click="change(()=>{selected=detachBusiness(edit);business='';anchor=''})">移除接入步骤</UiButton>
   </template>
  </div>
  <section v-if="kind==='http'&&g.nodes.some(n=>n.type==='http.check')" class="review-policy">
   <b>安排后续步骤</b>
   <p>当{{ruleText}}时，交给{{g.purchase_policy?'按金额指定的复核人':g.reviewer||'另一位管理员'}}核对，确认后才写入。退回则结束。</p>
   <div class="config">
    <label>不满足条件时
     <select :value="g.alternate_id||''" @change="requestBranch">
      <option value="">直接结束，不发送</option>
      <option v-if="g.alternate_id&&!alternate" :value="g.alternate_id" disabled>原版本已变更，请重选</option>
      <option v-for="p in alternatives" :key="p.id" :value="p.id">{{p.graph.name}} · 第 {{p.revision}} 版</option>
     </select>
    </label>
    <label v-if="currentPlan?.whole_order">采购复核依据
     <select :value="g.purchase_policy||''" @change="choosePolicy($event.target.value)">
      <option value="">按原业务人工复核</option>
      <option v-for="p in purchaseAssistants" :key="p.id" :value="p.id">{{p.title}}</option>
     </select>
    </label>
    <label v-if="g.purchase_policy">制度有效至<input type="date" :value="g.policy_until||''" @change="change(()=>g.policy_until=$event.target.value||null)"></label>
   </div>
   <div v-if="pendingBranch!==null" class="policy-head" role="alert">
    <p>切换分支会移除 {{g.merge_fields?.length||0}} 项汇合字段和 {{g.calculations?.length||0}} 项计算。确认后可用“撤销”恢复。</p>
    <button type="button" @click="pendingBranch=null">取消切换</button>
    <button type="button" @click="chooseOther(pendingBranch)">确认切换分支</button>
   </div>
   <p v-if="alternate">只用原单号办理“{{alternate.graph.name}}”，{{alternate.graph.steps.some(s=>s.write)?'写入前须另行复核':'只读查询'}}。两条路只走一条，结束时汇合。</p>
   <section v-if="alternate" class="calculation shared-results" aria-label="两条路径的共同结果">
    <h3>汇合后显示什么？</h3>
    <p>只显示本次经过的那条路的值。只可选择两边类型、单位和币种相同的普通字段。</p>
    <div class="config" v-for="(field,i) in g.merge_fields" :key="i">
     <label>结果名称<input maxlength="48" :value="field.name" @change="renameField(field,$event.target)"></label>
     <label>满足条件时<select :value="field.primary" @change="linkField(i,{primary:$event.target.value,alternate:''})"><option value="">选择主业务结果</option><option v-for="r in leftFields" :key="r.key" :value="r.key">{{r.label}}</option></select></label>
     <label>另一条路径<select :value="field.alternate" @change="linkField(i,{alternate:$event.target.value})"><option value="">选择对应结果</option><option v-for="r in rightFields(field.primary)" :key="r.key" :value="r.key">{{r.label}}</option></select></label>
     <p v-if="field.primary&&!rightFields(field.primary).length" role="alert">另一条路没有相同类型和单位的字段，请换一个结果。</p>
     <small v-if="linkedCalculations(g,field).length">“{{linkedCalculations(g,field).map(r=>r.name||'未命名计算').join('、')}}”正在使用这项结果。改名会同步更新计算。移除前请先更换计算用到的数值。</small>
     <button :disabled="!!linkedCalculations(g,field).length" @click="change(()=>g.merge_fields.splice(i,1))">移除这一项</button>
    </div>
    <button :disabled="(g.merge_fields||[]).length>=8" @click="change(()=>{g.merge_fields ||= [];g.merge_fields.push({name:'',primary:'',alternate:''})})">添加汇合字段</button>
   </section>
   <small v-else-if="!alternatives.length">可从“添加应用”发布同部门的手动业务，再回来选择。</small>
  </section>
  <section v-if="kind==='http'&&currentPlan" class="review-policy calculation" aria-label="计算业务结果">
   <h3>{{g.alternate_id?'用汇合结果计算':'用查询结果计算'}}</h3>
   <small>计算结果会显示在试运行和复核单上，不会更改发送字段。{{g.alternate_id?'只可使用两条路径都有的数值。':''}}</small>
   <p v-if="!numericSources.length">{{g.alternate_id?'请先在上方配对两条路径的数值字段。':'此业务没有可用的普通数值，请在查询步骤中核对返回字段。'}}</p>
   <div class="config" v-for="(rule,i) in g.calculations" :key="i">
    <label>计算结果名称<input maxlength="48" :value="rule.name" placeholder="例如：库存差额" @input="editCalculation(i,{name:$event.target.value})"></label>
    <label>第一个数<select :value="rule.left" @change="editCalculation(i,{left:$event.target.value,right:''})"><option value="">选择数值</option><option v-for="x in numericSources" :key="x.key" :value="x.key">{{x.label}}</option></select></label>
    <label>计算方式<select :value="rule.operation" @change="editCalculation(i,{operation:$event.target.value})"><option value="subtract">减去</option><option value="add">加上</option><option value="min">取较小值</option><option value="max">取较大值</option></select></label>
    <label>第二个数<select :value="rule.right" @change="editCalculation(i,{right:$event.target.value})"><option value="">选择同类型、同单位的数值</option><option v-for="x in compatibleSources(rule.left)" :key="x.key" :value="x.key">{{x.label}}</option></select></label>
    <p v-if="rule.left&&!compatibleSources(rule.left).some(x=>x.key===rule.right)" role="status">请重新选择两个来源，核对单位和币种。</p>
    <button @click="change(()=>g.calculations.splice(i,1))">删除计算</button>
   </div>
   <button :disabled="!numericSources.length||(g.calculations||[]).length>=8" @click="change(()=>{g.calculations ||= [];g.calculations.push({name:'',left:'',operation:'subtract',right:''})})">添加计算</button>
  </section>
  <div class="bar tools">
   <button :disabled="!past.length" @click="undo(past,future)">撤销</button><button :disabled="!future.length" @click="undo(future,past)">重做</button>
   <template v-if="!compact">
   <button @click="list=!list">{{list?'切换画布':'步骤列表'}}</button>
   <button @click="scale=Math.max(.5,scale-.1)">缩小</button>{{Math.round(scale*100)}}%<button @click="scale=Math.min(1.6,scale+.1)">放大</button>
   </template>
  </div>
  <p v-if="shownPath" class="route-note">{{shownPath}}高亮标出本次经过的步骤，未执行写入。</p>
  <p v-if="node&&stepIssue(g,node)&&!legacy" role="status">{{named(node)}} · {{stepIssue(g,node)}}</p>
  <p v-else-if="node&&trial&&!trace[node.id]" role="status">{{named(node)}} · {{skippedReason(g,trace,node.id)}}</p>
  <div class="designer">
   <aside><h3>步骤库</h3><div class="library">
    <button v-for="(info,type) in types" :key="type" v-show="type!=='http.action'&&!httpTypes[type]" draggable="true" @dragstart="drag={type}" @dragend="drag=null" @click="add(type)">＋ {{info[0]}}</button>
   </div></aside>
   <div class="stage" :class="{linear:list}">
    <div class="canvas" :style="{width:size.width+'px',height:size.height+'px',transform:'scale('+scale+')'}" @dragover.prevent @drop.prevent="drop">
     <svg :width="size.width" :height="size.height"><defs><marker id="tip" markerWidth="7" markerHeight="7" refX="6" refY="3" orient="auto"><path d="M0 0 L6 3 L0 6" fill="context-stroke"/></marker></defs>
      <g v-for="edge in connectors" :key="edge.key">
       <path :d="edge.d" fill="none" :stroke="edge.active?'#16856b':edge.second?'#ce913e':'#7797ce'" :stroke-width="edge.active?3:2" marker-end="url(#tip)"/>
       <text v-if="edge.label" :x="edge.x" :y="edge.y" text-anchor="end" font-size="12" :fill="edge.active?'#126551':'#93560a'">{{edge.label}}</text>
      </g>
     </svg>
     <button v-for="n in g.nodes" :key="n.id" class="node" :class="{chosen:selected===n.id,visited:trace[n.id],skipped:trial&&!trace[n.id]}" draggable="true"
       :style="{left:at(n.id).x+'px',top:at(n.id).y+'px'}" @dragstart="drag={id:n.id}" @dragend="drag=null"
       @click="selected=n.id" @dragover.prevent @drop.stop.prevent="drag?.port&&connect(drag.src,drag.port,n.id)">
       <strong>{{named(n)}}</strong>
       <small v-if="trial">{{trace[n.id]?.status||'本次未经过'}}</small>
       <small v-else>{{httpTypes[n.type]?types[n.type][0]:n.type==='human.review'?(g.review_policy?.length?'按报销金额分派':g.reviewer):n.type==='condition'?'按条件分支':n.type==='manual.stop'?'不写入':n.type==='knowledge.ask'?'仅已发布版本':source?.name||'待选择'}}</small>
       <span v-for="(p,i) in n.type==='ticket.internal_note'&&notify?['verified']:types[n.type].slice(1)" :key="p" draggable="true" :style="{left:(i?110:60)+'px'}" @dragstart.stop="drag={src:n.id,port:p}" :title="'拖动连线 · '+portName(n,p)"></span>
     </button>
    </div>
    <WorkflowSteps :locked="legacy" @shift="shiftStep" @insert="insertStep" :trace="trace" :plan="currentPlan" :graph="g" :selected="selected" @select="selected=$event"/>
   </div>
   <NodeInspector :plan="currentPlan" :graph="g" :node="node" @remove="remove" @connect="connect"/>
  </div>
  <div class="config" ref="orderEntry">
   <BusinessPicker v-if="salesSearch&&kind!=='ticket'" :key="g.plan_id+':'+g.plan_revision" :target="salesSearch.target" :operation="salesSearch.directory" title="按销售单号查找" @choose="selectOrder"/>
   <label v-else-if="g.plan_id&&kind!=='ticket'">业务单号<input v-model="number" maxlength="128" placeholder="输入本次核对的单号" :aria-invalid="missingOrder" :aria-describedby="missingOrder?'missing-order':undefined"></label>
   <small v-if="missingOrder" id="missing-order">{{error}}</small>
   <label v-if="kind==='ticket'">客户工单<select v-model="ticket"><option value="">按单号选择</option><option v-for="x in tickets" :key="x.id" :value="x.id">{{x.number}}</option></select></label>
   <label v-if="['ledger','expense'].includes(kind)">开始日期<input type="date" v-model="date"></label>
   <label v-if="kind==='ledger'">结束日期<input type="date" v-model="end"></label>
   <label v-if="kind==='expense'">金额（{{source?.mapping?.unit==='fen'?'分':'元'}}）<input v-model="amount"></label>
  </div>
  </fieldset>
  <RunPreview :trial="trial"/>
  <button v-if="trial?.path" @click="list=!compact;showPath()">查看本次经过的步骤</button>
  <div class="bar tools"><UiButton @click="action('validate')">校验</UiButton><UiButton @click="action('preview')">试运行</UiButton>
   <UiButton variant="primary" :disabled="legacy||!trial||dirty" @click="preparePublish">发布</UiButton>
   <template v-if="edit.active"><UiButton @click="confirm='run'">运行第 {{edit.active}} 版</UiButton><UiButton @click="confirm='pause'">暂停</UiButton></template>
  </div>
 </fieldset>
 <UiDialog v-if="confirm" :model-value="true" title="确认操作" @close="confirm=''">
   <div v-if="confirm==='restore'">
    <h3>取回第 {{restoring.version}} 版为草稿</h3>
    <p>将替换当前草稿，已启用的版本不变。需要重新核对权限、试运行并确认发布。</p>
    <ul><li v-for="(line,i) in compare(g,restoring.graph)" :key="i">{{line}}</li></ul>
   </div>
   <div v-if="confirm==='publish'&&review" class="review-list">
    <p>线上版 {{review.active||'无'}} · 草稿 {{review.draft_revision}} · 部门 {{departmentName(review.department)}}</p>
    <p v-if="alternate">不满足条件时，办理“{{alternate.graph.name}}”第 {{alternate.revision}} 版。{{alternate.graph.steps.some(s=>s.write)?'写入前独立复核。':'只读，不写入。'}}</p>
    <p v-if="reviewConnections">使用已授权连接 · {{reviewConnections}}</p>
    <p v-if="review.identity">执行应用 · {{props.apps?.find(a=>a.app_id===review.identity)?.app_name||'请核对应用授权'}}</p>
    <p v-if="review.reviewer||g.review_policy?.length">{{describePolicy(g.review_policy,review.reviewer)}}</p>
    <ul v-if="review.previous_graph?.name"><li v-for="(line,i) in compare(review.previous_graph,g)" :key="i">{{line}}</li></ul>
    <article v-for="n in review.nodes" :key="n.id">
     <strong>{{n.label}} · {{n.change}}</strong>
     <p v-for="(v,k) in n.config" :key="k">{{captions[k]||'其他设置'}} · {{reviewValue(k,v)}}</p>
     <details v-if="n.change==='修改'||n.change==='删除'"><summary>上一版配置</summary><p v-for="(v,k) in n.previous" v-show="captions[k]" :key="k">{{captions[k]}} · {{reviewValue(k,v)}}</p></details>
     <label v-if="n.high_impact"><input type="checkbox" :value="n.id" v-model="confirmed"> 我已核对该高影响动作的目标、身份和字段</label>
    </article>
   </div>
   {{confirm==='restore'?'':confirm==='publish'?'发布当前已试跑的草稿，将替换现有生效版本。':confirm==='run'?({expense:'按已发布的规则分派复核人，仅核对费用，不会付款。',ledger:'只查询所选期间内本部门的收支。',directory:'将授权目录中的变更同步到本地知识库，不改动原文件。',ticket:'内部备注需人工复核后才会写入，不会直接回复客户。'}[kind]||'按已发布版本查询。需要写入时，将先交给复核人确认。'):'暂停后停止后续动作，已写入的内容保留。'}}
   <template #footer><UiButton @click="confirm=''">取消</UiButton><UiButton variant="primary" :disabled="confirm==='publish'&&(!review||confirmed.length!==review.nodes.filter(n=>n.high_impact).length)" @click="confirm==='restore'?restoreDraft():action(confirm)">确认</UiButton></template>
 </UiDialog>
</section>
</template>
