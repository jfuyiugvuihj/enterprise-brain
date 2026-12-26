<script setup>
import {ref} from 'vue'
import {portName,nodeLabel,skippedReason,insertionAdvice} from './graph'
import {fieldName} from './canvasHttp'
defineProps({plan:Object,graph:Object,selected:String,trace:Object,locked:Boolean})
defineEmits(['select','shift','insert'])
const folded=ref([]),inserting=ref('')
function fold(id){
 folded.value=folded.value.includes(id)?folded.value.filter(x=>x!==id):[...folded.value,id]
}
</script>
<template>
<ol class="steps">
  <li v-for="n in graph.nodes" :key="n.id">
    <button :class="{chosen:selected===n.id,visited:trace?.[n.id]}" @click="$emit('select',n.id)">{{nodeLabel(n,plan)}}</button>
    <small v-if="trace&&Object.keys(trace).length">{{trace[n.id]?.status||skippedReason(graph,trace,n.id)}}</small>
    <button type="button" v-if="graph.edges.some(e=>e[0]===n.id)" @click="fold(n.id)" :aria-expanded="!folded.includes(n.id)">{{folded.includes(n.id)?'展开去向':'收起去向'}}</button>
    <small v-if="n.operation&&graph.plan_revision">业务第 {{graph.plan_revision}} 版<span v-if="plan?.steps.find(s=>s.id===n.operation)?.source_revision"> · 来源操作第 {{plan.steps.find(s=>s.id===n.operation).source_revision}} 版</span></small>
    <small v-if="n.type==='http.alternate'">业务第 {{graph.alternate_revision}} 版</small>
    <div v-if="selected===n.id&&!locked" class="moves">
      <button type="button" @click="$emit('shift',n.id,-1)">上移</button>
      <button type="button" @click="$emit('shift',n.id,1)">下移</button>
      <button type="button" @click="inserting=inserting===n.id?'':n.id">{{inserting===n.id?'取消插入':'在这里加一步'}}</button>
      <template v-if="inserting===n.id">
        <small v-if="insertionAdvice(graph,n).reason">{{insertionAdvice(graph,n).reason}}</small>
        <button v-else @click="$emit('insert',n.id,insertionAdvice(graph,n).type);inserting=''">{{insertionAdvice(graph,n).label}}</button>
      </template>
      <small v-if="n.operation">使用字段　{{plan?.steps.find(s=>s.id===n.operation)?.inputs.map(r=>r.label||fieldName(r.to)).join('、')||'无需输入'}}</small>
    </div>
    <template v-if="!folded.includes(n.id)">
    <div v-for="[,port,target] in graph.edges.filter(e=>e[0]===n.id)" :key="port" :class="{taken:trace?.[n.id]?.port===port}">
      {{portName(n,port)}} → {{nodeLabel(graph.nodes.find(t=>t.id===target),plan)}}
    </div>
    </template>
  </li>
</ol>
</template>
<style scoped>
.steps .moves{display:flex;flex-wrap:wrap;gap:6px}
.steps .moves small{flex-basis:100%;line-height:1.6}
.steps button{min-height:42px;max-width:100%;white-space:normal;overflow-wrap:anywhere}
</style>
