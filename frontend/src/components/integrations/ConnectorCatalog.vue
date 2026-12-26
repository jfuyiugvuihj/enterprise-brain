<script setup>
import { ref, computed, onMounted } from 'vue'
import { http } from '../../lib/http'
import { UiButton, UiDialog } from '../ui'
import './integration.css'
const packages=ref([]), term=ref(''), action=ref(null), busy=ref(false), error=ref(''), message=ref('')
const filtered=computed(()=>packages.value.filter(r=>r.name.toLowerCase().includes(term.value.trim().toLowerCase())))
async function load(){
  busy.value=true
  error.value=''
  try {
    const {data}=await http.get('/apps/packages')
    packages.value=data.items.filter(i=>i.version==='1.1').map(i=>{
      const versions=data.items.filter(v=>v.code===i.code)
      return {...i,versions,selected:i.installed?.version || versions.at(-1).version}
    })
  } catch(e){ error.value=e.response?.data?.detail || '本地目录暂不可用' }
  finally{busy.value=false}
}
function choose(row,enabled){
  action.value={row,enabled,verb:!enabled?'停用':!row.installed?'安装':row.selected===row.installed.version?'启用':row.selected>row.installed.version?'升级':'恢复旧版'}
}
async function save(){
  const {row,enabled,verb}=action.value
  busy.value=true
  error.value=message.value=''
  action.value=null
  try {
    await http.post('/apps/packages',{code:row.code,version:enabled?row.selected:row.installed.version,enabled,revision:row.installed?.revision||0})
    message.value=row.name+'已'+verb
    await load()
  } catch(e){error.value=e.response?.data?.detail || '未确认操作，请刷新。'}
  finally{busy.value=false}
}
onMounted(load)
</script>
<template>
<section class="work boxwrap">
  <div class="box">
    <div class="bar"><h2>离线连接器</h2><UiButton :disabled="busy" @click="load">刷新</UiButton></div>
    <p>从本机已校验的组件安装版本策略。还需配置来源与应用权限。停用后，该连接器下的流程会停止处理新请求。</p>
    <input type="search" v-model="term" aria-label="搜索连接器" placeholder="搜索连接器">
    <p role="alert" v-if="error">{{error}}</p><p v-else-if="busy||message" role="status">{{busy?'正在核对…':message}}</p>
    <p v-if="!busy&&!filtered.length">没有匹配的连接器。</p>
    <article v-for="row in filtered" :key="row.code" class="bar">
      <div><strong>{{row.name}}</strong>　<span :class="{live:row.installed?.enabled}">{{row.installed?(row.installed.enabled?'已启用 ':'已停用 ')+row.installed.version:'未安装'}}</span>
        <p>{{row.permissions}}</p><small>{{row.description}} · 本机接口第 1 版</small></div>
      <div class="bar">
        <select :aria-label="row.name+'版本'" v-model="row.selected">
          <option v-for="v in row.versions" :key="v.version" :value="v.version">{{v.version}} · 最多 {{v.limit}} {{row.code==='ticket'?'字':row.code==='expense'?'元':'天'}}</option>
        </select>
        <UiButton v-if="!row.installed?.enabled||row.selected!==row.installed.version" variant="primary" :disabled="busy" @click="choose(row,true)">{{!row.installed?'安装':row.selected===row.installed.version?'启用':row.selected>row.installed.version?'升级':'恢复旧版'}}</UiButton>
        <UiButton v-if="row.installed?.enabled" :disabled="busy" @click="choose(row,false)">停用</UiButton>
      </div>
    </article>
  </div>
  <UiDialog :model-value="!!action" :title="action?.verb+'连接器？'" @close="action=null">
    <p>{{action?.row.name}} · {{action?.enabled?action.row.selected:action?.row.installed.version}}</p>
    <p>{{action?.enabled?action.row.permissions:'受影响的助手和流程将暂不可用。已写入的单据保持不变。'}}</p>
    <template #footer><UiButton @click="action=null">取消</UiButton><UiButton variant="primary" @click="save">确认{{action?.verb}}</UiButton></template>
  </UiDialog>
</section>
</template>
<style scoped>
article{border-top:1px solid var(--line);padding:16px 0}
h2{margin:0;font-size:18px}
</style>
