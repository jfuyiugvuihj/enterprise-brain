<script setup>
import {computed, onMounted, ref} from 'vue'
import {Folder, RefreshCw} from 'lucide-vue-next'
import {UiButton, UiDialog} from '../ui'
import {http} from '../../lib/http'
import './integration.css'
import BusinessGuide from './BusinessGuide.vue'
const props=defineProps({guided:Boolean})
defineEmits(['back'])
const selected=ref(''),find=ref('')
const directory=computed(()=>items.value.find(x=>x.id===selected.value))
const names=computed(()=>items.value.filter(x=>[x.name,x.folder,x.department].join(' ').toLowerCase().includes(find.value.trim().toLowerCase())))
const shown=computed(()=>props.guided?(directory.value?[directory.value]:[]):items.value)
const blocked=computed(()=>!items.value.length?'请让系统管理员开通只读目录，指定使用部门和密级。':directory.value?.locked?'此目录需要重新授权，请先联系系统管理员。':'')
function choose(){
 active.value=query.value=notice.value=''
 page.value=1
}

const items = ref([])
const busy = ref('')
const target = ref(null)
const active = ref('')
const query = ref('')
const page = ref(1)
const error = ref('')
const notice = ref('')
const path = '/apps/directories'
const times = v => v ? new Date(v).toLocaleString('zh-CN',{hour12:false}) : '尚未检查'
const statuses = {ready:'已同步', missing:'已移出', blocked:'已隔离', changed:'正在更新'}
const current = computed(() => items.value.find(i => i.id === active.value))
const filtered = computed(() => {
  const value = query.value.trim().toLowerCase()
  return (current.value?.files || []).filter(f => (f.filename+' '+f.basename).toLowerCase().includes(value))
})
const pages = computed(() => Math.max(1, Math.ceil(filtered.value.length/8)))
const files = computed(() => filtered.value.slice((page.value-1)*8,page.value*8))
const count = item => item.files.filter(f => f.state==='ready').length
function toggle(id){
  active.value = active.value===id ? '' : id
  query.value = ''
  page.value = 1
}
async function request(item, action){
  if (busy.value) return
  busy.value = item?.id || '*'
  target.value = null
  notice.value = error.value = ''
  try {
    if (item) {
      const {data} = await http.post(path+'/'+item.id,{action, revision:item.revision},{timeout:180000})
      items.value = items.value.map(r => r.id===item.id ? data : r)
      if (!data.issue) notice.value = item.name + (action==='pause'?'已暂停，来源资料已停止提供。':'检查完成，可用 '+count(data)+' 份。')
    } else {
      items.value = (await http.get(path)).data.items
      if(!directory.value){selected.value='';choose()}
    }
    page.value = Math.min(page.value, pages.value)
  } catch(e){
    const detail = e.response?.data?.detail
    if(!item){items.value=[];selected.value='';choose()}
    error.value = typeof detail==='string' ? detail : '未取得确认，请刷新查看目录状态。'
  } finally { busy.value = '' }
}
onMounted(() => request())
</script>

