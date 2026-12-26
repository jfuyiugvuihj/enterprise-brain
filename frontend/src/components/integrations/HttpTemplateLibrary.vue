<script setup>
import {ref,computed,onMounted,onUnmounted} from 'vue'
import {serviceStatus} from './templateStatus'
import {http} from '../../lib/http'
import {templates,serviceTemplates} from './httpTemplates'
const props=defineProps({index:Object,bindings:Array})
const emit=defineEmits(['select','navigate','run','review'])
const category=ref('全部用途'),status=ref('全部状态'),query=ref(new URLSearchParams(location.search).get('software')||'')
const runs=ref([]),health=ref({}),checking=ref(true),unavailable=ref([])
const statuses=['全部状态','本企业可用','有单待核实','需要连接','已连接待核对','仅示例','暂时无法核实']
const categories=['全部用途','采购','财务','客服','行政']
let checkId=0
function refreshVisible(){
 if(document.visibilityState==='visible')checkStatus()
}
onMounted(()=>{checkStatus();window.addEventListener('focus',refreshVisible)})
onUnmounted(()=>{checkId++;window.removeEventListener('focus',refreshVisible)})
async function checkStatus(){
 const id=++checkId
 checking.value=true
 runs.value=[]
 health.value={}
 const requests=['http/template-runs','flows/availability','directories/availability']
 const results=await Promise.allSettled(requests.map(async(path,i)=>{
   const {data}=await http.get('/apps/'+path)
   if(id!==checkId)return
   if(!i)runs.value=data
   else Object.assign(health.value,data)
 }))
 if(id!==checkId)return
 unavailable.value=results.map((r,i)=>r.status==='rejected'?i:-1).filter(i=>i>=0)
 checking.value=false
}
// Compare what the workflow reads and writes, not just which endpoints it calls.
function matchesTemplate(graph,t){
 const sameRule=['left','op','right'].every(k=>graph.condition?.[k]===t.condition?.[k])
 if(!sameRule)return false
 const steps=graph.steps.filter(o=>!(graph.whole_order&&o.write&&/^supplier_[1-4]$/.test(o.id)))
 return steps.length===t.steps.length&&t.steps.every((ref,i)=>{
   const op=steps[i]
   if(op.method!==ref.method||op.path!==ref.path||!!op.write!==!!ref.write)return false
   const source=r=>JSON.stringify([r.from||'',r.op||'copy',r.type||'string',r.args||[],r.required!==false])
   const outputs=op.outputs.filter(x=>!(graph.whole_order&&(x.as==='warehouse'||x.as.startsWith('bin_'))))
   return op.inputs.length===ref.inputs.length&&outputs.length===ref.outputs.length&&
     ref.inputs.every(x=>op.inputs.some(r=>r.to===x.to&&source(r)===source(x)))&&
     ref.outputs.every(x=>outputs.some(r=>r.as===x.as&&source(r)===source(x)))
 })
}
const catalog=computed(()=>[...templates.filter(t=>!t.exampleOnly),...serviceTemplates,...templates.filter(t=>t.exampleOnly)].map(t=>{
 const row={...t,state:'需要连接',last:'本企业尚无当前版本的成功记录'}
 if(t.task){
   Object.assign(row,serviceStatus(t.task,health.value))
 }else if(t.exampleOnly){
   row.state='仅示例';row.last='需要按企业实际接口配置'
 }else{
   const verified=runs.value.find(r=>{
     const plan=props.index.canvas?.find(p=>p.id===r.id&&p.revision===r.active)
     return plan&&matchesTemplate(plan.graph,t)
   })
   row.plan=verified&&props.index.plans.find(p=>p.id===verified.id&&p.active===verified.active)
   if(row.plan&&verified.pending){
     row.state='有单待核实'
     row.pending=verified.pending
     row.last=row.plan.current_name+' · 第 '+row.plan.active+' 版有未确认的回执。请先查询原单，避免重复发送。'
   }else if(row.plan){
     row.state='本企业可用'
     row.last=row.plan.current_name+' · 第 '+row.plan.active+' 版 · '+new Date(verified.checked).toLocaleString('zh-CN')+' 已核实'
   }else if(props.index.departments?.some(d=>t.steps.every(s=>props.bindings.some(b=>b.department===d&&
     b.config.permissions.some(r=>r.path===s.path&&r.method===s.method&&r.write===s.write))))){
     row.state='已连接待核对'
   }
 }
 if(!t.exampleOnly && unavailable.value.includes(!t.task?0:t.task==='directory'?2:1)){
   row.state='暂时无法核实'
   row.last='没有取得最新使用记录，请重试或到连接管理核对。'
 }
 return row
}))
const shown=computed(()=>catalog.value.filter(t=>(category.value==='全部用途'||t.group===category.value)&&
 (status.value==='全部状态'||t.state===status.value)&&
 [t.name,t.description,t.software,t.audience,t.category,t.group].join(' ').toLowerCase().includes(query.value.trim().toLowerCase())))
