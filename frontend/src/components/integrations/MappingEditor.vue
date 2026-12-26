<script setup>
import {computed, onMounted, ref, watch} from 'vue'
import {http} from '../../lib/http'
import {UiButton} from '../ui'
const props=defineProps({apps:Array,readOnly:Boolean})
const appId=ref(props.apps[0]?.app_id)
const app=computed(()=>props.apps.find(a=>a.app_id===appId.value))
const dept=ref('')
const id=ref('default')
const mappings=ref([])
const rows=ref([])
const converted=ref(null)
const busy=ref(false)
const notice=ref('')
const error=ref('')
const current=computed(()=>mappings.value.find(m=>m.connection_id===id.value))
const values=ref({})
const sample=ref('')
const defaults={amount_field:'money',unit:'yuan',type_field:'type',city_code:'市内交通',date_field:'date',date_format:'YYYY-MM-DD',currency_field:'currency'}
const fields={amount_field:'金额字段',type_field:'类别字段',city_code:'市内交通对应值',date_field:'日期字段',currency_field:'币种字段'}
function reset(saved){
  values.value={...defaults,...saved?.mapping}
  dept.value=saved?.department||app.value?.allowed_departments[0]||''
  const v=values.value
  sample.value=JSON.stringify({[v.amount_field]:v.unit==='fen'?16000:'160.00',[v.type_field]:v.city_code,
    [v.date_field]:v.date_format==='YYYYMMDD'?'20261223':'2026-12-23',...(v.currency_field?{[v.currency_field]:'CNY'}:{})},null,2)
  converted.value=null;error.value='';notice.value=''
}
watch([values,id,dept,sample],()=>{converted.value=null;notice.value='';error.value=''}, {deep:true,flush:'sync'})
const path=computed(()=>'/apps/'+appId.value+'/mappings')
async function load(){
  busy.value=true;error.value='';converted.value=null;mappings.value=[];rows.value=[]
  try{
    const {data}=await http.get(path.value,{params:{history:true}})
    rows.value=data.mappings
    const seen=new Set()
    mappings.value=rows.value.filter(r=>!seen.has(r.connection_id)&&seen.add(r.connection_id))
    id.value=mappings.value[0]?.connection_id||'default'
    reset(current.value)
  }catch{error.value='无法读取已保存的映射，请重新加载。'}
  finally{busy.value=false}
}
watch(appId,load)
onMounted(load)
async function send(action){
  error.value='';notice.value=''
  const preview=action==='preview'
  const payload={connection_id:id.value,department:dept.value,version:current.value?.version||0,
    mapping:{...values.value,currency_field:values.value.currency_field||null},enabled:action!=='stop'}
  if(action==='stop')payload.mapping={...current.value.mapping}
  try{payload.sample=payload.enabled?JSON.parse(sample.value):{}}catch{error.value='样例需要是有效的 JSON 对象。';return}
  if(!preview&&!confirm(action==='stop'?'停用后此连接将不再接收新费用。确认停用？':'确认保存并启用当前映射？'))return
  busy.value=true
  try{
    const {data}=await http.post(path.value+(preview?'/preview':''),payload)
    if(preview)converted.value=data.preview
    else{
      rows.value.unshift(data)
      mappings.value=[data,...mappings.value.filter(r=>r.connection_id!==data.connection_id)]
      reset(data)
      notice.value='第 '+data.version+' 版已'+(data.enabled?'启用':'停用')
    }
  }catch(e){error.value=typeof e.response?.data?.detail==='string'?e.response.data.detail:'保存结果未知，请重新载入核对。'}
  finally{busy.value=false}
}
</script>
<template>
  <div class="box">
    <div class="bar"><h2>市内交通费 · 事件映射</h2><UiButton :disabled="busy" @click="load">重新载入</UiButton></div>
    <p>将业务表单转为预审所需的字段。只接受人民币，结果由原系统按回执号查询。</p>
    <fieldset :disabled="busy||readOnly" class="fields">
      <label>业务应用<select v-model="appId"><option v-for="a in apps" :key="a.app_id" :value="a.app_id">{{a.app_name}}</option></select></label>
      <label>连接编号<input v-model.trim="id" list="connections" maxlength="128" @change="reset(current)"><datalist id="connections"><option v-for="r in mappings" :key="r.connection_id">{{r.connection_id}}</option></datalist></label>
      <label>授权部门<select v-model="dept" :disabled="!!current"><option v-for="d in app.allowed_departments" :key="d">{{d}}</option></select></label>
      <label v-for="(caption,k) in fields" :key="k">{{caption}}<input v-model.trim="values[k]" :placeholder="k==='currency_field'?'留空表示固定人民币':''"></label>
      <label>金额单位<select v-model="values.unit"><option value="yuan">元</option><option value="fen">分</option></select></label>
      <label>日期格式<select v-model="values.date_format"><option>YYYY-MM-DD</option><option>YYYYMMDD</option></select></label>
      <label>脱敏表单样例<textarea v-model="sample" rows="6" maxlength="2000"/></label>
      <div><strong>转换预览</strong><p v-if="converted" role="status">{{converted.expense_type}} · {{converted.amount}} 元 · {{converted.expense_date}}</p>
      <p v-else>预览只核对格式，不会创建单据。</p><p v-if="current">当前第 {{current.version}} 版 · {{current.enabled?'已启用':'已停用'}}</p></div>
    </fieldset>
    <p v-if="readOnly">当前应用配置只读。</p>
    <p v-if="error" role="alert">{{error}}</p><p v-if="notice" role="status">{{notice}}</p>
    <div class="bar">
      <UiButton :disabled="busy||readOnly" @click="send('preview')">预览映射</UiButton>
      <UiButton v-if="current?.enabled" :disabled="busy||readOnly" @click="send('stop')">停用连接</UiButton>
      <UiButton variant="primary" :disabled="busy||!converted||readOnly" @click="send('save')">保存并启用</UiButton>
    </div>
    <details v-if="current"><summary>应用历史版本</summary><p>载入后先预览，再保存为新版本。</p>
      <UiButton v-for="r in rows.filter(v=>v.connection_id===id)" :key="r.version" :disabled="busy" @click="reset(r)">载入第 {{r.version}} 版</UiButton>
    </details>
  </div>
</template>