<template>
  <section class="work dirs">
    <div class="box">
      <BusinessGuide v-if="guided" kind="directory" :step="!directory?0:directory.enabled&&!directory.issue?2:1" :blocked="blocked" :busy="!!busy" :failure="error" :department="directory?.department" @back="$emit('back')" @retry="request()"/>
      <div class="bar" v-if="!guided||items.length">
        <h2>只读目录</h2>
        <UiButton :disabled="!!busy" @click="request()"><RefreshCw :size="15"/> 刷新</UiButton>
      </div>
      <p>只同步目录第一层的 PDF、Word（DOCX）、TXT 和 Markdown 文件，单份最多 2 MB。不会改写原件。自动检查由服务器调度器执行。</p>
      <div v-if="guided&&items.length" class="fields">
        <label v-if="items.length>5">查找目录<input v-model="find" type="search" placeholder="按部门或目录名称查找" @input="selected='';choose()"></label>
        <label>选择要同步的目录<select v-model="selected" :disabled="!!busy" @change="choose">
          <option value="">{{names.length?'请选择目录':'没有匹配的目录'}}</option>
          <option v-for="x in names" :key="x.id" :value="x.id">{{x.name}} · {{x.department}} · {{x.classification}} 级</option>
        </select></label>
      </div>
      <p v-if="error&&!guided" role="alert">{{error}}</p>
      <p v-else-if="busy&&!guided" role="status">{{busy==='*'?'正在读取目录…':'正在处理，请稍候…'}}</p>
      <p v-else-if="notice" role="status">{{notice}}</p>
      <p v-else-if="!items.length&&!guided">尚未配置目录。请运维人员配置服务器只读目录或 Nextcloud 只读共享，并指定所属部门和密级。</p>
      <article v-for="item in shown" :key="item.id">
        <div class="bar">
          <strong><Folder :size="18"/> {{item.name}}{{item.cloud?" · Nextcloud":""}}</strong>
          <b :class="{live:item.enabled&&!item.issue}">{{item.locked?'需重新配置':busy===item.id?'处理中':item.enabled?(item.issue?'需处理':'已启用'):item.revision?'已暂停':'未启用'}}</b>
        </div>
        <p>{{item.department}} · 密级 {{item.classification}} 级</p>
        <p v-if="!item.locked">最近成功 {{item.last_success?times(item.last_success):'暂无'}}<span v-if="item.issue && item.last_scan">　最近检查 {{times(item.last_scan)}}</span></p>
        <p v-if="item.cloud">网盘目录「{{item.folder}}」 · 只读共享。{{item.scan_mode==='full'?'上次执行全量核对。':item.scan_mode==='delta'?'上次仅下载有变化的文件。':''}}</p>
        <p v-if="item.issue" role="alert">{{item.issue}}</p>
        <div class="bar">
          <span>共 {{item.files.length}} 份记录 · 上次同步 {{count(item)}} 份 · 隔离或移出 {{item.files.length-count(item)}} 份</span>
          <div v-if="!item.locked&&!error" class="ops">
            <UiButton :aria-expanded="active===item.id" @click="toggle(item.id)">{{active===item.id?'收起文件':'查看文件'}}</UiButton>
            <UiButton v-if="item.enabled" variant="primary" :disabled="!!busy" @click="request(item,'sync')">立即同步</UiButton>
            <UiButton :disabled="!!busy" :variant="item.enabled?'default':'primary'" @click="target=item">{{item.enabled?'暂停':item.revision?'恢复':'启用'}}</UiButton>
          </div>
        </div>
        <div v-if="active===item.id" class="list">
          <input v-model="query" type="search" aria-label="搜索文件" placeholder="按原文件名或知识库名称搜索" @input="page=1">
          <p v-if="!files.length">{{query?'没有匹配的文件。':'暂无同步记录。'}}</p>
          <div v-for="file in files" :key="file.filename" class="file">
            <div><strong>{{file.basename}}</strong><small>知识库名称 · {{file.filename}}</small><small v-if="file.remote_id">网盘文件编号 {{file.remote_id}}</small></div>
            <span>{{file.version?'第 '+file.version+' 版':'未入库'}} · {{item.enabled?statuses[file.state]:'已暂停'}}</span>
            <small>{{times(file.updated_at)}}</small>
          </div>
          <div v-if="pages>1" class="bar">
            <UiButton :disabled="page===1" @click="page--">上一页</UiButton>
            {{page}} / {{pages}}
            <UiButton :disabled="page===pages" @click="page++">下一页</UiButton>
          </div>
        </div>
      </article>
    </div>
    <UiDialog :model-value="!!target" :title="target?.enabled?'暂停同步？':'启用只读目录？'" @close="target=null">
      <p>{{target?.name}} · {{target?.department}} · 密级 {{target?.classification}} 级</p>
      <p v-if="target?.cloud && !target.enabled">将读取网盘目录「{{target.folder}}」。请确认其中每份资料都允许整个部门查看，个人权限不会同步。</p>
      <p>{{target?.enabled?'暂停后不再提供这些资料的检索与下载，已保存的历史版本不会被删除。':target?.cloud?'启用后立即同步，知识库仍按部门和密级限制访问。':'请确认整个目录已获准向该部门共享。启用后立即同步，遵循知识库的部门与密级限制。'}}</p>
      <template #footer>
        <UiButton @click="target=null">取消</UiButton>
        <UiButton variant="primary" @click="request(target,target.enabled?'pause':'enable')">{{target?.enabled?'确认暂停':'确认启用'}}</UiButton>
      </template>
    </UiDialog>
  </section>
</template>
<style scoped>
.ops{display:flex;gap:8px;flex-wrap:wrap}
.list{margin-top:16px;background:var(--bg);padding:14px;border-radius:10px}
.file{display:grid;grid-template-columns:minmax(0,1fr) auto auto;align-items:center;gap:12px;padding:12px 0;border-bottom:1px solid var(--line)}
.file small{display:block;margin:2px 0}
@media(max-width:760px){.file{grid-template-columns:minmax(0,1fr);gap:3px}.ops{gap:6px}.ops :deep(button){padding-inline:10px}}
</style>