function reset(){category.value='全部用途';status.value='全部状态';query.value=''}
</script>
<template>
<section class="library">
 <header><div><h2>选择业务模板</h2><p>先选想办的事。查看示例和试运行都不会发送单据。</p></div>
  <label>查找模板<input v-model="query" type="search" placeholder="输入用途或软件名称"></label>
  <label>使用状态<select v-model="status"><option v-for="s in statuses" :key="s">{{s}}</option></select></label>
 </header>
 <nav aria-label="模板用途"><button v-for="c in categories" :key="c" type="button" :aria-pressed="category===c" @click="category=c">{{c}}</button></nav>
 <p v-if="unavailable.length" role="status">部分模板的状态暂时无法核实。<button :disabled="checking" @click="checkStatus">重新核对</button></p>
 <div class="cards">
  <article v-for="t in shown" :key="t.name">
   <div class="meta"><span>适用{{t.audience}}</span><b :class="{ready:!checking&&t.state==='本企业可用',pending:t.state==='有单待核实'}">{{checking?'核对中':t.state}}</b></div>
   <h3>{{t.name}}</h3><p>{{t.description}}</p>
   <dl><dt>所需软件</dt><dd>{{t.software}} · {{t.version}}</dd>
    <dt>操作范围</dt><dd>{{t.steps?.length||3}} 步 · {{t.readWrite}}</dd>
    <dt>使用限制</dt><dd>{{t.limits}}</dd>
    <dt>实测情况</dt><dd>{{checking?'正在核对本企业的记录…':t.last}}</dd>
   </dl>
   <button v-if="t.task" class="primary" @click="emit('navigate',t.panel,{task:t.task})">进入{{t.group}}向导</button>
   <button v-else-if="t.pending" class="primary" @click="emit('review',t.pending)">核对上次发送</button>
   <button v-else-if="t.plan" class="primary" @click="emit('run',t.plan)">打开已验证业务</button>
   <button v-else class="primary" @click="emit('select',t)">使用此模板</button>
   <button v-if="t.plan" @click="emit('select',t)">另建配置</button>
  </article>
  <p v-if="!shown.length" role="status">没有匹配的模板。<button @click="reset">重置筛选</button></p>
 </div>
</section>
</template>
<style scoped>
.meta b.pending{background:#fff4dd;color:#8c4700}
.library{color:var(--text-1,#182230);min-width:0}header,nav,.meta{display:flex;gap:10px;align-items:end;flex-wrap:wrap}
header div{flex:1 0 min(100%,240px)}h2,h3,p{margin:3px 0}header label{display:grid;gap:5px;min-width:0}
input,select,button{min-height:44px;box-sizing:border-box;min-width:0;max-width:100%;padding:7px 10px;border:1px solid #bac5d5;border-radius:8px;font:inherit;background:white;color:inherit}
nav{margin:16px 0}button{cursor:pointer}nav button[aria-pressed=true],.meta b{color:#234ac6;border-color:#315ee8;background:#eef3ff}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,305px),1fr));gap:14px}
.library article{border:1px solid #dce2ef;border-radius:12px;padding:16px;display:flex;flex-direction:column;gap:9px;margin:0;min-width:0;overflow-wrap:anywhere}
.meta{align-items:center;justify-content:space-between;font-size:13px}.meta b{padding:4px 8px;border-radius:12px}.meta .ready{color:#126044;background:#e4f7ef}
p,dt,.meta{color:#52647a;line-height:1.55}dl{margin:0;display:grid;grid-template-columns:4.4em minmax(0,1fr);gap:7px;font-size:14px;line-height:1.55}dd{margin:0}
.library .primary{margin-top:auto;min-height:44px;background:#244de5;color:white;border:0;font-weight:700}
@media(max-width:600px){header label{width:100%}nav{gap:6px}nav button{padding:7px 9px}}
</style>
