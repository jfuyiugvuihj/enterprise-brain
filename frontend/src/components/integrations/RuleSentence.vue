<script setup>
import {computed} from 'vue'
const props=defineProps({rule:Object,fields:Array,steps:Array,readonly:Boolean,wholeOrder:Boolean})
const emit=defineEmits(['change'])
const operators={lt:'小于',le:'不大于',eq:'等于',ne:'不等于',ge:'不小于',gt:'大于'}
const fieldName=path=>props.fields.find(x=>x.path===path)?.label||'未选内容'
const sends=computed(()=>props.steps.filter(x=>x.write).map(x=>x.name).join('、'))
function patch(part){
 emit('change',{...props.rule,...part})
}
</script>
<template>
<article v-if="sends" class="rule">
  <h3>什么时候需要复核？</h3>
  <p v-if="wholeOrder">订购数量超过可用库存和未计入库存的补货时，按缺少的件数提交复核。库存充足的商品不采购。</p>
  <p v-else-if="rule.left">当「{{fieldName(rule.left)}}」{{operators[rule.op]}}「{{fieldName(rule.right)}}」时，提交复核。</p>
  <p v-else>每次发起都先交给另一位有权限的人员复核。</p>
  <div class="branches">
   <div><b>复核通过</b><br>{{wholeOrder?'按已核准的报价生成采购草稿':sends}}</div>
   <div><b>{{rule.left?'条件不满足或退回':'退回'}}</b><br>结束，不写入</div>
  </div>
  <details v-if="!readonly"><summary>调整判断条件</summary>
    <div class="grid">
      <label>当<select :value="rule.left||''" @change="emit('change',$event.target.value?{left:$event.target.value,op:'lt',right:''}:{})"><option value="">每次写入都复核</option><option v-for="s in fields" :key="s.path" :value="s.path">{{s.label}}</option></select></label>
      <template v-if="rule.left"><label>满足<select :value="rule.op" @change="patch({op:$event.target.value})"><option v-for="(v,k) in operators" :key="k" :value="k">{{v}}</option></select></label>
      <label>对比项<select :value="rule.right" @change="patch({right:$event.target.value})"><option value="">选择对比内容</option><option v-for="s in fields" :key="s.path" :value="s.path">{{s.label}}</option></select></label></template>
    </div>
  </details>
  <small>缺少判断依据时停止，请核对原单或补齐资料。</small>
</article>
</template>
<style scoped>
.branches{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(220px,100%),1fr));gap:10px;margin:12px 0}
.branches div{background:#eef5ff;color:#234d96;padding:12px;border-radius:8px}
.branches div+div{background:#f5f6fa;color:#465470}
summary{padding:10px 0}
</style>
