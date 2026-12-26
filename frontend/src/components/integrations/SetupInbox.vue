<script setup>
import {inject} from 'vue'
const departmentName=inject('integrationDepartmentName',key=>key)
import {useRoute} from 'vue-router'
import {computed,ref,nextTick,watch} from 'vue'
import {useGrantExpiry} from './useGrantExpiry'
import {http} from '../../lib/http'
const props=defineProps({requests:Array,me:String})
const route=useRoute()
const requested=computed(()=>props.requests.find(r=>r.id===route?.query?.request))
watch(requested,async row=>{
 if(!row)return
 await nextTick()
 const result=document.getElementById('request-'+row.id)
 result?.focus({preventScroll:true})
 result?.scrollIntoView({block:'center'})
},{immediate:true})
const pastDeadline=useGrantExpiry(()=>props.requests)
const valid=r=>r.available&&!pastDeadline(r)
const showHistory=ref(false)
const latestIds=computed(()=>{
  const ids=new Map()
  for(const row of props.requests){
    const key=JSON.stringify([row.plan,row.missing,row.department])
    if(!ids.has(key))ids.set(key,row.id)
  }
  return new Set(ids.values())
})
const latest=row=>latestIds.value.has(row.id)
const currentRows=computed(()=>props.requests.filter(r=>latest(r)||r.state==='pending'||r===requested))
const earlier=computed(()=>props.requests.filter(r=>!latest(r)&&r.state!=='pending'))
const retry=row=>!row.outdated&&latest(row)&&(['returned','cancelled'].includes(row.state)||(row.state==='resolved'&&!valid(row)))
const emit=defineEmits(['navigate','refresh'])
const busy=ref(false),error=ref(''),targets=ref([]),chosen=ref(''),current=ref('')
const states={pending:'等待办理',returned:'已退回，请核对需求',resolved:'已处理，请继续核对连接',cancelled:'已取消'}
const needs={connection:'开通软件连接',mapping:'核对商品与字段',account:'更新登录信息'}
async function act(row,action){
  if(busy.value)return
  if(action==='cancel'&&!window.confirm('取消这次协助申请？草稿会保留，之后可以重新申请。'))return
  busy.value=true;error.value=''
  try{
    if(action==='choose'){
      current.value=row.id;chosen.value=''
      targets.value=[]
      targets.value=(await http.get('/apps/http/setup-requests/'+row.id+'/choices')).data
    }else if(action==='resubmit'){
      await http.post('/apps/http/setup-requests',{draft_id:row.plan,revision:row.revision,department:row.department,missing:row.missing})
      emit('refresh')
    }else{
      await http.post('/apps/http/setup-requests/'+row.id+'/'+action,{target_id:chosen.value})
      current.value='';emit('refresh')
    }
  }catch(e){error.value=e.response?.data?.detail||'没有收到确认，请返回首页查看申请进度。'}
  finally{busy.value=false}
}
</script>
<template>
<section aria-label="协助办理" v-if="requests.length" aria-live="polite">
 <h3>协助办理</h3>
 <p v-if="error" role="alert">{{error}}</p>
 <article v-for="r in currentRows" :key="r.id" tabindex="-1" :id="'request-'+r.id">
  <b v-if="requested===r">通知对应的申请 · </b>
  <b>{{r.name}} · {{needs[r.missing]}}</b>
  <p>{{departmentName(r.department)}} · {{r.state==='resolved'&&!valid(r)?'原授权已失效，请重新申请':states[r.state]}} {{r.outdated?' · 原草稿已更新':''}}</p>
  <p v-if="r.import_gaps?.length">接口说明第 {{r.import_gaps.join('、')}} 项需核对认证、请求方式或返回格式，请向申请人索取脱敏说明。</p>
  <p v-if="!r.outdated">{{r.operations-r.writes}} 项查询 · {{r.writes}} 项写入 · 由同部门接口管理员办理</p>
  <p v-if="valid(r)&&r.software&&!r.outdated">建议核对「{{r.software}}」 · 授权至 {{r.expires_at?.slice(0,10)}}。不会自动更改草稿。</p>

  <template v-if="r.requester===me">
    <button v-if="latest(r)" @click="emit('navigate','添加应用',{draft:r.plan,...(valid(r)&&r.target_id&&!r.outdated?{advice:r.id}:{})})">继续配置</button>
    <button v-if="retry(r)" :disabled="busy" @click="act(r,'resubmit')">重新申请</button>
    <button v-if="r.state==='pending'" :disabled="busy" @click="act(r,'cancel')">取消申请</button>
  </template>
  <template v-else-if="r.state==='pending'">
    <button @click="emit('navigate','添加应用',{auth:'1'})">查看系统授权</button>
    <button :disabled="busy||r.outdated" @click="act(r,'choose')">选择已批准的软件</button>
    <button :disabled="busy" @click="act(r,'return')">退回申请</button>
    <div v-if="current===r.id&&!busy">
      <p v-if="!targets.length">没有符合本次操作和字段的授权，请先办理系统授权。</p>
      <template v-else><select v-model="chosen" aria-label="已批准的软件"><option value="">选择连接</option><option v-for="t in targets" :key="t.id" :value="t.id">{{t.name}} · {{departmentName(t.department)}} · 有效至 {{t.expires_at.slice(0,10)}}</option></select>
      <button :disabled="!chosen" @click="act(r,'resolve')">通知申请人核对</button></template>
    </div>
  </template>
 </article>
 <template v-if="earlier.length">
   <button :aria-expanded="showHistory" @click="showHistory=!showHistory">{{showHistory?'收起历史申请':'查看历史申请'}}（{{earlier.length}}）</button>
   <ul v-if="showHistory"><li v-for="r of earlier" :key="r.id">{{r.name}} · {{departmentName(r.department)}} · {{needs[r.missing]}} · {{({returned:'已退回',cancelled:'已取消',resolved:'已处理'})[r.state]}} · {{new Date(r.changed_at).toLocaleString('zh-CN')}}</li></ul>
 </template>
</section>
</template>
<style scoped>
article{padding:14px;background:var(--surface-1);border:1px solid var(--line);border-radius:12px;margin-bottom:10px}
button,select{min-height:44px;max-width:calc(100% - 8px);padding:8px 12px;background:var(--surface-1);color:var(--cyan);border:1px solid var(--line);border-radius:8px;margin:4px;font:inherit}
</style>
