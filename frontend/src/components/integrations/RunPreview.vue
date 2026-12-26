<script setup>
import {inject} from 'vue'
import {displayFields} from './canvasHttp'
const departmentName=inject('integrationDepartmentName',key=>key)
defineProps({trial:Object})
</script>
<template>
<div class="preview" v-if="trial">
 <h3>{{departmentName(trial.department)}} · 试运行通过</h3>
 <p v-if="trial.path?.reason">{{trial.path.reason}}本次没有写入。</p>
 <template v-if="trial.kind==='ticket'">
  <p>读取客户来信 → 查到依据 → 等待人工复核</p>
  <p>{{trial.result.suggestion}}</p><small>依据 · {{trial.result.reference}}</small>
  <p>正式运行并获批后才写入原单内部备注。本次没有写入。</p>
 </template>
 <template v-else-if="trial.kind==='ledger'">
  <p>{{trial.result.source}} → {{trial.result.count}} 笔，合计 <b>{{trial.result.total}} 元</b></p>
  <p v-for="row in trial.result.rows" :key="row.date">{{row.date}} · {{row.count}} 笔 · {{row.amount??'缺少金额'}}</p>
 </template>
 <p v-else-if="trial.kind==='directory'">{{trial.result.source}} → 发现 {{trial.result.count}} 份文件，本次未同步。</p>
 <p v-else-if="trial.kind==='expense'">报销 {{trial.result.amount}} 元，限额 {{trial.result.standard??'待核对'}}，超额 {{trial.result.excess_amount??'待核对'}}。{{trial.result.reason}}</p>
 <p v-if="trial.result.reviewer_name"><b>交给 {{trial.result.reviewer_name}} 复核</b> · 按本次报销的 {{trial.result.amount}} 元匹配。</p>
 <template v-if="trial.result.external">
  <h3>跨系统预演 · 未发送</h3>
  <p v-if="trial.result.external.alternate">本次办理 {{trial.result.external.alternate}}，没有执行主业务写入。</p>
  <p v-for="(v,k) in trial.result.external.merged" :key="k">业务结果 · {{k}}　{{v??'未提供'}}</p>
  <template v-if="trial.result.external.routing">
   <p><span v-if="trial.result.external.routing.net">未税 {{trial.result.external.routing.net}} 元，</span>交给 {{trial.result.external.routing.reviewer}} 复核。</p>
   <p>{{trial.result.external.routing.advice}}</p>
   <small v-for="c in trial.result.external.routing.citations" :key="c.filename">《{{c.filename}}》第 {{c.version}} 版</small>
  </template>
  <p v-for="(fields,id) in trial.result.external.values" :key="id">{{trial.result.external.labels[id]||'业务输入'}} · {{displayFields(fields)}}</p>
  <p v-if="!trial.result.external.writes.length">本次无需向接收方写入。</p>
  <p v-for="w in trial.result.external.writes" :key="w.node">{{w.system}} · {{w.operation}} · 待复核 {{displayFields(w.fields)}}</p>
 </template>
</div>
</template>
