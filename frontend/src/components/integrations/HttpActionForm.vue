<script setup>
defineProps({targets:Array,value:String,action:String,operations:Array})
defineEmits(['select','operation'])
</script>
<template>
<div class="http-options">
<label>内部备注写入后通知
 <select :value="value||''" @change="$emit('select',$event.target.value)">
   <option value="">不通知其他应用</option>
   <option v-for="x in targets" :key="x.binding_id" :value="x.binding_id">{{x.name}}</option>
 </select>
</label>
<label v-if="value">已批准的接口操作
 <select :value="action||''" @change="$emit('operation',$event.target.value)">
  <option value="">选择操作</option>
  <option v-for="op in operations" :key="op.id" :value="op.id">{{op.label}} · {{op.method}}</option>
 </select>
</label>
<p v-if="value&&!operations?.length" role="status">正在读取或没有可用操作。</p>
<p v-if="action">允许映射 {{Object.entries(operations?.find(o=>o.id===action)?.fields||{}).map(([k,v])=>k+' ← '+(v==='number'?'工单号':'已写入状态')).join('，')}}</p>
</div>
</template>
