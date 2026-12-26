<script setup>
import {ref,onMounted} from 'vue'
import {UiButton,UiDialog} from '../ui'
import {http} from '../../lib/http'
import './integration.css'
const items=ref([]),busy=ref(false),error=ref(''),notice=ref(''),decision=ref(null)
async function load(){
 try{items.value=(await http.get('/workflow-reviews')).data.items}
 catch(e){items.value=[];if(e.response?.status!==404)error.value='待复核事项读取失败，请刷新。'}
}
async function send(){
 const {row,approve}=decision.value
 busy.value=true;error.value='';notice.value=''
 try{
   await http.post('/workflow-reviews/'+row.id+'/decision',{revision:row.revision,approve})
   notice.value=approve?'复核通过，可到运行记录核对结果。':'已退回，没有写入。'
 }catch{error.value='复核未确认，请检查是否超时或原单已变化。'}
 finally{decision.value=null;await load();busy.value=false}
}
onMounted(load)
</script>
<template>
<div class="work" v-if="items.length||notice||error">
 <div class="box">
  <div class="bar"><h2>工作流复核</h2><UiButton @click="load">刷新待复核</UiButton></div>
  <p role="alert" v-if="error">{{error}}</p><p v-if="notice" role="status">{{notice}}</p>
  <article v-for="r in items" :key="r.id">
   <template v-if="r.kind==='ticket'">
    <h3>{{r.preview.target}} · 工单 {{r.number}}</h3>
    <p>客户来信 · {{r.preview.question}}</p>
    <p>内部建议 · {{r.preview.suggestion}}</p>
    <p>依据 · {{r.preview.reference}}</p>
   </template>
   <p v-else>单据 {{r.number}} · 费用 {{r.preview.amount}} 元 · 限额 {{r.preview.standard??'待核对'}} · 超额 {{r.preview.excess_amount??'待核对'}} 元 · {{r.preview.reason}}</p>
   <div class="bar"><small>{{new Date(r.expires).toLocaleString('zh-CN')}} 前处理</small>
    <UiButton @click="decision={row:r,approve:false}">退回</UiButton>
    <UiButton variant="primary" @click="decision={row:r,approve:true}">{{r.kind==='ticket'?'同意写入内部备注':'确认已复核'}}</UiButton></div>
  </article>
 </div>
 <UiDialog v-if="decision" :model-value="true" title="确认复核结果" :busy="busy" @close="decision=null">
   {{!decision.approve?'退回后本次流程结束，不写入。':decision.row.kind==='ticket'?'将建议写回工单 '+decision.row.number+'，仅客服可见。':'仅记录复核意见，请回原系统审批。'}}
   <template #footer><UiButton @click="decision=null">取消</UiButton><UiButton :disabled="busy" variant="primary" @click="send">确认复核</UiButton></template>
 </UiDialog>
</div>
</template>
