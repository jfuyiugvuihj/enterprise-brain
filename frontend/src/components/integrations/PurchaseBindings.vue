<script setup>
import {inject} from 'vue'
const departmentName=inject('integrationDepartmentName',key=>key)
import {computed,ref,watch} from 'vue'
import BusinessPicker from './BusinessPicker.vue'
const props=defineProps({op:Object,targets:Array})
const emit=defineEmits(['changed'])
const find=(...keys)=>props.op?.inputs.find(r=>keys.includes(r.to))
const vendor=computed(()=>find('body.socid','body.vals_list[0].partner_id'))
const pricing=computed(()=>find('body.lines[0].subprice','body.vals_list[0].order_line[0][2].price_unit'))
const lookup=computed(()=>vendor.value?.to==='body.socid'?'doli_supplier':'odoo_supplier')
const choices=computed(()=>props.targets.filter(t=>t.config.directories?.includes(lookup.value)&&t.config.permissions.some(r=>r.write&&r.path===props.op.path)))
const directory=ref(''),sku=ref(''),issue=ref(''),item=ref()
const vendorLabel=ref(''),pairNames=ref({})
function chooseItem(row){
 item.value=row;sku.value=''
}
const current=computed(()=>choices.value.find(t=>t.id===directory.value))
const approved=computed(()=>current.value?.config.permissions.find(r=>r.write&&r.path===props.op.path)?.constants?.[pricing.value?.to])
function selectDirectory(e){
 const next=e.target.value
 if(next===directory.value)return
 if((vendor.value.options.value||Object.keys(products.value?.options||{}).length)&&
  !window.confirm('更换采购系统后，需要重新选择供应商、商品和报价。是否继续？')){
   e.target.value=directory.value
   return
 }
 directory.value=next
 vendor.value.options.value=''
 if(pricing.value.op==='fixed')pricing.value.options.value=''
 if(products.value)products.value.options={}
 props.op.binding_id=''
 emit('changed')
}
const products=computed(()=>props.op?.inputs.find(r=>r.op==='enum'&&r.to.endsWith('.product_id')))
watch(choices,rows=>{
 const bound=rows.find(t=>t.id===props.op.binding_id)
 if(bound)directory.value=bound.id
 else if(!rows.some(t=>t.id===directory.value))directory.value=rows.length===1?rows[0].id:''
},{immediate:true})
watch(directory,()=>{chooseItem(null);issue.value='';vendorLabel.value='';pairNames.value={}})
function supplier(row){
 const rule=current.value.config.permissions.find(r=>r.write&&r.path===props.op.path)
 const fixed=rule.constants?.[vendor.value.to]
 issue.value='';vendorLabel.value=row?.label||''
 if(row&&fixed!==row.ref){
  issue.value='此供应商不在当前写入授权内。请联系接口管理员重新授权。'
  vendor.value.options.value=''
 }else vendor.value.options.value=row?.ref||''
 emit('changed')
}
function bind(){
 if(!item.value||!sku.value||['__proto__','constructor','prototype'].includes(sku.value))return
 const old=products.value.options[sku.value]
 if(old&&old!==item.value.ref&&!window.confirm('该物料已经有对应商品。确定改为“'+item.value.label+'”并重新预演吗？'))return
 pairNames.value[sku.value]=item.value.label
 products.value.options={...products.value.options,[sku.value]:item.value.ref}
 emit('changed')
 sku.value=''
}
function setPrice(){
 const r=pricing.value
 delete r.from
 Object.assign(r,{op:'fixed',options:{value:''},label:'已核准采购单价'})
 emit('changed')
}
</script>
<template>
<article v-if="vendor?.op==='fixed'&&pricing&&(!current?.config.quote_codes?.length||products)">
 <template v-if="!current?.config.quote_codes?.length">
 <h3>核对供应商和报价</h3>
 <label v-if="choices.length>1">采购软件<select :value="directory" @change="selectDirectory"><option value="">请选择</option><option v-for="t in choices" :key="t.id" :value="t.id">{{t.name}} · {{departmentName(t.department)}}</option></select></label>
 <BusinessPicker v-if="current" :key="current.id" :target="current" :operation="lookup" title="查找供应商" @choose="supplier"/>
 <p v-else-if="!choices.length">还没有开通供应商目录。请让接口管理员绑定供应商并申请授权。</p>
 <p v-if="vendor.options.value">已选供应商{{vendorLabel?'“'+vendorLabel+'”':''}}，预演时将从授权目录核实名称。</p>
 <p v-if="issue" role="alert">{{issue}}</p>
 <template v-if="pricing.op==='fixed'">
  <label>已核准采购单价<input type="number" min="0.01" step="0.01" :value="pricing.options.value" @input="pricing.options.value=$event.target.value;emit('changed')"></label>
  <button type="button" v-if="approved&&pricing.options.value!==approved" @click="pricing.options.value=approved;emit('changed')">采用已核准单价 {{approved}}</button>
  <small class="quote-hint">按采购系统的币种和计量单位填写。单价变更后，需要重新授权。</small>
 </template>
 <p v-else role="alert">旧模板引用销售价，请核实实际报价。<button @click="setPrice">改用采购报价</button></p>
 </template>
 <template v-if="products&&current?.config.directories?.includes('odoo_product')">
  <h3>核对采购商品</h3>
  <BusinessPicker :target="current" operation="odoo_product" title="查找采购商品" @choose="chooseItem"/>
  <p v-if="item?.specification&&item.specification.length<=48">两个系统使用相同的物料编码吗？<button type="button" @click="sku=item.specification">沿用 {{item.specification}}</button></p>
  <label>销售系统物料编码<input v-model.trim="sku" maxlength="48" placeholder="编码不同请填写销售端编码，保留开头的零"></label>
  <button :disabled="!sku||!item" @click="bind">确认商品对应</button>
  <p v-for="k in Object.keys(products.options)" :key="k">销售物料 {{k}} → {{pairNames[k]||'已对应采购商品，预演时核对名称'}} <button type="button" @click="delete products.options[k];delete pairNames[k];emit('changed')">移除对应</button></p>
 </template>
</article>
</template>

<style scoped>
article button{min-height:42px;margin-block:5px}
.quote-hint{display:block;margin:8px 0 16px;line-height:1.65}
</style>
