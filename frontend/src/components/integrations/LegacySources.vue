<script setup>
import {ref,onMounted} from 'vue'
import {UiButton,UiDialog} from '../ui'
import {http} from '../../lib/http'
const props=defineProps({apps:Array})
const emit=defineEmits(['close'])
const items=ref([]),flows=ref([]),app=ref(''),selected=ref(null),busy=ref(false),message=ref('')
const path='/apps/connections/legacy'
async function load(){
 items.value=(await http.get(path)).data.items
 const rows=(await http.get('/apps/flows')).data.items
 flows.value=rows.filter((x,i)=>rows.findIndex(y=>x.id===y.id)===i)
}
async function act(fn){
 if(busy.value)return
 message.value='';busy.value=true
 try{await fn()}catch(e){const d=e.response?.data?.detail;message.value=typeof d==='string'?d:'无法核对旧来源，请检查配置。'}
 finally{busy.value=false}
}
function toggle(){
 act(async()=>{
  const x=selected.value
  await http.post(path,{family:x.family,key:x.key,expected_revision:x.revision,manage:!x.managed,app_id:app.value})
  selected.value=null;await load();message.value='已核对授权并切换来源。旧流程不会自动启用。'
 })
}
function copy(x){
 act(async()=>{await http.post('/apps/workflows/'+x.id+'/copy-legacy',{version:x.version})
 message.value='已复制到工作流草稿，请选择复核人并重新试跑。'})
}
onMounted(()=>act(load))
</script>
<template>
<UiDialog :model-value="true" title="旧版来源与流程" :busy="busy" @close="emit('close')">
 <div class="work">
  <p v-if="message" role="status">{{message}}</p>
  <template v-if="selected">
   <h3>{{selected.name}} · {{selected.department}}</h3>
   <p>将从{{selected.managed?'连接管理切回部署配置':'部署配置切至连接管理'}}。沿用原编号并重新核对凭据、证书和授权。目录会暂停，需重新启用。</p>
   <label>授权应用 <select v-model="app"><option value="">请选择</option>
    <option v-for="a in props.apps.filter(a=>a.enabled&&a.allowed_departments.includes(selected.department))" :key="a.app_id" :value="a.app_id">{{a.app_name}}</option>
   </select></label>
   <div class="bar"><UiButton @click="selected=null">取消</UiButton>
    <UiButton :disabled="!app||busy" variant="primary" @click="toggle">核对并切换</UiButton></div>
  </template>
  <template v-else>
   <p>请先暂停使用该来源的流程。切回时拒绝已更换或撤销的凭据。</p>
   <p v-if="!items.length&&!busy">没有登记旧版来源。</p>
   <article v-for="x in items" :key="x.key" class="bar">
    <b>{{x.name}} · {{x.department}}</b>
    <UiButton @click="selected=x;app=''">{{x.managed?'切回旧配置':'接管来源'}}</UiButton>
   </article>
   <h3>旧流程</h3>
   <article v-for="x in flows" :key="x.id" class="bar">
    <span>{{x.config.title}} · 第 {{x.version}} 版 · {{x.enabled?'启用中':'已暂停'}}</span>
    <UiButton @click="copy(x)">复制为草稿</UiButton>
   </article>
  </template>
 </div>
 <template #footer><UiButton @click="emit('close')">关闭</UiButton></template>
</UiDialog>
</template>
