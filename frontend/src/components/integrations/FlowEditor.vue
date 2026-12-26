<script setup>
import {computed,ref,watch,onMounted,nextTick} from 'vue'
import {http} from '../../lib/http'
import {UiButton,UiDialog} from '../ui'
import {useRoute} from 'vue-router'
const route=useRoute()
const tickets=ref([])
async function loadTickets(){
  const key=source.value
  tickets.value=[]
  if(kind.value!=='ticket'||!key||!item.value?.app_id)return
  try{
    const {data}=await http.get('/apps/connections/'+key+'/resources')
    if(source.value===key)tickets.value=data.items
  }catch{if(source.value===key)issue.value='无法读取工单，请核对连接。'}
}
import BusinessGuide from './BusinessGuide.vue'
import LedgerResult from './LedgerResult.vue'
import './integration.css'
const props=defineProps({apps:Array,ledger:Boolean,task:String})
defineEmits(['catalog','back','navigate','refresh'])
const kind=ref(props.task||(props.ledger?'ledger':'expense'))
const titles={ticket:'客服工单内部建议',expense:'费用预审',ledger:'部门收支核对'}
const packages=ref([]),finished=ref(false)
const phase=ref(0),mappingBusy=ref(false),loadFailure=ref('')
const app=ref(''),source=ref(''),title=ref(''),metric=ref('daily'),publication=ref('')
const start=ref(''),end=ref(''),amount=ref(''),ticket=ref(null)
const mappings=ref([]),pubs=ref([]),choices=ref([]),history=ref([]),trial=ref(null)
const busy=ref(false),issue=ref(''),notice=ref(''),modal=ref(null),search=ref(''),page=ref(0)
const actions={ledger:['query','analyze'],expense:['events','approval'],ticket:['knowledge.ask','ticket.internal']}
const eligible=computed(()=>props.apps.filter(a=>a.enabled&&actions[kind.value].every(k=>a.allowed_actions.includes(k))))
const active=computed(()=>eligible.value.find(a=>a.app_id===app.value))
const options=computed(()=>(kind.value==='expense'?mappings.value:choices.value).filter(x=>x.kind===kind.value&&(!x.app_id||x.app_id===app.value)&&active.value?.allowed_departments.includes(x.department)))
const item=computed(()=>options.value.find(v=>v.id===source.value))
const assistants=computed(()=>pubs.value.filter(p=>p.enabled&&p.channel==='service'&&p.app_id===app.value&&p.department===item.value?.department))
const current=computed(()=>history.value.find(r=>r.kind===kind.value&&r.source===source.value&&r.app_id===app.value))
const matching=computed(()=>history.value.filter(r=>r.kind===kind.value&&[r.config.title,r.department,r.config.source_name].join(' ').toLowerCase().includes(search.value.trim().toLowerCase())))
const filtered=computed(()=>matching.value.slice(page.value*6,page.value*6+6))
const steps=computed(()=>kind.value==='ledger'?['授权视图','按日核对',metric.value==='daily'?'分日与合计':'仅合计']:kind.value==='expense'?['费用事件','字段换算','预审回执']:['客户来信','制度查询','内部建议'])
const adapter=computed(()=>kind.value==='ledger'?item.value?.code:kind.value)
const installNeeded=computed(()=>!!adapter.value&&!packages.value.some(x=>x.code===adapter.value&&x.installed?.enabled&&x.installed.version===x.version))
const prerequisite=computed(()=>{
 if(!eligible.value.length)return '需要先开通'+({ticket:'知识库问答与工单内部建议',expense:'费用事件接入与费用预审',ledger:'指标查询与数据分析'})[kind.value]+'权限。'
 if(!app.value||mappingBusy.value)return ''
 if(!options.value.length)return kind.value==='expense'?'请先核对并启用该应用的费用表单。':'没有可用的数据来源，请核对连接和授权部门。'
 if(item.value&&installNeeded.value)return '请先启用'+({expense:'费用预审流程',ticket:'工单辅助',postgres:'PostgreSQL 授权视图',mysql:'MySQL 授权视图'})[adapter.value]+'连接器。'
 if(item.value&&kind.value==='ticket'&&!item.value.app_id)return '请让管理员在连接管理中接管原有工单来源，开通按工单号查找。'
 if(item.value&&kind.value==='ticket'&&!assistants.value.length)return '请为工单所属部门发布一个可用的知识助手。'
 return ''
})
const missing=computed(()=>!active.value?'请选择已授权的软件。':!item.value?'请选择数据来源和部门。':kind.value==='ticket'&&!assistants.value.some(p=>p.id===publication.value)?'请选择同部门的知识助手。':'')
const invalid=computed(()=>{
 if(!title.value.trim())return '请填写业务名称。'
 if(kind.value==='ledger')return !start.value||!end.value?'请填写起止日期。':end.value<start.value?'截止日期不能早于起始日期。':''
 if(kind.value==='ticket')return ticket.value>0?'':'请选择要核对的工单。'
 if(!start.value)return '请选择费用发生日。'
 return /^(?:0|[1-9]\d*)(?:\.\d{1,2})?$/.test(amount.value)&&Number(amount.value)>0&&!(item.value?.mapping?.unit==='fen'&&!Number.isInteger(Number(amount.value)))?'':'请填写大于零的金额，按分填写时只能用整数。'
})
function advance(n){
 if(n>0&&(missing.value||prerequisite.value))return
 if(finished.value){
   if(kind.value==='expense')amount.value=''
   if(kind.value==='ticket')ticket.value=null
   notice.value=''
 }
 phase.value=n
 finished.value=false
 trial.value=null

}
const canTry=computed(()=>item.value&&title.value.trim()&&(kind.value==='ticket'?publication.value&&ticket.value>0:kind.value==='ledger'?start.value&&end.value&&end.value>=start.value:amount.value&&start.value))
function reset(){finished.value=false;trial.value=null;issue.value=notice.value=''}
watch([title,source,metric,publication,start,end,ticket,amount],reset)
watch(source,()=>{ticket.value=null;loadTickets()})
watch(assistants,rows=>{
 if(!props.task||kind.value!=='ticket')return
 if(!rows.some(p=>p.id===publication.value))publication.value=rows.length===1?rows[0].id:''
})
watch(trial,value=>{if(props.task)phase.value=value?2:Math.min(phase.value,1)})
let selection=0
watch(search,()=>page.value=0)
function switchKind(){app.value=source.value=publication.value=title.value='';reset();page.value=0}
async function selectApp(){
  const seq=++selection
  mappingBusy.value=false
  source.value=publication.value=''
  reset()
  mappings.value=[]
  if(kind.value==='expense'&&app.value){
    const selected=app.value
    mappingBusy.value=true
    try{
      const {data}=await http.get('/apps/'+selected+'/mappings')
      if(seq===selection&&app.value===selected)mappings.value=data.mappings.filter(x=>x.enabled).map(x=>({...x,id:x.connection_id,name:x.connection_id==='default'?'市内交通费用表':x.connection_id,kind:'expense'}))
    }catch{if(seq===selection)loadFailure.value=issue.value='费用表单读取失败，未做任何更改。'}
    finally{if(seq===selection)mappingBusy.value=false}
  }
  if(props.task&&seq===selection&&options.value.length===1)source.value=options.value[0].id
}
async function load(){
  busy.value=true;loadFailure.value=''
  try{
    const [{data},p,installed]=await Promise.all([http.get('/apps/flows'),
      !props.task||kind.value==='ticket'?http.get('/apps/publications'):null,
      props.task?http.get('/apps/packages'):null])
    packages.value=installed?.data.items||[]
    choices.value=data.choices
    history.value=data.items
    pubs.value=p?.data.items||[]
    issue.value=data.issues.filter(x=>!props.task||x.includes(({ticket:'工单',ledger:'经营',expense:'费用'})[kind.value])).join('。')
    page.value=0
  }catch{loadFailure.value=issue.value='无法加载流程，请重新读取。'}
  finally{busy.value=false}
}
function draft(){
  return {kind:kind.value,app_id:app.value,source:source.value,title:title.value.trim(),
    publication:kind.value==='ticket'?publication.value:'',version:current.value?.version||0,metric:metric.value}
}
function sample(){
  const m=item.value.mapping
  const record={[m.type_field]:m.city_code,[m.amount_field]:amount.value,[m.date_field]:m.date_format==='YYYYMMDD'?start.value.replaceAll('-',''):start.value}
  if(m.currency_field) record[m.currency_field]='CNY'
  return record
}
function problem(e){
  const detail=e.response?.data?.detail
  issue.value=typeof detail==='string'?detail:'未取得确认，请刷新核对，避免重复操作。'
}
async function preview(){
  if(busy.value||!canTry.value||(props.task&&(missing.value||invalid.value)))return
  reset()
  busy.value=true
  try{
    const params={draft:draft()}
    if(kind.value==='expense')params.sample=sample()
    else if(kind.value==='ticket')params.ticket_id=ticket.value
    else Object.assign(params,{start:start.value,end:end.value})
    const {data}=await http.post('/apps/flows/preview',params,{timeout:180000})
    trial.value=data
  }catch(e){problem(e)}
  finally{busy.value=false}
}
async function restore(row){
  if(props.task){phase.value=0;finished.value=false}
  app.value=row.app_id
  await selectApp()
  if(!eligible.value.some(a=>a.app_id===app.value)||!options.value.some(o=>o.id===row.source)){
    source.value=''
    issue.value='此版本的应用或来源已不可用。请先恢复授权，再重新载入。'
    return
  }
  source.value=row.source
  title.value=row.config.title
  metric.value=row.config.metric
  publication.value=row.config.publication
  await nextTick()
  if(props.task)document.querySelector('.guide h2')?.focus()
  else document.getElementById('flow-title')?.focus()
  reset()
  notice.value='已载入第 '+row.version+' 版。请核对当前授权后重新试运行。'
}
async function execute(){
  const {row,action}=modal.value
  modal.value=null
  issue.value=notice.value=''
  busy.value=true
  try{
    const path='/apps/flows'
    if(action==='启用')await http.post(path,{draft:draft(),trial:trial.value.trial})
    else if(action==='暂停')await http.post(path+'/'+row.id+'/pause',{version:row.version})
    else {
      const {data}=await http.post(path+'/'+row.id+'/internal-note',{ticket_id:ticket.value,trial:trial.value.trial},{timeout:180000})
      notice.value=data.status==='written'?'已写入工单内部备注。':'已有内部建议，没有重复写入。'
    }
    if(action==='启用'&&kind.value==='ticket'){
      trial.value.already_enabled=true
      notice.value='已启用。请核对建议，确认后再写入本张工单。'
    }
    else {
      finished.value=!!props.task&&action!=='暂停'
      trial.value=null
    }
    if(!notice.value)notice.value='已'+action+'。'
    await load()
    if(finished.value&&action==='启用')notice.value='已启用「'+title.value+'」。'+(kind.value==='ledger'?'授权部门可在经营数据页查阅。':'下一笔费用会进入预审，需要人工复核时请查收待办。')
  }catch(e){problem(e)}
  finally{busy.value=false}
}
onMounted(async()=>{
  await load()
  if(props.task){
    title.value=titles[kind.value]
    if(eligible.value.length===1){
      app.value=eligible.value[0].app_id
      await selectApp()
    }
    return
  }
  const target=choices.value.find(x=>x.id===route.query.binding&&x.app_id===route.query.app)
  if(target&&(props.ledger?target.kind==='ledger':target.kind==='ticket')){
    kind.value=target.kind
    app.value=target.app_id
    source.value=target.id
    title.value=target.name+(props.ledger?'经营汇总':'内部建议')
    publication.value=assistants.value[0]?.id||''
  }
})
</script>
<template>
<section class="work">
  <div class="box">
    <BusinessGuide v-if="task" :kind="kind" :step="finished?2:phase" :department="item?.department" :blocked="prerequisite" :failure="loadFailure" :busy="busy||mappingBusy" @back="$emit('back')" @retry="$emit('refresh')">
      <template #help>
        <UiButton v-if="!eligible.length" @click="$emit('navigate','应用授权')">查看应用授权</UiButton>
        <UiButton v-else-if="installNeeded&&item" @click="$emit('catalog')">去启用连接器</UiButton>
        <UiButton v-else @click="$emit('navigate',kind==='expense'?'事件映射':item&&kind==='ticket'?'知识助手发布':'连接管理')">去补充资料</UiButton>
      </template>
    </BusinessGuide>
    <template v-else>
    <div class="bar"><h2>{{ledger?'发布只读经营助手':'配置业务流程'}}</h2><UiButton @click="$emit('catalog')" :disabled="busy">查看连接器</UiButton></div>
    <p>{{ledger?'发布后，授权部门员工可从资料中心的经营数据页查询。':'只允许使用已授权步骤。试运行不会写回业务系统。'}}</p>
    </template>
    <fieldset v-if="!task||(!loadFailure&&eligible.length&&!finished&&phase!==2)" :disabled="busy||mappingBusy" class="fields">
      <template v-if="!task||phase===1">
      <label>名称<input id="flow-title" v-model="title" maxlength="48" placeholder="输入业务名称"></label>
      </template>
      <template v-if="!task||phase===0">
      <label v-if="!ledger&&!task">场景<select v-model="kind" @change="switchKind"><option value="expense">费用预审</option><option value="ticket">客服工单</option></select></label>
      <label>授权应用<select v-model="app" @change="selectApp"><option value="">请选择</option><option v-for="a in eligible" :key="a.app_id" :value="a.app_id">{{a.app_name}}</option></select></label>
      <label>来源<select aria-label="来源" v-model="source" @change="publication=''"><option value="">请选择</option><option v-for="x in options" :key="x.id" :value="x.id">{{x.name}} · {{x.department}}</option></select></label>
      <label v-if="task&&kind==='ticket'&&item">知识助手<select v-model="publication"><option value="">选择同部门的助手</option><option v-for="p in assistants" :key="p.id" :value="p.id">{{p.title}}</option></select></label>
      </template>
      <template v-if="!task||phase===1">
      <template v-if="ledger">
        <label>员工可见范围<select v-model="metric"><option value="daily">分日汇总及合计</option><option value="total">仅合计</option></select></label>
        <label>起始日期<input type="date" v-model="start"></label><label>截止日期<input type="date" v-model="end"></label>
      </template>
      <template v-else-if="kind==='expense'">
        <label>费用发生日<input type="date" v-model="start"></label>
        <label>试算金额（{{item?.mapping?.unit==='fen'?'分':'元'}}）<input v-model="amount" inputmode="decimal" placeholder="按映射单位填写"></label>
      </template>
      <template v-else>
        <label v-if="!task">知识助手<select v-model="publication"><option value="">选择同部门的服务端助手</option><option v-for="p in assistants" :key="p.id" :value="p.id">{{p.title}}</option></select></label>
        <label v-if="item?.app_id">客户工单<select v-model="ticket"><option :value="null">请选择工单号</option><option v-for="x in tickets" :key="x.id" :value="x.id">{{x.number}}</option></select></label>
        <label v-else>工单内部 ID（详情地址末尾的数字）<input v-model.number="ticket" type="number" min="1"></label>
      </template>
      </template>
    </fieldset>
    <p v-if="task&&phase>0"><strong>{{ active?.app_name }} · {{ item?.department }} · {{ item?.name }}</strong></p>
    <p v-if="task&&!busy&&!finished&&!prerequisite&&!loadFailure&&!trial" role="status">{{phase===0?missing:invalid}}</p>
    <template v-if="!task">
    <p v-if="!eligible.length">请先注册应用并授予{{ledger?'指标查询和数据分析':kind==='expense'?'费用事件接入和费用预审':'知识库问答和工单内部建议'}}权限。</p>
    <p v-else-if="app&&!options.length">{{kind==='expense'?'请先在事件映射中启用本应用的费用表单。':'没有同部门的来源，请检查本机来源配置和应用授权。'}}</p>
    <div class="steps"><template v-for="(step,i) in steps" :key="step"><span v-if="i">→</span><b>{{step}}</b></template></div>
    </template>
    <div v-if="trial">
      <strong v-if="task">预演结果 · 尚未写入对方软件</strong>
      <LedgerResult v-if="ledger" :result="trial.result"/>
      <p v-else-if="kind==='expense'"><template v-if="task">{{start}} · 市内交通 · {{(Number(amount)/(item.mapping.unit==='fen'?100:1)).toFixed(2)}} 元<br></template>{{trial.result.standard==null?'需人工复核':'限额 '+trial.result.standard+' 元，超出 '+trial.result.excess_amount+' 元'}}。{{trial.result.reason}}</p>
      <p v-else>{{trial.result.suggestion}}　依据 {{trial.result.reference}}</p>
    </div>
    <p v-if="task&&trial?.already_enabled" role="status">已按当前设置启用，无需重复启用。{{kind==='ticket'?'确认建议后才会写入内部备注。':'这次预演不会新增版本。'}}</p>
    <p v-if="issue&&(!loadFailure||!task)" role="alert">{{issue}}</p><p v-else-if="busy||notice" role="status">{{busy?(task?'':'正在核对，请稍候…'):notice}}</p>
    <div class="bar buttons">
      <UiButton v-if="finished" @click="advance(1)">再核对一笔</UiButton>
      <UiButton v-else-if="task&&phase>0" :disabled="busy" @click="advance(phase-1)">上一步</UiButton>
      <UiButton v-if="task&&phase===0&&!prerequisite&&!loadFailure" variant="primary" :disabled="!!missing||busy||mappingBusy" @click="advance(1)">核对并继续</UiButton>
      <UiButton v-if="!task||(!finished&&phase===1)" :variant="task?'primary':'default'" :disabled="!canTry||busy||!!(task&&invalid)" @click="preview">{{task?'预演这笔业务':'试运行'}}</UiButton>
      <UiButton v-if="!task||(trial&&!trial.already_enabled)" variant="primary" :disabled="!trial||busy" @click="modal={action:'启用'}">启用</UiButton>
      <UiButton v-if="kind==='ticket'&&current?.enabled&&trial&&((task&&trial.already_enabled)||(!task&&current.config.publication===publication&&current.config.title===title.trim()))" :disabled="busy" @click="modal={action:'写入内部建议',row:current}">写入内部建议</UiButton>
      <UiButton v-if="!task" :disabled="busy" @click="switchKind">清空</UiButton>
    </div>
  </div>
  <div v-if="!task||matching.length||search" class="box history">
    <div class="bar"><h2>版本历史</h2><input type="search" aria-label="搜索版本" placeholder="名称或部门" v-model="search"><UiButton :disabled="busy" @click="reset();load()">刷新</UiButton></div>
    <p v-if="!filtered.length">暂无匹配的版本。</p>
    <article v-for="r in filtered" :key="r.id+r.version" class="bar">
      <div><strong>{{r.config.title}} · 第 {{r.version}} 版</strong><p>{{r.department}} · {{new Date(r.created_at).toLocaleString('zh-CN')}}</p></div>
      <div class="bar"><span v-if="history.find(h=>h.id===r.id)===r" :class="{live:r.enabled}">{{r.enabled?'已启用':'已暂停'}}</span>
        <UiButton v-if="history.find(h=>h.id===r.id)===r&&r.enabled" :disabled="busy" @click="modal={action:'暂停',row:r}">暂停</UiButton>
        <UiButton :disabled="busy" @click="restore(r)">载入此版</UiButton>
      </div>
    </article>
    <div class="bar" v-if="matching.length>6"><UiButton :disabled="!page" @click="page--">上一页</UiButton>{{page+1}} / {{Math.ceil(matching.length/6)}}<UiButton :disabled="(page+1)*6>=matching.length" @click="page++">下一页</UiButton></div>
  </div>
  <UiDialog :model-value="!!modal" :title="'确认'+modal?.action+'？'" @close="modal=null">
    <p>{{modal?.row?.config.title||title}} · {{modal?.row?.department||trial?.department}}</p>
    <p>{{modal?.action==='写入内部建议'?'将重新读取工单 '+ticket+' 最新来信并写入内部备注，不会发送客户。':modal?.action==='暂停'?'暂停后停止处理新请求。':'保存为新版本并立即生效。'}}</p>
    <template #footer><UiButton @click="modal=null">取消</UiButton><UiButton variant="primary" @click="execute">确认{{modal?.action}}</UiButton></template>
  </UiDialog>
</section>
</template>
<style scoped>
h2{margin:0;font-size:18px}
.steps{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.steps b{padding:9px 12px;background:var(--bg-panel-2);border-radius:8px;color:var(--cyan)}
.buttons{justify-content:flex-start}
.history{margin-top:16px}
article{border-top:1px solid var(--line);padding:12px 0}
</style>
