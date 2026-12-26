<script setup>
import {computed, ref, watch, onMounted} from 'vue'
import {ArrowLeft, BookOpen, Plus, RefreshCw} from 'lucide-vue-next'
import {http} from '../../lib/http'
import {UiButton, UiDialog} from '../ui'
import MappingEditor from './MappingEditor.vue'

const props=defineProps({apps:Array,section:String,readOnly:Boolean})
defineEmits(['back'])
const logs=props.section==='问答记录'
const eventMode=props.section==='事件映射'
const apps=computed(()=>props.apps.filter(a=>a.enabled &&
  (eventMode? ['events','approval'].every(k=>a.allowed_actions.includes(k)) : a.allowed_actions.includes('knowledge.ask'))))
const appId=ref(apps.value[0]?.app_id||'')
const app=computed(()=>apps.value.find(a=>a.app_id===appId.value))
const dept=ref('')
const title=ref('')
const channel=ref('employee')
const rows=ref([])
const choices=ref([])
const selected=ref([])
const editing=ref(false)
const busy=ref(false)
const issue=ref('')
const notice=ref('')
const query=ref('')
const filter=ref('')
const page=ref(1)
const more=ref(false)
const target=ref(null)
const list=computed(()=>rows.value.filter(r=>r.title.includes(filter.value.trim())||r.id.includes(filter.value.trim())))
const pages=computed(()=>Math.max(1,Math.ceil(list.value.length/8)))
const displayed=computed(()=>logs?rows.value:list.value.slice((page.value-1)*8,page.value*8))
const available=computed(()=>choices.value.filter(c=>c.filename.includes(query.value.trim())))
const owner=id=>props.apps.find(a=>a.app_id===id)
const link=id=>location.origin+'/embed/'+id
const message=e=>typeof e.response?.data?.detail==='string'?e.response.data.detail:'未收到确认，请重新查看当前状态。'
let selection=0
async function refresh(){
  busy.value=true
  issue.value=''
  try{
    const {data}=await http.get(logs?'/apps/invocations':'/apps/publications',
      {params:logs?{q:filter.value,offset:(page.value-1)*20}:{}})
    rows.value=data.items
    more.value=data.more
    if(!logs)page.value=Math.min(page.value,pages.value)
  }catch(e){issue.value=message(e)}
  finally{busy.value=false}
}
onMounted(()=>{if(!eventMode)refresh()})
watch(filter,()=>{if(!logs)page.value=1})
watch(appId,()=>{dept.value=app.value?.allowed_departments[0]||''})
watch([dept,appId],()=>{if(editing.value)loadDocs()})
const loadingDocs=ref(false)
async function loadDocs(){
  const n=++selection
  choices.value=[]; selected.value=[]; issue.value=''; query.value=''
  if(!dept.value){loadingDocs.value=false;return}
  loadingDocs.value=true
  try{
    const {data}=await http.get('/apps/'+appId.value+'/eligible',{params:{department:dept.value}})
    if(n===selection)choices.value=data.items
  }catch(e){if(n===selection)issue.value=message(e)}
  finally{if(n===selection)loadingDocs.value=false}
}
function start(){
  title.value=''; channel.value='employee';notice.value='';issue.value=''
  const next=app.value?.allowed_departments[0]||''
  editing.value=true
  if(dept.value===next)loadDocs()
  else dept.value=next
}
async function save(){
  if(!title.value.trim()||!selected.value.length||busy.value)return
  busy.value=true
  try{
    await http.post('/apps/'+appId.value+'/publications',{
      department:dept.value,title:title.value.trim(),channel:channel.value,
      documents:choices.value.filter(c=>selected.value.includes(c.filename)),
    })
    editing.value=false; page.value=1;filter.value=''
    notice.value='草稿已保存。请核对资料版本和使用范围，再启用助手。'
    await refresh()
  }catch(e){issue.value=message(e)}
  finally{busy.value=false}
}
async function toggle(){
  const row=target.value
  busy.value=true;notice.value=''
  try{
    await http.put('/apps/publications/'+row.id,{revision:row.revision,enabled:!row.enabled})
    notice.value=row.enabled?'助手已停用，原个人凭证失效。':'助手已启用。'
  }catch(e){notice.value=message(e)}
  finally{target.value=null;await refresh()}
}
function change(delta){page.value+=delta;if(logs)refresh()}
</script>

