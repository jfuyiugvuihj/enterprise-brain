<script setup>
import {fieldName} from './canvasHttp'
import {types,portName,nodeLabel,connectionIssue} from './graph'
defineProps({plan:Object,node:Object,graph:Object})
defineEmits(['connect','remove'])
const hints={'ticket.received':'只读取所选组中的客户来信。','knowledge.ask':'用本次来信提问，只查已发布的资料版本。',
 condition:'有有效引用或费用超额时进入复核。','human.review':'复核人需要当前部门的审批权限。',
 'ticket.internal_note':'只向原工单写一条内部备注，客户不可见。','manual.stop':'停在这里，不写入外部系统。',
 'directory.verify':'不自动发布新资料。资料负责人需在知识助手发布页确认。','ledger.summary':'缺少金额的记录单独标记。'}
</script>
<template>
<aside>
 <h3>{{node?nodeLabel(node,plan):'步骤设置'}}</h3>
 <template v-if="node">
  <p v-if="node.input?.field==='over_limit'">费用超额、没有有效制度或预审要求人工核对时交给复核人。其他费用在这里结束。</p>
  <p v-else>{{hints[node.type]||'按所选连接授权执行。'}}</p>
  <template v-for="op in plan?.steps.filter(o=>o.id===node.operation)" :key="op.id">
   <p>{{op.write?'核对后写入':'只读查询'}}</p>
   <p v-for="m in op.inputs" :key="m.to">{{fieldName(m.label||m.to)}} ← {{m.op==='fixed'?'固定为 '+fieldName(m.options.value):(m.args||[m.from]).map(v=>v?.startsWith('input.')?'业务单号':(plan.steps.find(s=>s.id===v?.split('.')[0])?.name||'上一步')+' · '+fieldName(v?.split('.')[1])).join('、')}}</p>
  </template>
  <p v-if="graph.alternate_id&&node.type.startsWith('http.')">请在“安排后续步骤”更换业务，避免断开复核或汇合路径。</p>
  <template v-else>
  <label v-for="port in types[node.type].slice(1)" :key="port">{{portName(node,port)}}
   <select :value="graph.edges.find(e=>e[0]===node.id&&e[1]===port)?.[2]||''" @change="$emit('connect',node.id,port,$event.target.value)">
    <option value="">请选择下一步</option>
    <option v-for="x in graph.nodes.filter(x=>x.id!==node.id)" :key="x.id" :disabled="!!connectionIssue(graph,node.id,port,x.id)" :value="x.id">{{nodeLabel(x,plan)}}{{connectionIssue(graph,node.id,port,x.id)?' · '+connectionIssue(graph,node.id,port,x.id):''}}</option>
   </select>
  </label>
  <button class="remove" @click="$emit('remove',node.id)">删除此步骤</button>
  </template>
 </template>
 <p v-else>从步骤库添加步骤，选中后设置每个出口。</p>
</aside>
</template>
