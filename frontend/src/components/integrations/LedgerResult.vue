<script setup>
import {ref,computed,watch} from 'vue'
import {UiButton} from '../ui'
const props=defineProps({result:{type:Object,required:true}})
const page=ref(0)
const rows=computed(()=>props.result.rows.slice(page.value*10,page.value*10+10))
watch(()=>props.result,()=>page.value=0)
</script>
<template>
<div class="report">
  <p>{{result.department}} · {{result.source}} · {{result.start}} 至 {{result.end}}</p>
  <strong>{{result.total===null?'无可合计金额':result.total+' 元'}}　共 {{result.count}} 笔</strong>
  <p>数据截至 {{new Date(result.as_of).toLocaleString('zh-CN',{hour12:false})}}。金额按人民币核对，空值不计入金额。</p>
  <table v-if="rows.length">
    <thead><tr><th>业务日期</th><th>金额（元）</th><th>笔数</th></tr></thead>
    <tbody><tr v-for="r in rows" :key="r.date"><td>{{r.date}}</td><td>{{r.amount??'无金额'}}</td><td>{{r.count}}</td></tr></tbody>
  </table>
  <div class="bar" v-if="result.rows.length>10">
    <UiButton :disabled="!page" @click="page--">上一页</UiButton>
    {{page+1}} / {{Math.ceil(result.rows.length/10)}}
    <UiButton :disabled="(page+1)*10>=result.rows.length" @click="page++">下一页</UiButton>
  </div>
</div>
</template>
<style scoped>
.report{margin:16px 0;border-radius:12px;padding:14px;background:var(--bg-panel-2)}
strong{font-size:18px}table{width:100%;border-collapse:collapse;table-layout:fixed}
td,th{text-align:right;padding:8px 2px;border-bottom:1px solid var(--line)}
td:first-child,th:first-child{text-align:left;width:38%}td:last-child,th:last-child{width:18%}
</style>
