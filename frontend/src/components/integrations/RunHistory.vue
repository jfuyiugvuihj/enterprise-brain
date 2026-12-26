<script setup>
import {ref,onMounted,onUnmounted} from 'vue'
import {useRoute} from 'vue-router'
import {UiButton} from '../ui'
import {http} from '../../lib/http'
import RunDetails from './RunDetails.vue'
import './integration.css'
const route=useRoute()
const q=ref(''),rows=ref([]),error=ref(''),selected=ref(route.query.run||''),detail=ref(null)
function stepLabel(kind,step){
 return kind==='ticket'&&step==='核对结束，无需发送'?'内部备注已写入，无需向关联单据发送数据':step
}
const kinds={http:'跨系统业务',ledger:'经营汇总',ticket:'客服建议',directory:'资料同步',expense:'费用复核'}
let timer,seq=0
async function load(id=selected.value){
 const tick=++seq;clearTimeout(timer)
 if(selected.value!==id)detail.value=null
 selected.value=id;error.value=''
 try{
  const r=(await http.get('/apps/runs',{params:{q:q.value}})).data.items
  const d=id?(await http.get('/apps/runs/'+id)).data:null
  if(tick!==seq)return
  rows.value=r;detail.value=d
  if((d?[d]:r).some(x=>['working','queued','approved','sending','waiting','external'].includes(x.state)))timer=setTimeout(()=>load(),5000)
 }catch{error.value='无法读取记录，请刷新。';detail.value=null}
}
onMounted(()=>load())
onUnmounted(()=>{seq++;clearTimeout(timer)})
</script>
<template>
<section class="work">
 <div class="box">
  <div class="bar"><h2>运行记录</h2><input v-model.trim="q" type="search" placeholder="搜索工单号或业务单号" @keyup.enter="load('')"><UiButton @click="load('')">查询记录</UiButton></div>
  <p v-if="error" role="alert">{{error}}</p>
  <RunDetails v-if="detail" :row="detail" :kind-label="kinds[detail.kind]" :step-label="step=>stepLabel(detail.kind,step)" @reload="load()" @back="load('')"/>
  <template v-else>
   <p v-if="!rows.length">暂无匹配的执行记录。</p>
   <article v-for="r in rows" :key="r.id" class="bar">
    <div><b>{{kinds[r.kind]}} {{r.object_no}} · {{stepLabel(r.kind,r.step)}}</b><p>{{r.department}} · 第 {{r.version}} 版 · {{new Date(r.created_at).toLocaleString('zh-CN')}}</p></div>
    <UiButton @click="load(r.id)">查看过程</UiButton>
   </article>
  </template>
 </div>
</section>
</template>
