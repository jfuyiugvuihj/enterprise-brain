<script setup>
import {computed,onMounted,ref,reactive} from 'vue'
import {UiButton,UiDialog} from '../ui'
import {http} from '../../lib/http'
const props=defineProps({apps:Array})
const emit=defineEmits(['close'])
const eligible=computed(()=>props.apps.filter(a=>a.enabled && ['approval','events'].every(x=>a.allowed_actions.includes(x))))
const form=reactive({app_id:eligible.value[0]?.app_id||'',department:'',company:1,database:'',name:'',city_code:'',trigger:'all',writeback:'sheet'})
const departments=computed(()=>eligible.value.find(a=>a.app_id===form.app_id)?.allowed_departments||[])
form.department=departments.value[0]||''
const code=ref(''),items=ref([]),error=ref(''),busy=ref(false),plugin=ref('')
async function update(action=''){
  if(busy.value)return
  busy.value=true;error.value=''
  try{
    if(action==='create')code.value=(await http.post('/apps/odoo',form)).data.code
    else if(action){await http.post('/apps/odoo/'+action+'/cancel');code.value=''}
    const data=(await http.get('/apps/odoo')).data
    items.value=data.items;plugin.value=data.plugin
    if(!items.value.some(x=>!x.handshake_at&&!x.expired&&!x.revoked))code.value=''
  }catch{error.value='请检查配对信息、应用授权和服务状态。'}
  finally{busy.value=false}
}
onMounted(()=>update())
</script>
<template>
<UiDialog :model-value="true" title="配对 Odoo 18" :busy="busy" @close="emit('close')">
  <div class="work pair">
    <p>插件 {{plugin}} · 人民币市内交通费预审</p>
    <p>在 Odoo 设置中查看当前公司与数据库。请先由 IT 配置内网证书和密钥引用。</p>
    <p v-if="!eligible.length">请先为费用应用授权预审和事件接入。</p>
    <form v-else-if="!code" @submit.prevent="update('create')">
      <label>费用应用<select v-model="form.app_id" @change="form.department=departments[0]||''"><option v-for="a in eligible" :key="a.app_id" :value="a.app_id">{{a.app_name}}</option></select></label>
      <label>部门<select v-model="form.department" required><option v-for="d in departments" :key="d">{{d}}</option></select></label>
      <label>公司名称<input v-model.trim="form.name" required /></label>
      <label>公司编号<input type="number" v-model.number="form.company" min="1" required /></label>
      <label>数据库标识<input v-model.trim="form.database" required placeholder="数据库 UUID" /></label>
      <label>交通类别内部编号<input v-model.trim="form.city_code" required /></label>
      <label>预审时机<select v-model="form.trigger"><option value="all">建单、修改和提交</option><option value="line">建单和修改</option><option value="submit">提交报表</option></select></label>
      <label>内部备注位置<select v-model="form.writeback"><option value="sheet">报表</option><option value="lines">费用明细</option><option value="both">报表和明细</option></select></label>
      <button class="issue" :disabled="busy">生成配对码</button>
    </form>
    <p v-else>将 <strong>{{code}}</strong> 填入 Odoo 当前公司设置并确认。有效期 5 分钟，关闭后不再显示。</p>
    <p v-if="error" role="alert">{{error}}</p>
    <article v-for="x in items" :key="x.id">
      <b>{{x.options.name}} / {{x.options.company}} · {{x.options.department}}</b>
      <p v-if="x.handshake_at">握手成功 · {{new Date(x.handshake_at).toLocaleString('zh-CN')}}</p>
      <p v-else-if="x.revoked||x.expired">{{x.revoked?'已取消':'已过期'}}</p>
      <UiButton v-else :disabled="busy" @click="update(x.id)">取消配对码</UiButton>
    </article>
  </div>
  <template #footer><UiButton @click="emit('close')">关闭</UiButton><UiButton :disabled="busy" @click="update()">刷新握手状态</UiButton></template>
</UiDialog>
</template>
<style scoped>
.pair form{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(210px,100%),1fr));gap:12px}
.pair label{display:grid;gap:5px;min-width:0}
.pair input,.pair select{width:100%;min-width:0}
.pair article{margin-top:14px;padding:10px;background:var(--bg-panel-2);border-radius:10px}
.issue{border:0;background:#215ceb;color:white;padding:10px;border-radius:8px;cursor:pointer}
</style>
