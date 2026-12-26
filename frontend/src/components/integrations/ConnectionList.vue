<script setup>
import {computed,ref,onMounted,watch} from 'vue'
import {Cable,Plus,Database,Headphones,RefreshCw} from 'lucide-vue-next'
import {UiButton} from '../ui'
import {http} from '../../lib/http'
import ConnectionWizard from './ConnectionWizard.vue'
import ConnectionDetails from './ConnectionDetails.vue'
import './integration.css'
import OdooPairing from './OdooPairing.vue'
import LegacySources from './LegacySources.vue'
const pair=ref(false),legacy=ref(false)
const props=defineProps({apps:Array,selfService:Boolean})
const emit=defineEmits(['navigate'])
const labels={http:'内网 API',nextcloud:"Nextcloud",directory:"只读目录",ticket:'Zammad',mysql:'MySQL',postgres:'PostgreSQL'}
const state={draft:'待验证',active:'已启用',paused:'已暂停'}
const rows=ref([]),search=ref(''),filter=ref(''),busy=ref(false),error=ref(''),message=ref(''),page=ref(0)
const editing=ref(null),detail=ref(null)
const matches=computed(()=>rows.value.filter(x=>(!filter.value||filter.value===x.state)&&
  [x.name,labels[x.kind],x.department,x.resource?.label].join(' ').toLowerCase().includes(search.value.trim().toLowerCase())))
const time=v=>v?new Date(v).toLocaleString('zh-CN',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit'}):'暂无'
watch([search,filter],()=>page.value=0)
async function load(){
  busy.value=true;error.value=''
  try{rows.value=(await http.get('/apps/connections')).data.items}
  catch{error.value='无法读取连接，请检查服务状态。'}
  finally{busy.value=false}
}
function edit(x){detail.value=null;editing.value=x;message.value=''}
async function close(msg=''){editing.value=null;detail.value=null;message.value=msg;await load()}
function start(item){
  if(item.kind==='http')return emit('navigate','工作流',{new:'1'})
  if(['nextcloud','directory'].includes(item.kind))return emit('navigate','目录同步',{binding:item.binding_id})
  emit('navigate', item.kind==='ticket'?'业务流程':'经营助手',{binding:item.binding_id,app:item.app_id})
}
onMounted(load)
</script>
<template>
<section class="work box-area">
  <div class="box">
    <div class="bar"><div><h2>连接管理</h2><p>管理企业内网服务与授权范围。试连只读取可用资源。</p></div>
      <div class="tools"><UiButton aria-label="刷新连接" :disabled="busy" @click="load"><RefreshCw :size="16"/></UiButton>
      <UiButton @click="legacy=true">旧版接入</UiButton>
      <LegacySources v-if="legacy" :apps="apps" @close="legacy=false;load()"/>
      <UiButton @click="pair=true">配对 Odoo</UiButton>
      <OdooPairing v-if="pair" :apps="apps" @close="pair=false"/>
      <UiButton v-if="selfService" @click="emit('navigate','添加应用')">添加应用</UiButton>
      <UiButton variant="primary" @click="edit({})"><Plus :size="16"/>添加连接</UiButton></div>
    </div>
    <div class="filters"><input v-model="search" type="search" aria-label="搜索连接" placeholder="搜索连接、部门或应用类型" list="connection-options"/>
      <datalist id="connection-options"><option v-for="x in matches.slice(0,6)" :key="x.binding_id" :value="x.name">{{x.department}}</option></datalist>
      <select v-model="filter" aria-label="按连接状态筛选"><option value="">全部状态</option><option v-for="(l,k) in state" :key="k" :value="k">{{l}}</option></select>
    </div>
    <p v-if="message" role="status" class="ok">{{message}}</p>
    <p v-if="error" role="alert">{{error}}</p>
    <p v-else-if="busy" role="status">正在读取连接…</p>
    <div v-else-if="!matches.length" class="empty"><Cable :size="34"/><h3>{{rows.length?'没有匹配的连接':'还没有添加连接'}}</h3>
      <p>{{rows.length?'请更换关键词或状态。':'从客服工单、财务台账等业务系统开始。'}}</p>
      <UiButton v-if="rows.length" @click="search=filter=''">清空筛选</UiButton></div>
    <template v-else>
      <div class="grid head"><span>连接名称 / 应用</span><span>部门</span><span>最近试连</span><span>最近业务成功</span><span>状态</span><span>关联流程</span><span>操作</span></div>
      <div v-for="x in matches.slice(page*8,page*8+8)" :key="x.binding_id" class="grid line">
        <div class="identity"><span class="ico"><component :is="x.kind==='ticket'?Headphones:Database" :size="19"/></span>
        <div><b>{{x.name}}</b><small>{{labels[x.kind]}} · {{x.binding_id.slice(-6)}}</small></div></div>
        <span>{{x.department}}</span><span><i>试连 </i>{{time(x.tested_at)}}</span><span><i>业务 </i>{{time(x.last_success)}}</span>
        <span><b class="tag" :class="x.state">{{state[x.state]}}</b><small v-if="x.active_revision&&x.revision!==x.active_revision">另有草稿</small></span>
        <span>{{x.dependencies}} 个流程</span>
        <UiButton variant="ghost" @click="detail=x">详情</UiButton>
      </div>
      <div class="bar"><small>共 {{matches.length}} 条 · 第 {{page+1}} 页</small><span v-if="matches.length>8"><UiButton :disabled="!page" @click="page--">上一页</UiButton><UiButton :disabled="(page+1)*8>=matches.length" @click="page++">下一页</UiButton></span></div>
    </template>
  </div>
  <ConnectionWizard v-if="editing" :apps="props.apps" :row="editing" @close="close" @auth="emit('navigate','应用授权')"/>
  <ConnectionDetails v-if="detail" :row="detail" @close="close" @edit="edit" @start="start"/>
</section>
</template>
<style scoped>
.box-area h2,.box-area p{margin:0}.box-area p,small,.head{color:var(--text-2)}
.box-area p{margin-top:6px}.tools,.identity,.filters{display:flex;gap:10px;align-items:center}
.filters{margin:24px 0 14px}.filters input{max-width:340px}.filters select{max-width:134px}
.grid{display:grid;grid-template-columns:2fr 1fr 1.15fr 1.15fr 1fr .8fr 66px;gap:12px;align-items:center;padding:14px 10px;border-bottom:1px solid var(--line)}
.head,.ico{background:var(--surface-2,#f4f7fd);border-radius:9px}.head{font-size:13px}
.ico{color:var(--cyan);padding:10px;display:grid;place-items:center;background:#eaf2ff}
small{display:block;font-size:12px}.tag{display:inline-block;font-size:12px;padding:3px 9px;border-radius:6px;background:#eff2f6;color:#526177}
.tag.active,.box-area p.ok{color:#08704e;background:#e3f6ef}.tag.draft{background:#fff3d9;color:#86500a}.box-area p.ok{padding:10px;border-radius:6px}
.empty{text-align:center;padding:66px 0;color:var(--text-2)}i{display:none}
@media(max-width:960px){.grid{grid-template-columns:1fr 1fr;gap:8px}.head{display:none}.identity{grid-column:1/-1}.grid i{display:inline;font-style:normal;color:var(--text-2)}.filters{flex-wrap:wrap}.line{font-size:13px}.grid>button{justify-self:end}}
</style>
