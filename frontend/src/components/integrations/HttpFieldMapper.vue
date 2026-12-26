<script setup>
import {label,types} from './httpTemplates'
import {ref,computed,watch} from 'vue'
import {recommend,issueFor,visibleValue} from './fieldAdvice'
const props=defineProps({modelValue:Array,sources:Array,binding:String,approvedMappings:{type:Array,default:()=>[]}})
const emit=defineEmits(['update:modelValue'])
const modes={fixed:'固定业务代码',copy:'原样保留',subtract:'减去',add:'加上',multiply:'乘以',divide:'除以',scale:'换算单位',date:'转换时区',enum:'替换选项'}
const binary=m=>['subtract','add','multiply','divide'].includes(m)
const hint=ref('')
const previous=ref(null),pendingOnly=ref(false),base=ref(),lastRows=ref({})
const copy=x=>JSON.parse(JSON.stringify(x))
watch(()=>props.binding,()=>{
 base.value=copy(props.modelValue)
 previous.value=null
 lastRows.value={}
 hint.value=''
 pendingOnly.value=false
},{immediate:true})
const advice=computed(()=>props.modelValue.map(r=>recommend(r,props.sources,props.approvedMappings)))
const issues=computed(()=>props.modelValue.map(r=>issueFor(r,props.sources)))
const candidates=computed(()=>props.modelValue.flatMap((r,i)=>!r.from&&!r.args&&advice.value[i].pick&&
 props.modelValue.filter(other=>other.to===r.to).length===1?[i]:[]))
