<script setup>
import {computed,ref,onMounted,onUnmounted,watch,nextTick} from 'vue'
import {AppWindow,GitBranch,LayoutGrid,History,ArrowRight,ClipboardList,FilePenLine} from 'lucide-vue-next'
import {serviceStatus} from './templateStatus'
import {http} from '../../lib/http'
import SetupInbox from './SetupInbox.vue'
const props=defineProps({panel:String,flags:Object,available:Array,apps:Array})
const emit=defineEmits(['navigate'])
const groups=[
  ['添加企业软件',AppWindow,'选择软件，申请连接',['添加应用','连接器']],
  ['创建自动化流程',GitBranch,'从一件日常工作开始',['工作流','业务流程','经营助手','事件映射']],
  ['我的应用',LayoutGrid,'查看连接和使用权限',['连接管理','应用授权','目录同步','知识助手发布']],
  ['运行记录',History,'查单、复核和处理异常',['运行记录','问答记录']]
]
const tasks=computed(()=>groups.filter(g=>g[3].some(x=>props.available.includes(x))))
const selected=computed(()=>groups.find(g=>g[0]===props.panel||g[3].includes(props.panel)))
const summary=ref(),issue=ref(''),step=ref(''),stock=ref(3),head=ref(),pending=ref(false)
const home=computed(()=>props.panel==='首页')
const iconNames=['添加企业软件','创建自动化流程','我的应用','运行记录']
const shortage=computed(()=>Math.max(0,8-stock.value))
let sequence=0
async function load(){
  const seq=++sequence
  if(!props.flags.http||!home.value){summary.value=null;return}
  pending.value=true; issue.value=''
  try{
    const {data}=await http.get('/apps/http/overview')
    if(seq===sequence)summary.value=data
  }catch{
    if(seq===sequence){summary.value=null;issue.value='暂时无法读取最近办理的业务。已有记录仍然保留。'}
  }finally{if(seq===sequence)pending.value=false}
}
const refreshChecks=ref(0)
function onReturn(){
 if(props.panel==='创建自动化流程'&&document.visibilityState==='visible')refreshChecks.value++
 if(home.value&&document.visibilityState==='visible'&&!pending.value)load()
}
onMounted(()=>{load();window.addEventListener('focus',onReturn)})
onUnmounted(()=>{sequence++;window.removeEventListener('focus',onReturn)})
watch(()=>[props.panel,props.flags.http],()=>{step.value='';load()})
function screen(x){
  step.value=x
  nextTick(()=>head.value?.focus())
}
function go(label,extra){emit('navigate',label,extra)}
const lastTask=ref('')
watch(()=>props.panel,async panel=>{
  if(panel!=='创建自动化流程'||!lastTask.value)return
  await nextTick()
  document.querySelector('[data-business="'+lastTask.value+'"]')?.focus()
  lastTask.value=''
})
const isGroup=computed(()=>iconNames.includes(props.panel))
const choices=[
 ['缺货时准备采购草稿','查销售订单和库存，复核后创建草稿','采购','采购','Odoo 19 和 Dolibarr 21 · 4 步','例：订购 8 件，库存 3 件，准备采购 5 件。'],
 ['查询可用库存','输入物料编码，仅查看库存','库存','采购','库存接口 · 3 步','只读。需要已批准的库存查询。'],
 ['给工单添加内部建议','查制度，复核后写入内部备注','ticket','客服','Zammad 和本地知识库 · 3 步','客服复核后添加内部建议，不直接发给客户。'],
 ['核对部门收支','读取授权台账，按部门汇总','ledger','财务','部门台账 · 3 步','例：收入 125 元，支出 25.70 元，结余 99.30 元。'],
 ['费用预审','检查费用单据并提交复核','expense','财务','费用单和本地制度 · 3 步','复核人可退回单据，不会自动付款。'],
 ['同步指定目录','管理已授权的资料来源','directory','行政','Nextcloud 或共享目录 · 3 步','管理员选择允许同步的目录，撤权后停止读取。']
]
const health=ref({})
const access={ticket:['knowledge.ask','ticket.internal'],expense:['events','approval'],ledger:['query','analyze']}
function authorized(key){
 return !access[key]||props.apps?.some(a=>a.enabled&&a.allowed_departments?.length&&access[key].every(scope=>a.allowed_actions?.includes(scope)))
}
function readiness(key){
 const result=health.value[key]
 if(!result)return '正在检查'
 if(result==='failed')return '暂时无法核对'
 if(!authorized(key))return '需要授权'
 if(['enabled','configured','check'].includes(result)){
   const {state,last}=serviceStatus(key,health.value)
   return (result==='enabled'?'已启用 · ':'')+state+' · '+last
 }
 return ({granted:'已授权，待核对字段',paused:'已暂停',missing:key==='采购'?'可试示例，需连接':'需要连接',available:'已有授权，待配置'})[result]||'请核对配置'
}
let checkId=0
watch(()=>[props.panel,props.flags.http,props.flags.http_configure,props.apps,refreshChecks.value],([panel,enabled])=>{
 const id=++checkId
 if(panel!=='创建自动化流程')return
 health.value={}
 async function check(group,keys){
   try{
    const {data}=await http.get('/apps/'+group+'/availability')
    if(id===checkId)for(const k of keys){
      health.value[k]=data[k]||(access[k]?'available':'failed')
      health.value[k+'_recent']=data[k+'_recent']
    }
   }catch{
    if(id===checkId)for(const k of keys)health.value[k]='failed'
   }
 }
 check('flows',Object.keys(access))
 check('directories',['directory'])
 if(enabled&&props.flags.http_configure)check('http',['采购','库存'])
},{immediate:true,deep:true})
const panels={ticket:'业务流程',expense:'业务流程',ledger:'经营助手',directory:'目录同步'}
const software=ref('')
const search=ref(''),category=ref('全部')
const listed=computed(()=>choices.filter(([name,desc,dest,kind,requires])=>
 (category.value==='全部'||category.value===kind)&&
 (name+desc+kind+requires).toLowerCase().includes(search.value.trim().toLowerCase())&&
 (['采购','库存'].includes(dest)?props.flags.http_configure:props.available.includes(panels[dest]))))
