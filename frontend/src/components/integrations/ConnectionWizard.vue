<script setup>
import {computed,ref,reactive,watch,onMounted} from 'vue'
import {Headphones,Database,CheckCircle2} from 'lucide-vue-next'
import {UiButton,UiDialog} from '../ui'
import {http} from '../../lib/http'
const props=defineProps({row:Object,apps:Array})
const emit=defineEmits(['close','auth'])
const r=props.row
const roots=ref([])
onMounted(async()=>{try{roots.value=(await http.get('/apps/connections/roots')).data.items}catch{roots.value=[]}})
const templates={http:['内网 API','仅传工单号和状态，提交后只读查证'],directory:['只读目录','读取授权挂载目录'],nextcloud:['Nextcloud','读取获准的共享目录'],ticket:['Zammad','读取客户来信，确认后写入内部备注'],postgres:['PostgreSQL','查询已授权的部门台账'],mysql:['MySQL','查询已授权的部门台账']}
const step=ref(r.kind?2:1),key=ref(r.binding_id),version=ref(r.revision||0),busy=ref(false),issue=ref('')
const draft=reactive(Object.fromEntries(['kind','name','department','app_id','target','database','user','folder'].map(k=>[k,r[k]||''])))
draft.classification=r.classification||1
const files=computed(()=>['directory','nextcloud'].includes(draft.kind))
const credential=ref(''),proof=ref(null),resource=ref('')
const eligible=computed(()=>props.apps.filter(a=>a.enabled&&(draft.kind==='http'?['approval','events']:files.value?['knowledge.ask']:draft.kind==='ticket'?['ticket.internal','knowledge.ask']:['query','analyze']).every(g=>a.allowed_actions.includes(g))))
const depts=computed(()=>eligible.value.find(a=>a.app_id===draft.app_id)?.allowed_departments||[])
function select(k){
  draft.kind=k;draft.app_id=eligible.value[0]?.app_id||'';draft.department=depts.value[0]||''
  draft.target=draft.user=draft.database=draft.folder=credential.value=''
}
const ready=computed(()=>draft.name.trim()&&draft.target&&draft.app_id&&draft.department&&(draft.kind==='directory'||key.value||credential.value)&&(files.value?(draft.kind==='directory'||draft.folder&&draft.user):['http','ticket'].includes(draft.kind)||draft.database&&draft.user))
watch(draft,()=>{issue.value='';proof.value=null})
async function submit(test){
  if(busy.value)return
  busy.value=true;issue.value=''
  try{
    const data={...draft,expected_revision:version.value,credential:credential.value||null}
    const res=key.value?await http.patch('/apps/connections/'+key.value,data):await http.post('/apps/connections',data)
    credential.value=''
    key.value=res.data.binding_id;version.value=res.data.revision
    if(!test){emit('close','已保存草稿');return}
    proof.value=(await http.post('/apps/connections/'+key.value+'/test',{expected_revision:version.value},{timeout:32000})).data
    resource.value=proof.value.resources[0]?.id||''
    step.value=3
  }catch(e){fail(e)}finally{busy.value=false}
}
function fail(e){
  const detail=e.response?.data?.detail
  issue.value=typeof detail==='string'?detail:'未收到确认，请返回列表核对当前版本。'
}
async function activate(){
  busy.value=true
  try{
    await http.post('/apps/connections/'+key.value+'/activate',{expected_revision:version.value,test_id:proof.value.test_id,resource:resource.value})
    emit('close','连接已启用')
  }catch(e){fail(e)}finally{busy.value=false}
}
</script>
<template>
<UiDialog :model-value="true" :busy="busy" :title="r.binding_id?'编辑连接':'添加连接'" @close="emit('close')">
  <div class="work wizard">
    <div class="steps"><span v-for="(s,i) in ['选择应用','连接配置','测试并授权']" :key="s" :class="{chosen:i+1===step}">{{i+1}}　{{s}}</span></div>
    <fieldset :disabled="busy">
      <template v-if="step===1">
        <button type="button" v-for="(t,k) in templates" :key="k" class="choice" :aria-pressed="draft.kind===k" @click="select(k)">
          <component :is="k==='ticket'?Headphones:Database"/><span><b>{{t[0]}}</b><small>{{t[1]}}</small></span><CheckCircle2 v-if="draft.kind===k"/>
        </button>
      </template>
      <template v-else-if="step===2">
        <p v-if="!eligible.length">请先为应用授予{{draft.kind==='http'?'费用预审与事件接入':files?'知识库问答':draft.kind==='ticket'?'知识库问答和工单内部建议':'指标查询与数据分析'}}权限。<UiButton @click="emit('auth')">应用授权</UiButton></p>
        <label>连接名称<input v-model.trim="draft.name" maxlength="64" placeholder="例如，财务客服站"></label>
        <label>授权应用<select v-model="draft.app_id" @change="draft.department=depts[0]||''"><option v-for="a in eligible" :key="a.app_id" :value="a.app_id">{{a.app_name}}</option></select></label>
        <label>部门<select v-model="draft.department"><option v-for="d in depts" :key="d">{{d}}</option></select></label>
        <label v-if="draft.kind==='directory'">只读挂载目录<select v-model="draft.target"><option value="">选择已授权根目录</option><option v-for="root in roots" :key="root">{{root}}</option></select></label>
        <label v-else>服务地址<input v-model.trim="draft.target" autocomplete="off" :placeholder="files||['ticket','http'].includes(draft.kind)?'https://192.168.1.18':draft.kind+'://192.168.1.20:'+(draft.kind==='mysql'?'3306':'5432')"></label>
        <template v-if="files"><label v-if="draft.kind==='nextcloud'">共享文件夹<input v-model.trim="draft.folder"></label><label>资料密级<select v-model.number="draft.classification"><option v-for="n in 5" :value="n" :key="n">{{n}} 级</option></select></label><label v-if="draft.kind==='nextcloud'">只读账号<input v-model.trim="draft.user"></label></template>
        <p v-else-if="draft.kind==='http'">使用 IT 批准的状态接口。只读测试通过后，单独在工作流授权工单号与状态。目标必须支持按事务号查询。</p>
        <template v-else-if="draft.kind!=='ticket'"><label>数据库<input v-model.trim="draft.database"></label><label>只读账号<input v-model.trim="draft.user" autocomplete="off"></label></template>
        <label v-if="draft.kind!=='directory'">{{['ticket','http'].includes(draft.kind)?'访问令牌':'账号密码'}}<input type="password" autocomplete="new-password" v-model="credential" :placeholder="key?'保留已存凭据，修改配置时需重填':'仅用于本机连接，保存后不可查看'"></label>
        <small>只允许企业已开放的内网地址。测试会保存草稿，不切换当前服务。</small>
      </template>
      <template v-else>
        <h3>只读测试通过</h3><b>{{draft.name}} · {{draft.department}}</b>
        <label>授权范围<select v-model="resource"><option v-for="x in proof.resources" :key="x.id" :value="x.id">{{x.label}}</option></select></label>
        <p>{{templates[draft.kind][1]}}。启用后替换原版本，关联流程须重新试运行。</p>
      </template>
      <p v-if="busy" role="status">正在核对，请稍候…</p><p v-if="issue" role="alert">{{issue}}</p>
    </fieldset>
  </div>
  <template #footer>
    <UiButton :disabled="busy" @click="emit('close')">取消</UiButton>
    <UiButton v-if="step===1" variant="primary" :disabled="!draft.kind" @click="step=2">下一步</UiButton>
    <template v-if="step===2"><UiButton :disabled="busy||!ready" @click="submit(false)">保存草稿</UiButton><UiButton variant="primary" :disabled="busy||!ready" @click="submit(true)">测试连接</UiButton></template>
    <template v-if="step===3"><UiButton :disabled="busy" @click="step=2">上一步</UiButton><UiButton variant="primary" :disabled="busy||!resource" @click="activate">确认启用</UiButton></template>
  </template>
</UiDialog>
</template>
<style scoped>
fieldset{display:grid;gap:12px;padding:0;border:0;min-width:0}
.steps{display:flex;justify-content:space-between;gap:8px;color:var(--text-2);margin:0 0 18px;font-size:13px}
.chosen,.wizard h3{color:var(--cyan);font-weight:bold}
.choice{display:grid;grid-template-columns:28px 1fr 22px;align-items:center;gap:10px;padding:16px;border-radius:12px;border:1px solid var(--line);background:var(--surface-1);text-align:left;color:var(--text-1);font:inherit;cursor:pointer}
.choice[aria-pressed=true]{border-color:var(--cyan);background:var(--surface-2)}.choice svg{color:var(--cyan)}
small{display:block;color:var(--text-2)}[role=alert]{color:#ac3b32}
</style>
