<script setup>
import {ref} from 'vue'
import {UiButton,UiDialog} from '../ui'
import {http} from '../../lib/http'
const props=defineProps({row:Object,kindLabel:String,stepLabel:{type:Function,default:step=>step}})
const emit=defineEmits(['back','reload'])
const error=ref(''),confirm=ref(false),busy=ref(false)
async function apply(op){
 if(busy.value)return
 busy.value=true;confirm.value=false;error.value=''
 try{await http.post('/apps/runs/'+props.row.id+'/'+op,{version:props.row.revision});emit('reload')}
 catch(e){const d=e.response?.data?.detail;error.value=typeof d==='string'?d:'请刷新后确认当前状态。'}
 finally{busy.value=false}
}
</script>
<template>
<article>
 <div class="bar"><h3>{{kindLabel}} · {{row.object_no?(row.kind==='ticket'?'工单 ':'业务单号 ')+row.object_no:row.department}} · {{stepLabel(row.step)}}</h3><UiButton @click="$emit('back')">返回记录</UiButton></div>
 <p>{{row.owner_name}} 发起 · 第 {{row.version}} 版</p>
 <ol><li v-for="s in row.steps" :key="s.at">{{new Date(s.at).toLocaleTimeString('zh-CN')}}　{{stepLabel(s.step)}} · {{s.actor}}</li></ol>
 <router-link v-if="row.http_review" :to="{name:'external-apps',query:{panel:'添加应用',review:row.http_review.review}}">{{row.http_review.state==='waiting'?'查看发送内容与复核':row.http_review.state==='complete'?'查看外部查询结果':'查看接收方记录'}}</router-link>
 <p v-if="row.reason">{{row.reason}}</p>
 <p v-if="row.state==='waiting'">请由 {{row.reviewer}} 从「待办事项」核对并决定。</p>
 <p v-if="row.result?.article_id">内部备注编号 {{row.result.article_id}}</p>
 <p v-if="row.result?.total">{{row.result.count}} 笔 · 合计 {{row.result.total}} 元</p>
 <p v-if="row.result?.amount">费用 {{row.result.amount}} 元 · {{row.result.reason}}</p>
 <p role="alert" v-if="error">{{error}}</p>
 <div class="bar">
   <UiButton @click="$emit('reload')">刷新结果</UiButton>
   <UiButton v-if="['queued','waiting','approved'].includes(row.state)" @click="confirm=true">取消运行</UiButton>
   <UiButton v-if="row.can_retry_notice" :disabled="busy" @click="confirm='retry-notice'">仅补发通知</UiButton>
   <UiButton :disabled="busy" v-if="row.state==='unknown'&&row.kind==='ticket'" @click="apply('reconcile')">只读查证原单</UiButton>
 </div>
 <UiDialog v-if="confirm==='retry-notice'" :model-value="true" title="仅补发通知？" @close="confirm=false">
  重新核对工单 {{row.object_no}} 和接收方记录。仅在确认未收到时发送单号和已写入状态，不会再次写入内部备注。
  <template #footer><UiButton @click="confirm=false">返回</UiButton><UiButton @click="apply('retry-notice')">确认补发</UiButton></template>
 </UiDialog>
 <UiDialog v-else-if="confirm" :model-value="true" title="取消运行？" @close="confirm=false">将停止尚未执行的步骤，原系统已发生的变更会保留。
  <template #footer><UiButton @click="confirm=false">返回</UiButton><UiButton @click="apply('cancel')">确认取消</UiButton></template>
 </UiDialog>
</article>
</template>