function batch(){
 if(!candidates.value.length)return
 const indexes=candidates.value
 const rows=props.modelValue.map((row,i)=>{
   if(!indexes.includes(i))return row
   lastRows.value[i]=copy(row)
   return {...row,from:advice.value[i].pick.path,op:'copy'}
 })
 change(rows)
 hint.value='已对应 '+indexes.length+' 项，未覆盖手动设置。请在预演中核对实际值。'
}
function reset(){
 if(!window.confirm('恢复到打开本步骤时的字段对应？当前修改可撤销。'))return
 change(copy(base.value))
 pendingOnly.value=false
 lastRows.value={}
 hint.value='已恢复本步骤的原始字段对应。'
}
function undoRow(i){
 const row=lastRows.value[i]
 if(!row)return
 change(props.modelValue.map((r,j)=>i===j?row:r))
 delete lastRows.value[i]
 hint.value='已撤销该行对应。'
}
function change(rows){
 if(rows.length!==props.modelValue.length){lastRows.value={};pendingOnly.value=false}
 previous.value=copy(props.modelValue)
 emit('update:modelValue',rows)
}
function patch(i,item){hint.value='';lastRows.value[i]=copy(props.modelValue[i]);change(props.modelValue.map((r,n)=>i===n?item:r))}
function source(r){return r.args?.[0]||r.from||''}
function setMode(i,r,m,a=source(r),b=r.args?.[1]||''){
 const item={to:r.to,type:r.type,required:r.required,op:m}
 for(const k of ["label","unit","level","default","code","currency"])if(r[k]!==undefined)item[k]=r[k]
 if(binary(m))item.args=[a,b];else item.from=a
 if(m==='scale')item.factor=r.factor||''
 if(m==='date')item.timezone=r.timezone||'Asia/Shanghai'
 if(m==='fixed')item.options={value:''}
 if(m==='enum')item.options=r.op==='enum'?r.options:{}
 patch(i,item)
}
function suggest(i,r){
 const {pick,reason,issue}=recommend(r,props.sources,props.approvedMappings)
 if(!pick){hint.value=issue;return}
 setMode(i,r,'copy',pick.path)
 hint.value=reason+'请在预演中核对实际值。'
}
function sourceText(r){
 const s=props.sources.find(s=>s.path===source(r))
 return s ? (s.label||label(s.path))+' · '+visibleValue(s) : '尚未选择'
}
function preview(r){
 if(issueFor(r,props.sources))return '待核对'
 if(r.op==='fixed')return r.options.value
 const src=props.sources.find(s=>s.path===source(r)),second=props.sources.find(s=>s.path===r.args?.[1])
 if((src?.level||1)>1||(second?.level||1)>1)return '已隐藏，请在授权预演中核对'
 const a=src?.value,b=second?.value
 if(r.op==='enum'&&a!=null&&!Object.hasOwn(r.options,a))return '暂无对应选项'
 if(a==null||binary(r.op)&&b==null)return '待预演'
 const x={subtract:()=>a-b,add:()=>Number(a)+Number(b),multiply:()=>a*b,divide:()=>b?a/b:'请核对除数',scale:()=>a*r.factor,enum:()=>r.options[a],date:()=>'待预演'}
 return x[r.op]?.()??a
}
</script>
<template>
<section @input="hint=''">
 <div class="line"><b>字段对应</b><button @click="change([...modelValue,{to:'body.',from:'',type:'string',required:true}])">＋ 添加字段</button>
 <button v-if="previous" @click="emit('update:modelValue',previous);previous=null;lastRows={};hint=''">撤销修改</button></div>
 <div v-if="modelValue.length" class="line">
  <button type="button" :disabled="!candidates.length" @click="batch">匹配无歧义项（{{candidates.length}}）</button>
  <label><input v-model="pendingOnly" type="checkbox">仅看待核对（{{issues.filter(Boolean).length}}）</label>
  <button type="button" @click="reset">重置本步</button>
 </div>
 <p v-if="pendingOnly&&!issues.some(Boolean)">没有待核对的字段。取消筛选可查看全部。</p>
 <p role="status" v-if="hint">{{hint}}</p>
 <div class="pair" v-for="(r,i) in modelValue" :key="i" v-show="!pendingOnly||issues[i]">
  <label v-if="r.op==='fixed'">{{['body.socid','body.vals_list[0].partner_id'].includes(r.to)?'供应商编号':'固定业务代码'}}<input maxlength="48" v-model="r.options.value" placeholder="字段名称或业务代码"></label>
  <label v-else>来源内容<select :value="source(r)" @change="setMode(i,r,r.op||'copy',$event.target.value)"><option value="">请选择</option><option v-for="s in sources" :value="s.path" :key="s.path">{{s.label||label(s.path)}} · {{visibleValue(s)}}</option></select></label>
  <label>处理方式<select :value="r.op||'copy'" @change="setMode(i,r,$event.target.value)"><option v-for="(v,k) in modes" :value="k" :key="k">{{v}}</option></select>
   <select v-if="binary(r.op)" aria-label="第二个数量" :value="r.args[1]" @change="setMode(i,r,r.op,source(r),$event.target.value)"><option value="">请选择</option><option v-for="s in sources" :value="s.path" :key="s.path">{{s.label||label(s.path)}} · {{visibleValue(s)}}</option></select>
   <input v-if="r.op==='scale'" aria-label="换算倍数" v-model="r.factor" placeholder="请填写已核实的倍数">
   <input v-if="r.op==='date'" aria-label="目标时区" v-model="r.timezone">
   <span v-if="r.op==='enum'&&r.to.endsWith('.product_id')">物料编码对应商品编号，例如 0018=1</span>
   <input v-if="r.op==='enum'" placeholder="A=已办,B=待办" :value="Object.entries(r.options).map(x=>x.join('=')).join(',')" @change="r.options=Object.fromEntries($event.target.value.split(',').map(x=>x.split('=')))">
  </label>
  <div><small>对方需要 {{r.required?'· 必填':''}}</small><br><b>{{r.label||label(r.to)}}</b> <small>{{r.unit}}</small> <div class="flow">
    <span>来源 · {{sourceText(r)}}</span>
    <span>处理 · {{modes[r.op||'copy']}}</span>
    <output aria-label="接收结果">→ {{preview(r)}}</output>
   </div>
   <small v-if="issues[i]" class="advice">{{!source(r)&&advice[i].issue&&(!r.op||r.op==='copy')?advice[i].issue:issues[i]}}</small>
   <small v-else-if="advice[i].pick?.path===source(r)" class="advice">{{advice[i].reason}}</small><small v-else-if="!source(r)&&advice[i].issue" class="advice">{{advice[i].issue}}</small>
   <button type="button" v-if="lastRows[i]" @click="undoRow(i)">撤销此行</button></div>
  <details><summary>字段设置</summary><label>接收字段<input v-model="r.to" placeholder="body.sku"><small>明细首行可写 body.lines[0].qty，按顺序从 0 开始。</small></label>
   <label>业务编码<input v-model="r.code" placeholder="仅填写已核实的业务编码"></label><label>中文别名<input v-model="r.label" :placeholder="label(r.to)"></label>
   <label>币种（金额字段）<input v-model="r.currency" placeholder="例如 CNY"></label><label>单位<input :value="r.unit||''" @input="patch(i,{...r,unit:$event.target.value})" placeholder="件、元"></label>
   <label>可见级别<select :value="r.level||1" @change="r.level=Number($event.target.value)"><option v-for="n in 3" :key="n" :value="n">{{n}} 级</option></select></label>
   <label>类型<select v-model="r.type"><option v-for="(v,k) in types" :key="k" :value="k">{{v}}</option></select></label>
   <label><input type="checkbox" v-model="r.required">必填</label><label v-if="r.default!==undefined">字段缺失时使用<input v-model="r.default" placeholder="默认内容"></label>
   <button @click="r.default===undefined?patch(i,{...r,default:''}):patch(i,Object.fromEntries(Object.entries(r).filter(([k])=>k!=='default')))">{{r.default===undefined?'设置默认值':'移除默认值'}}</button>
   <button @click="suggest(i,r)">推荐匹配</button>
   <button @click="change(modelValue.filter((_,n)=>i!==n))">不发送</button>
  </details>
 </div>
</section>
</template>

<style scoped>
.flow{display:grid;gap:4px;overflow-wrap:anywhere;line-height:1.5}.flow output{font-weight:600}.advice{display:block;margin:5px 0;color:var(--text-2);line-height:1.55}
</style>