function selectSoftware(name){
 software.value=name
 screen('software')
}
function fromSoftware(sales){
 const forward=(software.value==='Odoo')===sales
 go('添加应用',{template:forward?'Odoo 销售明细转 Dolibarr 采购':'Dolibarr 客户订单转 Odoo 询价'})
}
function choose(dest){
  lastTask.value=dest
  if(dest==='采购')screen('purchase')
  else if(dest==='库存')go('添加应用',{template:'查询可用库存'})
  else go(panels[dest],{task:dest})
}
</script>
<template>
<section class="hub">
  <header v-if="home"><h2>连接软件，安排日常工作</h2><p>第一次使用？可以先用示例试一次，不需要账号或真实订单。</p></header>
  <button v-else class="back" @click="go('首页')">← 返回接入首页</button>
  <nav aria-label="接入管理" :class="{compact:!home}">
    <button v-for="[name,icon,desc] in tasks" :key="name" :aria-label="name" :data-note="desc"
      :aria-current="selected?.[0]===name?'page':undefined"
      :class="{lead:home&&name===(summary?.connected?'创建自动化流程':'添加企业软件')&&!summary?.drafts.length}"
      @click="go(name)">
      <component :is="icon" :size="home?24:18" aria-hidden="true"/>{{name}}
    </button>
  </nav>
  <template v-if="home&&flags.http">
    <p role="status" v-if="pending">正在读取本部门的连接…</p>
    <p v-else-if="issue" role="alert">{{issue}} <button @click="load">重新读取</button></p>
    <button v-if="summary?.help?.length" type="button" class="link" :disabled="pending" @click="load">刷新协助进度</button>
    <SetupInbox v-if="summary?.help" :requests="summary.help" :me="summary.me" @navigate="go" @refresh="load"/>
    <div v-if="summary&&!pending" class="pairs">
      <article v-if="flags.http_configure"><h3><FilePenLine/>继续上次配置</h3>
        <p v-if="!summary.drafts.length">配置到一半也可以离开，保存的草稿会放在这里。</p>
        <button v-for="d in summary.drafts" :key="d.id" class="row" @click="go('添加应用',{draft:d.id})">{{d.name}}<ArrowRight/></button>
        <button class="link" @click="go('添加应用')">查看全部业务</button>
      </article>
      <article><h3><ClipboardList/>最近办理</h3>
        <p v-if="!summary.recent.length">暂无单据。正式发起业务后，可以在这里查看结果。</p>
        <button v-for="r in summary.recent" :key="r.id" class="row" @click="go('添加应用',{review:r.id})">{{r.name}} · {{r.label}}<ArrowRight/></button>
        <button class="link" @click="go('添加应用',{records:'1'})">查找单据与复核</button>
      </article>
    </div>
  </template>
  <template v-if="panel==='创建自动化流程'">
    <article v-if="step==='demo'" class="demo">
      <h2 ref="head" tabindex="-1">缺货时准备采购草稿</h2>
      <p role="status">仅演练，不会创建采购单</p>
      <label>示例订单 S00001 · 精密支架
        <select v-model.number="stock" aria-label="选择库存情况">
          <option :value="3">库存不足 · 3 件</option><option :value="10">库存充足 · 10 件</option><option :value="-1">查不到商品</option>
        </select>
      </label>
      <div class="math"><span>订购<strong>8 件</strong></span><span>可用库存<strong>{{stock<0?'未知':stock+' 件'}}</strong></span><span>需要采购<strong>{{stock<0?'待核实':shortage+' 件'}}</strong></span></div>
      <p v-if="stock<0">没有找到对应商品，流程停止。请核对商品和仓库。</p>
      <p v-else-if="shortage">订单 8 件 − 库存 {{stock}} 件 = 缺 {{shortage}} 件。实际启用后，由复核人确认，才会向采购系统发送资料。</p>
      <p v-else>库存够用，流程结束，不会向采购系统发送资料。</p>
      <button @click="screen('')">退出演练</button>
    </article>
    <article v-else-if="step==='purchase'"><h2 ref="head" tabindex="-1">缺货时准备采购草稿</h2>
      <p>先查订单和库存。只有缺货，才需要复核采购内容。</p>
      <button class="primary" @click="screen('demo')">先用示例试一次</button>
      <h3>选择实际使用的软件</h3><p>支持 Odoo 19 与 Dolibarr 21.0.4 双向接入。默认按单行处理。整单需要两边分别授权，最多 20 行，默认仓、按件、同币种。可以按物料选用不同供应商的报价。</p>
      <button class="row" @click="go('添加应用',{template:'Odoo 销售明细转 Dolibarr 采购'})">Odoo 销售 → Dolibarr 采购</button>
      <button class="row" @click="go('添加应用',{template:'Dolibarr 客户订单转 Odoo 询价'})">Dolibarr 销售 → Odoo 询价</button>
      <button class="link" @click="screen('')">返回选业务</button>
    </article>
    <template v-else><h2>想让软件帮你做什么？</h2>
      <input type="search" aria-label="查找业务" placeholder="搜索采购、库存、工单…" v-model="search">
      <div class="sub" role="group" aria-label="业务分类">
        <button v-for="kind in ['全部','采购','财务','客服','行政']" :key="kind" :aria-pressed="category===kind" @click="category=kind">{{kind}}</button>
      </div>
      <div class="pairs">
        <button v-for="[name,desc,dest,kind,requires,example] in listed" :key="name" :aria-label="name" :data-business="dest" class="choice" @click="choose(dest)">
          <span class="kind">{{kind}} · {{requires}}</span>
          <b>{{name}}</b><small>{{desc}}</small><small>{{example}}</small>
          <span class="readiness" :class="{on:authorized(dest)&&serviceStatus(dest,health).state==='本企业可用'}">{{readiness(dest)}}</span>
        </button>
      </div>
      <p v-if="!listed.length">没找到对应业务，请换个关键词，或从下方选择流程工具。</p>
    </template>
  </template>
  <article v-if="panel==='添加企业软件'&&flags.http_configure&&step==='software'">
    <h2 ref="head" tabindex="-1">用 {{software}} 做什么？</h2>
    <p>选择一项用途。核对系统和授权后才能预演，选用途不会向对方写入。</p>
    <button class="row" @click="fromSoftware(true)">查销售单和库存，去 {{software==='Odoo'?'Dolibarr':'Odoo'}} 准备采购</button>
    <button class="row" @click="fromSoftware(false)">接收 {{software==='Odoo'?'Dolibarr':'Odoo'}} 的缺货需求，在 {{software}} 建采购草稿</button>
    <button class="link" @click="screen('')">返回选择软件</button>
  </article>
  <article v-else-if="panel==='添加企业软件'&&flags.http_configure">
    <h2>选择要连接的软件</h2><p>选择软件的用途，核对允许读取和写入的内容，再申请授权。</p>
    <div class="pairs"><button class="choice" v-for="name in ['Odoo','Dolibarr']" :key="name" @click="selectSoftware(name)" :aria-label="name">{{name}}<small>销售、库存与采购</small></button></div>
    <button class="link" @click="go('添加应用')">其他软件 · 导入接口说明或手动配置</button>
  </article>
  <div v-if="selected&&!step" class="sub" aria-label="相关操作">
    <button v-for="item in selected[3].filter(x=>available.includes(x))" :key="item" :aria-current="panel===item?'page':undefined" @click="go(item)">{{item}}</button>
    <button v-if="flags.http&&panel==='运行记录'&&!$route.query.records&&!$route.query.review" @click="go('添加应用',{records:'1'})">查找单据与复核</button>
    <button v-if="(flags.http_configure||flags.http_approval)&&panel==='我的应用'" @click="go('添加应用',{auth:'1'})">查看系统授权</button>
  </div>
  <p v-if="isGroup&&panel==='我的应用'">连接管理查看软件是否可用，应用授权管理谁能读取或写入数据。</p>
