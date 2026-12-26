<script setup>
import {inject} from 'vue'
const departmentName=inject('integrationDepartmentName',key=>key)
import {ref,watch,onBeforeUnmount} from 'vue'
import {http} from '../../lib/http'
const props=defineProps({target:Object,operation:String,title:String})
const emit=defineEmits(['choose'])
const term=ref(''),items=ref([]),selected=ref(null),pending=ref(false),error=ref('')
const next=ref(null),offset=ref(0),searched=ref(false),input=ref()
let seq=0
function clear(){
 ++seq;items.value=[];selected.value=null;pending.value=false;error.value=''
 next.value=null;offset.value=0;searched.value=false
}
watch(()=>[props.target?.id,props.target?.revision,props.operation],()=>{clear();term.value=''})
watch(term,()=>{if(selected.value)emit('choose',null);clear()},{flush:'sync'})
onBeforeUnmount(()=>++seq)
async function search(cursor=0){
 const id=++seq
 pending.value=true;error.value='';items.value=[];searched.value=false
 try{
  const {data}=await http.post('/apps/http/lookup',{operation:props.operation,binding_id:props.target.id,query:term.value.trim(),cursor})
  if(id!==seq)return
  items.value=data.items;next.value=data.next_cursor;offset.value=cursor;searched.value=true
 }catch(e){if(id===seq)error.value=e.response?.data?.detail||'没有查到结果，请检查连接。'}
 finally{if(id===seq)pending.value=false}
}
function details(row){
 return [
  [props.operation==='odoo_product'?'物料编码':'规格',row.specification||row.spec],
  ['单位',row.unit],
  ['部门',departmentName(row.department)],
  ['来源',row.source||props.target?.name],
  ['说明',row.description!==row.unit?row.description:'']
 ].filter(([,v])=>v!=null&&v!=='').map(([k,v])=>k+'：'+v)
}
function closeResults(){
 if(!pending.value&&!searched.value)return
 clear()
 emit('choose',null)
 input.value?.focus()
}
function help(){
 const text=['请管理员协助开通目录查找','系统：'+(props.target?.name||'待选择'),
  '业务：'+(props.title||'待选择'),'请核对本部门权限、目录来源及商品规格和单位。'].join('\n')
 const url=URL.createObjectURL(new Blob([text],{type:'text/plain;charset=utf-8'}))
 const a=document.createElement('a');a.href=url;a.download='目录协助清单.txt';a.click()
 URL.revokeObjectURL(url)
}
function choose(row){
 selected.value=row;items.value=[];searched.value=false
 emit('choose',row)
 if(!row)input.value?.focus()
}
</script>
<template>
<section class="picker" v-if="target" @keydown.esc.stop.prevent="closeResults"><template v-if="target.config?.directories?.includes(operation)">
  <label>{{title}} · {{target.name}}<input ref="input" type="search" maxlength="80" v-model="term" :aria-label="title" @keydown.enter.prevent="search()" placeholder="输入名称或单号"></label>
  <button type="button" :disabled="pending" @click="search()">查找</button>
  <small v-if="operation.startsWith('doli_')">每页从对方读取 10 条，再在本页匹配名称。</small>
  <p v-if="pending" role="status">正在查找，只读取已授权的内容…</p>
  <p v-if="error" role="alert">{{error}}</p>
  <p v-if="selected" role="status" class="selection"><b>已选 {{selected.label}}</b><small v-for="text in details(selected)" :key="text">{{text}}</small><button type="button" @click="choose(null)">取消选择</button></p>
  <template v-if="searched">
    <small v-if="items.length">请核对来源和规格。按 Esc 可返回搜索框。</small>
    <button type="button" class="option" v-for="row in items" :key="row.ref" @click="choose(row)">
      <strong>{{row.label}}</strong><small>{{details(row).join(" · ")}}</small>
    </button>
    <p v-if="!items.length">本页没有匹配项，请换关键词或翻页。</p>
    <button v-if="offset" type="button" @click="search(offset-10)">上一页</button>
    <button v-if="next!==null" type="button" @click="search(next)">下一页</button>
  </template>
 </template>
 <template v-else>
  <p>当前系统尚未开通此目录查找，请管理员核对授权和目录资料。</p>
  <button type="button" @click="help">下载协助清单</button>
 </template>
</section>
</template>
<style scoped>
.picker{padding:12px;background:var(--surface-1);border:1px solid var(--line);border-radius:10px;margin:12px 0}
.selection{overflow-wrap:anywhere;line-height:1.6}.selection b{display:block;margin-bottom:5px}
.picker label,.option,.picker small,.picker .selection b{display:block;line-height:1.6}.option{width:100%;text-align:left;white-space:normal;overflow-wrap:anywhere}
.picker button,.picker input{min-height:44px;margin:5px 6px 5px 0}
</style>

