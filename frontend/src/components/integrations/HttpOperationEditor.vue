<script setup>
import {inject} from 'vue'
const departmentName=inject('integrationDepartmentName',key=>key)
import HttpFieldMapper from './HttpFieldMapper.vue'
import HttpResponsePicker from './HttpResponsePicker.vue'
import {label} from './httpTemplates'
defineProps({op:Object,bindings:Array,sources:Array,approvedMappings:Array,index:Number,count:Number})
defineEmits(['remove','apply','move'])
</script>
<template>
 <article>
 <p v-if="op.source_plan">沿用已批准操作的第 {{op.source_revision}} 版。修改接口或换接收方需重新选择操作。</p>
 <div class="line"><strong>{{op.name}}</strong><small>{{op.write?'复核后写入':'只读查询'}}</small><button v-if="index>0" @click="$emit('move',-1)">上移</button><button v-if="index<count-1" @click="$emit('move',1)">下移</button><button v-if="count>1" @click="$emit('remove')">移除此步</button></div>
 <label>使用哪个系统<select :disabled="!!op.source_plan" :value="op.binding_id" @change="$emit('apply',$event.target.value)"><option value="">选择已批准的系统</option><option v-for="b in bindings" :key="b.id" :value="b.id">{{b.caption||b.name}} · {{departmentName(b.department)}}</option></select></label>
 <p v-if="op.binding_id&&!bindings.some(b=>b.id===op.binding_id)" role="alert">原系统的授权范围已不匹配，请重新选择系统。</p>
 <HttpFieldMapper :approved-mappings="approvedMappings" :binding="op.binding_id" v-model="op.inputs" :sources="sources"/>
 <p>取回 {{op.outputs.map(x=>(x.label||label(x.as))).join('、')||'尚未选择返回字段'}}</p>
 <details v-if="!op.source_plan"><summary>接口与返回字段 · 由接口管理员填写</summary>
 <div class="grid">
 <label>步骤名称<input v-model="op.name"></label><label>请求方式<select v-model="op.method" @change="op.write=op.method!=='GET'"><option v-for="m in ['GET','POST','PUT','PATCH']" :key="m">{{m}}</option></select></label>
 <label>固定路径<input v-model="op.path" placeholder="/api/orders/{number}"></label>
 <label>请求格式<select v-model="op.format"><option value="json">JSON</option><option value="form">表单</option></select></label>
 <label v-if="op.method==='POST'"><input type="checkbox" v-model="op.write">会修改对方数据</label>
 <label>业务成功字段<input v-model="op.success_path" placeholder="body.code"></label><label>成功值<input v-model="op.success_value" placeholder="OK"></label>
 <template v-if="op.method==='GET'"><label>下一页游标字段<input v-model="op.cursor_field" placeholder="body.next"></label><label>分页查询参数<input v-model="op.cursor_param" placeholder="cursor"></label></template>
 <template v-if="op.write"><label>查证路径<input v-model="op.verify_path"></label><label>防重复请求头<input v-model="op.idempotency_header" placeholder="Idempotency-Key"></label>
 <label>接收方记录路径（可选）<input v-model="op.record_path" placeholder="/records/{id}"></label>
 <label>查证时表示未登记的字段<input v-model="op.absent_field" placeholder="不填则禁止补发"></label><label>明确未登记的值<input v-model="op.absent_value" placeholder="例如 not_created"></label></template>
 </div>
 <HttpResponsePicker v-model="op.outputs" :binding="op.binding_id"/>
 </details>
 </article>
</template>
