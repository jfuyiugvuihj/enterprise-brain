<script setup>
import {ref,watch,onMounted,onUnmounted} from 'vue'
import {http} from '../../lib/http'
import {UiButton} from '../ui'
import LedgerResult from './LedgerResult.vue'
import './integration.css'
const items=ref([]),selected=ref(''),start=ref(''),end=ref(''),busy=ref(false),issue=ref(''),result=ref(null)
const opened=ref(false)
let sequence=0
let lastVerified=''
function clear(){
  sequence++
  result.value=null
  issue.value=''
  busy.value=false
  lastVerified=''
}
watch([selected,start,end],clear)
function hide(){if(document.hidden)clear()}
onMounted(()=>document.addEventListener('visibilitychange',hide))
onUnmounted(()=>document.removeEventListener('visibilitychange',hide))
async function load(){
  clear()
  opened.value=true
  busy.value=true
  items.value=[]
  try{
    const {data}=await http.get('/business/assistants')
    items.value=data.items
    selected.value=data.items[0]?.id||''
  }catch{issue.value='暂时无法获取授权，请重新加载。'}
  finally{busy.value=false}
}
async function query(){
  if (busy.value) return
  const token=++sequence
  result.value=null
  issue.value=''
  busy.value=true
  try{
    const {data}=await http.post('/business/assistants/'+selected.value+'/query',{start:start.value,end:end.value})
    if(token===sequence){
      result.value=data
      lastVerified=new Date(data.as_of).toLocaleString('zh-CN')
    }
  }catch(e){
    if(token!==sequence)return
    const detail=e.response?.data?.detail
    if(e.response?.status===503 || !e.response){
      const cutoff=lastVerified?'上次成功核对时间为 '+lastVerified+'。':'本次尚未取得有效数据。'
      issue.value=(typeof detail==='string'?detail:'连接中断，无法核对实时数据。')+cutoff
    }else{
      lastVerified=''
      issue.value=typeof detail==='string'?detail:'未取得当前数据，请核对日期后重试。'
    }
  }
  finally{if(token===sequence)busy.value=false}
}
</script>
<template>
<section class="work ledger">
  <UiButton v-if="!opened" @click="load">查询经营助手</UiButton>
  <div v-else class="box">
    <div class="bar"><h2>只读经营助手</h2><UiButton @click="clear();opened=false">返回经营数据</UiButton></div>
    <form v-if="items.length" @submit.prevent="query">
      <label>选择助手<select v-model="selected"><option v-for="r in items" :key="r.id" :value="r.id">{{r.title}} · {{r.source}} · 第 {{r.version}} 版</option></select></label>
      <div class="fields"><label>起始日期<input v-model="start" type="date" required></label><label>截止日期<input v-model="end" type="date" :min="start" required></label></div>
      <UiButton variant="primary" type="submit" :disabled="busy||!start||!end||end<start" @click.prevent="query">查询汇总</UiButton>
    </form>
    <p v-if="busy" role="status">正在核对授权和源库…</p>
    <p v-else-if="issue" role="alert">{{issue}}</p>
    <p v-else-if="!items.length">本账号暂无可用的经营助手。</p>
    <UiButton v-if="!busy&&(issue||!items.length)" @click="load">重新加载</UiButton>
    <LedgerResult v-if="result" :result="result"/>
  </div>
</section>
</template>
<style scoped>.ledger{margin:10px 0 16px}.ledger h2{font-size:18px;margin:0}</style>
