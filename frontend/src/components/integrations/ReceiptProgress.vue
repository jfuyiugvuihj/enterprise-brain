<script setup>
import {computed,ref} from 'vue'
import {receiptSteps,reconciliationText} from './receiptSteps'
const props=defineProps({detail:Object,reviewable:Boolean})
defineEmits(['inspect','refresh'])
function download(){
 const data=new Blob(['\uFEFF'+reconciliationText(props.detail)],{type:'text/plain;charset=utf-8'})
 const link=document.createElement('a')
 link.href=URL.createObjectURL(data)
 link.download='人工核对清单.txt'
 link.click()
 setTimeout(()=>URL.revokeObjectURL(link.href),1000)
}
const rows=computed(()=>receiptSteps(props.detail))
const pending=computed(()=>rows.value.find(r=>r.uncertain))
const order=computed(()=>props.detail.preview.values?.order?.number||props.detail.preview.values?.input?.number)
const notice=ref('')
async function copy(receipt){
 try{await navigator.clipboard.writeText(receipt);notice.value='已复制单号，请到对应软件查询。'}
 catch{notice.value='请选中上方单号复制，再到对应软件查询。'}
}
</script>
<template>
 <article v-if="rows.length" aria-label="发送进度" class="progress">
  <h3>发送进度 · 已确认 {{rows.filter(r=>r.completed).length}} / {{rows.length}}</h3>
  <ol>
   <li v-for="r in rows" :key="r.node">
    <div><b>{{r.title}}</b><span :class="{warn:r.uncertain}">{{r.status}}</span></div>
    <div v-if="r.completed">
     <span>接收方回执 {{r.receipt}}</span>
     <button type="button" @click="copy(r.receipt)">复制单号</button>
    </div>
   </li>
  </ol>
  <p v-if="notice" role="status">{{notice}}</p>
  <template v-if="detail.state==='sending'">
   <p role="status">正在等待接收方回复，请勿重复提交。</p>
   <button type="button" @click="$emit('refresh')">更新进度</button>
   <button v-if="pending?.canInspect&&reviewable" type="button" @click="$emit('inspect')">查询对方记录</button>
   <button v-else-if="pending" type="button" @click="download">下载人工核对清单</button>
  </template>
  <template v-else-if="pending">
   <p class="warn">请先核对「{{pending.title}}」的原单 {{order}}。已有回执的步骤不用重发。</p>
   <button v-if="pending.canInspect&&reviewable" type="button" @click="$emit('inspect')">查询对方记录</button>
   <p v-else>{{pending.canInspect?'请联系复核人查询对方记录。':'对方软件不支持在线查证，请将清单交给接收方管理员核对。'}}核实前请勿重新发起。</p>
   <button type="button" @click="download">下载人工核对清单</button>
  </template>
  <p v-else-if="detail.state==='waiting'&&rows.some(r=>r.completed)">请核对剩余步骤。复核后只会继续还没有回执的操作。</p>
  <template v-else-if="['returned','changed'].includes(detail.state)&&rows.some(r=>r.completed)">
   <p class="warn">{{detail.state==='returned'?'剩余步骤已退回':'原单有变化，剩余步骤已停止'}}。已确认的单据仍在接收方，不能自动撤回。请按回执逐项核对，只处理差额。</p>
   <button type="button" @click="download">下载人工核对清单</button>
  </template>
  <p v-else-if="detail.state==='confirmed'">可在对应软件的单据列表中按回执编号查找。</p>
 </article>
</template>
<style scoped>
.progress ol{display:grid;gap:8px;padding:0;list-style:none}
.progress li{display:grid;gap:8px;border-top:1px solid var(--line);padding-top:12px}
.progress li div{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;overflow-wrap:anywhere}
.progress .warn{color:var(--warning-strong,#8d4e06)}
</style>