</section>
</template>
<style scoped>
.hub{--accent:#2455dc;color:var(--text-1);margin-bottom:16px}
h2,h3,p{margin:0 0 12px}h2{font-size:21px}h3{font-size:16px;display:flex;align-items:center;gap:9px}
p,small{color:var(--text-2);line-height:1.65}small{display:block;font-weight:400;font-size:14px;margin-top:5px}
button,select,input{font:inherit;min-height:44px;padding:9px 14px;max-width:100%;border:1px solid var(--line);border-radius:9px;background:var(--surface-1);color:inherit;cursor:pointer;overflow-wrap:anywhere}
input,select{display:block;width:100%;max-width:430px;box-sizing:border-box;margin:8px 0 14px}
button:hover,button:focus-visible,.lead,[aria-current]{color:var(--accent);border-color:var(--accent);background:#f3f7ff}
nav,.pairs{display:grid;gap:14px;grid-template-columns:repeat(4,minmax(0,1fr));margin:16px 0}
nav button,.choice{padding:18px;font-weight:650;font-size:16px;text-align:left}
nav:not(.compact) button::after{content:attr(data-note);display:block;font-size:13px;color:var(--text-2);font-weight:400;margin-top:5px}
svg{color:var(--accent);flex:none;width:20px}nav svg{display:block;margin:0 0 10px}
.compact button{display:flex;align-items:center;gap:8px;padding:10px;font-size:14px}.compact svg{margin:0}
.pairs{grid-template-columns:repeat(2,minmax(0,1fr))}
article{border:1px solid var(--line);border-radius:12px;padding:20px;background:var(--surface-1)}
.link,.back{color:var(--accent);background:none;border:none;padding-left:0}
.row{display:flex;align-items:center;text-align:left;justify-content:space-between;width:100%;margin:6px 0}
.choice .readiness{display:block;overflow-wrap:anywhere;font-size:13px;line-height:1.55;margin-top:10px;color:var(--text-2)}
.choice .readiness.on{color:var(--success-strong,#176545)}
.choice .kind{display:block;color:var(--accent);font-size:13px;font-weight:500;margin-bottom:8px}
.sub [aria-pressed=true]{background:#eef3ff;color:#163f9e;border-color:#6c8bed}
.sub{display:flex;gap:8px;flex-wrap:wrap;margin:12px 0}
.primary{background:var(--accent);color:white;margin-bottom:18px}
.math{display:grid;grid-template-columns:repeat(3,1fr);background:#f2f6ff;border-radius:10px;padding:16px;gap:8px;margin:14px 0;color:#344669}
strong{display:block;font-size:20px}
@media(max-width:1020px){nav{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:760px){nav{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}.pairs{grid-template-columns:1fr;gap:10px}nav button,.choice,article{padding:12px}.compact button{justify-content:center;padding:7px 3px;gap:4px}.compact svg{display:none}nav button{font-size:15px}.math{padding:9px;font-size:13px}strong{font-size:16px}h2{font-size:18px}}
</style>
