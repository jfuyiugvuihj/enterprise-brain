<script setup>
import {ref,onMounted} from 'vue'
import {UiButton,UiDialog} from '../ui'
import {http} from '../../lib/http'
const {row}=defineProps({row:Object})
const emit=defineEmits(['close','edit','start'])
const deps=ref(null),confirm=ref(false),busy=ref(false),error=ref('')
const path='/apps/connections/'+row.binding_id
onMounted(async()=>{
  try{deps.value=(await http.get(path+'/dependencies')).data.items}
  catch{error.value='无法读取依赖，请返回列表重新打开。'}
})
async function pause(){
  busy.value=true
  try{await http.post(path+'/pause',{expected_revision:row.revision});emit('close','连接已暂停')}
  catch{error.value='暂停状态未确认，请返回列表核对。'}finally{busy.value=false}
}
</script>
<template>
<UiDialog :model-value="true" :busy="busy" :title="confirm?'暂停连接？':'连接详情'" @close="emit('close')">
  <div class="work">
    <h3>{{row.name}} · {{row.department}}</h3><p>{{row.target}}</p>
    <p v-if="row.active_revision && row.active_revision!==row.revision">当前生效：{{row.active_name}}，第 {{row.active_revision}} 版。上方为新草稿。</p>
    <p v-if="row.resource">授权资源　{{row.resource.label}}</p>
    <p>保存版本 {{row.revision}}　·　凭据已保存，不可回显</p>
    <h4>关联流程</h4>
    <p v-if="error" role="alert">{{error}}</p><p v-else-if="!deps">正在核对…</p>
    <template v-else><p v-if="!deps.length">尚无已启用的流程</p><p v-for="item in deps" :key="item.id">{{item.title}} · 第 {{item.version}} 版</p></template>
    <p v-if="confirm">暂停后，依赖此连接的流程将无法继续读取或写入。已写入的结果会保留。</p>
    <UiButton v-else-if="row.state==='active'" :disabled="!deps" @click="confirm=true">暂停连接</UiButton>
  </div>
  <template #footer>
    <template v-if="confirm"><UiButton @click="confirm=false">取消</UiButton><UiButton variant="primary" :disabled="busy" @click="pause">确认暂停</UiButton></template>
    <template v-else><UiButton @click="emit('close')">返回列表</UiButton><UiButton @click="emit('edit',row)">编辑连接</UiButton>
    <UiButton v-if="row.active_revision===row.revision" variant="primary" @click="emit('start',row)">{{['directory','nextcloud'].includes(row.kind)?'管理目录同步':'用此连接建流程'}}</UiButton></template>
  </template>
</UiDialog>
</template>