<template>
  <section class="work">
    <div v-if="!logs && !apps.length" class="box">
      <h2>{{eventMode?'还没有可接收费用事件的应用':'还没有可发布知识助手的应用'}}</h2>
      <p>注册应用时勾选“{{eventMode?'费用事件接入”和“费用预审':'知识库问答'}}”，并指定授权部门。</p>
      <UiButton variant="primary" @click="$emit('back')">返回应用授权</UiButton>
    </div>
    <MappingEditor v-else-if="eventMode" :apps="apps" :read-only="readOnly"/>
    <form v-else-if="editing" class="box" @submit.prevent="save">
      <div class="bar"><UiButton :disabled="busy" type="button" @click="editing=false;issue=''"><ArrowLeft :size="15"/> 返回</UiButton><h2>发布知识助手</h2></div>
      <div class="fields">
        <label>授权应用<select v-model="appId" :disabled="busy"><option v-for="a in apps" :key="a.app_id" :value="a.app_id">{{a.app_name}}</option></select></label>
        <label>助手名称<input v-model="title" required maxlength="50" placeholder="例如，差旅制度助手" :disabled="busy"></label>
        <label>使用部门<select v-model="dept" :disabled="busy"><option v-for="d in app?.allowed_departments" :key="d">{{d}}</option></select></label>
        <label>使用方式<select v-model="channel" :disabled="busy"><option value="employee">员工登录 · 门户和个人客户端</option><option value="service">业务系统 · 应用签名</option></select></label>
      </div>
      <p>{{channel==='employee'?'只有指定部门内有权查看所选资料的员工才能使用。':'应用可独立查阅所选资料，不代表具体员工。'}} 只发布一级资料，换版后需要重新发布。</p>
      <div class="bar"><strong>选择资料 · 已选 {{selected.length}} / 12</strong><input v-model="query" type="search" aria-label="搜索可选资料" placeholder="按文件名筛选"></div>
      <div class="picker">
        <p v-if="loadingDocs">正在核对权限…</p><p v-else-if="!available.length">未找到符合条件的资料。</p>
        <label v-for="item in available" :key="item.filename"><input v-model="selected" type="checkbox" :value="item.filename" :disabled="busy||(!selected.includes(item.filename)&&selected.length>=12)">{{item.filename}} · 第 {{item.version}} 版</label>
      </div>
      <p v-if="issue" role="alert">{{issue}}</p>
      <div class="bar"><UiButton type="button" :disabled="busy" @click="editing=false;issue=''">取消</UiButton>
        <UiButton type="submit" variant="primary" :disabled="busy||!selected.length||!title.trim()">保存草稿</UiButton></div>
    </form>
    <div v-else class="box">
      <div class="bar"><h2>{{logs?'问答记录':'已创建的知识助手'}}</h2>
        <UiButton v-if="!logs" variant="primary" :disabled="busy||readOnly" @click="start"><Plus :size="16"/> 新建发布</UiButton>
      </div>
      <p v-if="readOnly">应用存储当前只读，请联系管理员检查保存位置。</p>
      <div class="bar"><input v-model="filter" type="search" :placeholder="logs?'助手名称或请求号':'搜索助手名称或编号'" :aria-label="logs?'查询记录':'搜索助手'" @keyup.enter="page=1;refresh()">
        <UiButton :disabled="busy" @click="page=1;refresh()"><RefreshCw :size="15"/>{{logs?'查询':'刷新'}}</UiButton></div>
      <p v-if="issue" role="alert">{{issue}}</p><p v-else-if="notice" role="status">{{notice}}</p>
      <p v-if="busy">正在读取…</p><p v-else-if="!displayed.length&&!issue">{{logs?'没有匹配的调用记录。':'暂无匹配的助手。'}}</p>
      <article v-for="r in displayed" :key="r.id">
        <div class="bar"><strong><BookOpen :size="16"/> {{r.title}}</strong>
          <template v-if="logs">{{({answered:'已回答',insufficient_evidence:'依据不足',denied:'拒绝访问',unavailable:'暂不可用'})[r.outcome]}}</template>
          <b v-else :class="{live:r.enabled&&owner(r.app_id)?.enabled}">{{!owner(r.app_id)?.enabled?'授权已撤销':r.enabled?'已启用':r.revision===1?'草稿':'已停用'}}</b>
        </div>
        <template v-if="logs"><p>{{new Date(r.created_at).toLocaleString()}} · 调用方 {{r.actor}}</p><small>请求号 {{r.id}}</small></template>
        <template v-else>
          <p>{{owner(r.app_id)?.app_name}} · {{r.department}} · {{r.channel==='employee'?'员工登录':'应用签名'}}</p>
          <details><summary>查看 {{r.documents.length}} 份资料</summary><p v-for="d in r.documents" :key="d.filename">{{d.filename}} · 第 {{d.version}} 版</p></details>
          <div v-if="owner(r.app_id)?.enabled" class="bar">
            <a v-if="r.enabled&&r.channel==='employee'" :href="link(r.id)" target="_blank" rel="noopener">打开助手 ↗</a>
            <small v-else>{{r.enabled?'调用编号 '+r.id:'启用前请核对资料和部门'}}</small>
            <UiButton :disabled="busy||readOnly" @click="target=r">{{r.enabled?'停用':'启用'}}</UiButton>
          </div>
          <details v-if="r.enabled&&owner(r.app_id)?.enabled&&r.channel==='employee'"><summary>门户嵌入代码</summary><code>&lt;iframe title="内网知识助手" src="{{link(r.id)}}" width="100%" height="600"&gt;&lt;/iframe&gt;</code><p>默认仅允许同源门户嵌入。其他门户请使用独立链接。</p></details>
        </template>
      </article>
      <div v-if="logs||pages>1" class="bar"><UiButton :disabled="page===1||busy" @click="change(-1)">上一页</UiButton>第 {{page}} 页<UiButton :disabled="busy||(logs?!more:page>=pages)" @click="change(1)">下一页</UiButton></div>
      <UiDialog :model-value="!!target" :busy="busy" :title="target?.enabled?'停用知识助手？':'确认启用知识助手？'" @close="target=null">
        <p>{{target?.title}} · {{target?.department}}</p>
        <p>{{target?.enabled?'原凭证立即失效，已发送给其他软件的内容仍可能保留。':'仅开放下列版本的资料。'}}</p>
        <p v-for="d in target?.documents" :key="d.filename">{{d.filename}} · 第 {{d.version}} 版</p>
        <template #footer><UiButton :disabled="busy" @click="target=null">取消</UiButton><UiButton variant="primary" :disabled="busy" @click="toggle">{{target?.enabled?'确认停用':'确认启用'}}</UiButton></template>
      </UiDialog>
    </div>
  </section>
</template>
<style src="./integration.css"></style>
