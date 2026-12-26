<script setup>
import { computed, onMounted, provide, ref, watch } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'
import { Plus, RefreshCw } from 'lucide-vue-next'
import { http } from '../lib/http'
import { UiButton, UiDialog } from './ui'

import ConnectorCatalog from './integrations/ConnectorCatalog.vue'
import FlowEditor from './integrations/FlowEditor.vue'
import SourceManager from './integrations/SourceManager.vue'
import IntegrationWorkspace from './integrations/IntegrationWorkspace.vue'
import RunHistory from './integrations/RunHistory.vue'
import WorkflowCanvas from './integrations/WorkflowCanvas.vue'
import HttpStudio from './integrations/HttpStudio.vue'
import IntegrationHome from './integrations/IntegrationHome.vue'
import ConnectionList from './integrations/ConnectionList.vue'
import { useRouter, useRoute } from 'vue-router'
const router = useRouter(), route = useRoute()
const flags = ref({})
const tabs=computed(()=>[
  ...(flags.value.connections?['连接管理']:[]),
  ...(flags.value.http?['添加应用']:[]),
  ...(flags.value.workflows?['工作流','运行记录']:[]),
  '应用授权','知识助手发布','事件映射','问答记录','目录同步','连接器','业务流程','经营助手'
])
const section=computed(()=>{
  const requested=route.query.panel
  if(tabs.value.includes(requested)||['我的应用','添加企业软件','创建自动化流程'].includes(requested))return requested
  if(flags.value.http&&(route.query.draft||route.query.review))return '添加应用'
  return '首页'
})
const task=computed(()=>{
  const kind=route.query.task
  const mapping={ticket:'业务流程',expense:'业务流程',ledger:'经营助手',directory:'目录同步'}
  return typeof kind==='string'&&mapping[kind]===section.value?kind:''
})
function navigate(label,extra={}) {
  router.push({name:'external-apps',query:{panel:label,...extra}})
}
const grants = {
  'http.connect':'内网接口连接',
  'knowledge.ask': '知识库问答',
  events: '费用事件接入',
  'ticket.internal': '工单内部建议',
  query: '指标查询与结果溯源',
  analyze: '数据分析',
  insights: '经营洞察',
  approval: '费用预审',
  dashboard: '看板汇总',
}
const apps = ref([])
const departments = ref([])
const labels = computed(() => new Map(departments.value.map(item => [item.key, item.name])))
const departmentName = key => labels.value.get(key) ?? (/^dept-[a-f0-9]{32}$/.test(key) ? '部门名称待核对' : key)
provide('integrationDepartmentName', departmentName)
const loading = ref(true)
const readOnly = ref(true)
const readError = ref('')
const notice = ref('')
const filter = ref('')
const search = ref('')
const page = ref(1)
const pageSize = 10
const activeCount = computed(() => apps.value.filter(app => app.enabled).length)
const matches = computed(() => {
  const term = search.value.trim().toLowerCase()
  return apps.value.filter(app =>
    (!filter.value || filter.value === (app.enabled ? 'active' : 'revoked')) &&
    [app.app_name, app.app_id, app.description, ...app.allowed_departments.map(departmentName)]
      .some(value => value?.toLowerCase().includes(term))
  )
})
const pages = computed(() => Math.max(1, Math.ceil(matches.value.length / pageSize)))
const rows = computed(() => matches.value.slice((page.value - 1) * pageSize, page.value * pageSize))
watch([filter, search], () => { page.value = 1 })
watch(pages, count => { page.value = Math.min(page.value, count) })

async function load() {
  loading.value = true
  readError.value = ''
  try {
    const { data } = await http.get('/apps')
    apps.value = data.applications
    flags.value = data.features || {}
    readOnly.value = data.storage?.protection !== 'none'
  } catch (error) {
    readError.value = error.response?.status === 403 ? '只有管理员可以查看外部应用。' : '读取失败，请重新加载应用列表。'
  } finally {
    loading.value = false
  }
}
onMounted(async () => {
  await load()
  if (readError.value) return
  try {
    const { data } = await http.get('/admin/departments')
    departments.value = data.departments
  } catch {
    // Application access is independent of a temporary directory outage.
  }
})

const mode = ref('')
const busy = ref(false)
const issue = ref('')
const target = ref(null)
const credentials = ref(null)
const visible = ref(false)
const saved = ref(false)
const feedback = ref('')
const name = ref('')
const description = ref('')
const actions = ref([])
const scope = ref([])
const departmentSearch = ref('')
const ledgerScope=computed(()=>actions.value.includes('query')&&actions.value.includes('analyze'))
const needsScope = computed(() => ledgerScope.value||actions.value.some(key => ['http.connect', 'approval', 'insights', 'dashboard', 'knowledge.ask', 'events'].includes(key)))
const choices = computed(() => departments.value.filter(item => item.name.includes(departmentSearch.value.trim())))
const ready = computed(() => name.value.trim() && actions.value.length && (!actions.value.includes('events') || actions.value.includes('approval')) && (!needsScope.value || scope.value.length))
const titles = { create: '注册应用', key: '应用注册成功', revoke: '确认撤销授权？' }

function canLeave() {
  return !busy.value && (mode.value !== 'key' || saved.value ||
    window.confirm('关闭后无法再次查看密钥，确定离开？'))
}
onBeforeRouteLeave(canLeave)
function close() {
  if (!canLeave()) return
  mode.value = ''
  credentials.value = null
  visible.value = saved.value = false
  feedback.value = issue.value = ''
  target.value = null
}
async function create() {
  notice.value = name.value = description.value = departmentSearch.value = ''
  scope.value = []
  actions.value = []
  mode.value = 'create'
  busy.value = true
  try {
    const { data } = await http.get('/admin/departments')
    departments.value = data.departments
  } catch {
    issue.value = '部门目录读取失败，需要部门授权时请关闭后重新打开。'
  } finally {
    busy.value = false
  }
}
function confirmRevoke(app) {
  notice.value = ''
  target.value = app
  mode.value = 'revoke'
}
async function submit() {
  if (busy.value || readOnly.value) return
  const registering = mode.value === 'create'
  if (registering && !ready.value) return
  busy.value = true
  issue.value = ''
  try {
    if (registering) {
      const { data } = await http.post('/apps', {
        app_name: name.value.trim(), description: description.value.trim(),
        allowed_actions: actions.value, allowed_departments: needsScope.value ? scope.value : [],
        max_clearance: 1,
      })
      credentials.value = data
      mode.value = 'key'
      filter.value = ''
      search.value = data.app_id
    } else {
      const app = target.value
      await http.delete('/apps/' + encodeURIComponent(app.app_id))
      notice.value = '已撤销「' + app.app_name + '」的授权，原密钥已失效。'
      mode.value = ''
      target.value = null
    }
    await load()
  } catch (error) {
    if (!error.response || error.response.status >= 500) {
      mode.value = ''
      notice.value = '未收到操作确认，请先核对应用列表。若新应用已登记但未收到密钥，请撤销后重新注册。'
      await load()
    } else {
      issue.value = error.response.status === 403 ? '当前账号无权操作。' : '操作未完成，请关闭并刷新列表，核对应用状态和存储权限。'
    }
  } finally {
    busy.value = false
  }
}
async function copy(value, label) {
  try {
    await navigator.clipboard.writeText(value)
    feedback.value = label + '已复制'
  } catch {
    feedback.value = '浏览器未允许复制，请选中文字手动复制。'
  }
}
</script>

<template>
  <section class="apps">
    <p v-if="!loading&&!readError&&section==='首页'&&route.query.panel&&route.query.panel!=='首页'" role="status">收藏的功能已关闭或链接已失效，请从下方重新选择。</p>
    <IntegrationHome :key="route.query.request||'home'" :apps="apps" v-show="!task" v-if="!loading&&!readError"  :panel="section==='添加应用'&&(route.query.records||route.query.review)?'运行记录':section" :flags="flags" :available="tabs" @navigate="navigate"/>
    <template v-if="!loading&&!readError&&!tabs.includes(section)"></template>
    <p v-else-if="loading || readError" role="status">
      {{ readError || '正在读取应用…' }} <UiButton v-if="readError" @click="load">重新加载</UiButton>
    </p>
    <SourceManager v-else-if="section==='目录同步'" :key="task" :guided="!!task" @back="navigate('创建自动化流程')"/>
    <RunHistory v-else-if="section==='运行记录'"/>
    <WorkflowCanvas :self-service="!!flags.http_configure" v-else-if="section==='工作流'" :apps="apps" @navigate="navigate"/>
    <HttpStudio v-else-if="section==='添加应用'" :key="route.fullPath" :apps="apps" @navigate="navigate"/>
    <ConnectionList :self-service="flags.http" v-else-if="section==='连接管理'" :apps="apps" @navigate="navigate"/>
    <ConnectorCatalog v-else-if="section==='连接器'"/>
    <FlowEditor v-else-if="section==='业务流程'||section==='经营助手'" :key="section+task" :task="task" @refresh="load" @back="navigate('创建自动化流程')" @navigate="navigate" :apps="apps" :ledger="section==='经营助手'" @catalog="navigate('连接器')"/>
    <IntegrationWorkspace v-else-if="section !== '应用授权'" :key="section" :section="section"
      :apps="apps" :read-only="readOnly" @back="navigate('应用授权')" />
    <template v-else>
    <header>
      <button v-if="flags.http && typeof route.query.resume==='string' && /^[a-f0-9]{32}$/.test(route.query.resume)" type="button"
          @click="navigate('添加应用',{draft:route.query.resume,auth:'1'})">返回原草稿申请软件授权</button>
        <h2 v-if="!loading && !readError">已授权 {{ activeCount }} 个应用</h2>
      <UiButton variant="primary" :disabled="loading || readOnly || !!readError" @click="create">
        <template #icon><Plus :size="17" /></template>注册应用
      </UiButton>
    </header>
    <p v-if="notice" role="status">{{ notice }}</p>
    <div class="inventory">
      <div class="tools">
        <input v-model="search" type="search" aria-label="搜索应用" placeholder="应用名称、ID、用途或部门">
        <select v-model="filter" aria-label="授权状态">
          <option value="">全部状态</option><option value="active">已授权</option><option value="revoked">已撤销</option>
        </select>
        <UiButton :disabled="loading" @click="load"><template #icon><RefreshCw :size="15" /></template>刷新</UiButton>
        <span>共 {{ matches.length }} 个应用</span>
      </div>
      <p v-if="loading" role="status">正在读取应用…</p>
      <p v-else-if="readError" role="alert">{{ readError }}</p>
      <template v-else>
        <p v-if="readOnly" role="alert">应用登记存储当前只读，恢复写入后才能注册或撤销。</p>
        <p v-if="!rows.length">{{ apps.length ? '没有匹配的应用，请调整筛选条件。' : '暂无外部应用，点击“注册应用”开始接入。' }}</p>
        <template v-else>
          <div class="row columns"><span>应用名称与 ID</span><span>接口权限</span><span>授权部门</span><span>状态</span><span>操作</span></div>
          <article v-for="app in rows" :key="app.app_id" class="row">
            <div><strong>{{ app.app_name }}</strong><code>{{ app.app_id }}</code><small>{{ app.description }}</small></div>
            <div><b>接口权限</b>{{ app.allowed_actions.map(key => grants[key] || key).join('、') }}</div>
            <div><b>授权部门</b>{{ app.allowed_departments.map(departmentName).join('、') || '未指定' }}</div>
            <span :class="{ active: app.enabled }">{{ app.enabled ? '已授权' : '已撤销' }}</span>
            <UiButton v-if="app.enabled" size="sm" :disabled="readOnly" @click="confirmRevoke(app)">撤销授权</UiButton>
          </article>
        </template>
        <footer v-if="pages > 1">
          <UiButton :disabled="page === 1" @click="page--">上一页</UiButton>
          {{ page }} / {{ pages }}
          <UiButton :disabled="page === pages" @click="page++">下一页</UiButton>
        </footer>
      </template>
    </div>
    </template>
    <UiDialog :model-value="!!mode" :title="titles[mode]" :busy="busy" :close-on-backdrop="false" @close="close">
      <div v-if="mode === 'create'" class="form">
        <label>应用名称<input v-model="name" maxlength="80" placeholder="例如：财务报销系统" required></label>
        <label>用途（选填）<input v-model="description" maxlength="200" placeholder="说明接入用途"></label>
        <fieldset>
          <legend>接口权限（至少选一项）</legend>
          <div class="options">
            <label v-for="(label, key) in grants" :key="key"><input v-model="actions" type="checkbox" :value="key">{{ label }}</label>
          </div>
        </fieldset>
        <p v-if="actions.includes('events') && !actions.includes('approval')" role="alert">费用事件接入还需要勾选费用预审。</p>
        <fieldset v-if="needsScope">
          <legend>授权部门（已选 {{ scope.length }}）</legend>
          <p v-if="ledgerScope">办理台账时，只能读取所选部门的授权视图。单独调用不按部门区分的分析接口仍按原权限处理。</p>
          <p v-else>选定的接口需要指定部门。授权多个部门时，每次调用只可使用其中一个。</p>
          <input v-model="departmentSearch" type="search" placeholder="搜索部门" aria-label="搜索部门">
          <div class="options departments">
            <label v-for="item in choices" :key="item.key"><input v-model="scope" type="checkbox" :value="item.name">{{ item.name }}</label>
            <span v-if="!choices.length && !busy">没有可选部门</span>
          </div>
        </fieldset>
      </div>
      <div v-else-if="mode === 'key'" class="form">
        <strong>{{ credentials.app_name }}</strong>
        <p>密钥只显示一次，请保存在安全位置。遗失后需撤销授权并重新注册。</p>
        <div class="credential">应用 ID <UiButton size="sm" @click="copy(credentials.app_id, '应用 ID')">复制 ID</UiButton></div>
        <code>{{ credentials.app_id }}</code>
        <div class="credential">应用密钥
          <UiButton size="sm" @click="visible = !visible">{{ visible ? '隐藏' : '显示' }}</UiButton>
          <UiButton size="sm" @click="copy(credentials.secret, '密钥')">复制密钥</UiButton>
        </div>
        <code>{{ visible ? credentials.secret : '••••••••••••••••' }}</code>
        <span role="status">{{ feedback }}</span>
        <label><input v-model="saved" type="checkbox">我已妥善保存密钥</label>
      </div>
      <div v-else-if="mode === 'revoke'" class="form">
        <strong>{{ target.app_name }}</strong><code>{{ target.app_id }}</code>
        <p>撤销后该应用的密钥立即失效。恢复接入需要重新注册并更换凭据。</p>
      </div>
      <p v-if="issue" role="alert">{{ issue }}</p>
      <template #footer>
        <UiButton v-if="mode === 'key'" variant="primary" :disabled="!saved || busy" @click="close">完成</UiButton>
        <template v-else>
          <UiButton :disabled="busy" @click="close">取消</UiButton>
          <UiButton :variant="mode === 'revoke' ? 'danger' : 'primary'" :loading="busy"
            :disabled="mode === 'create' && !ready" @click="submit">{{ mode === 'create' ? '确认注册' : '确认撤销' }}</UiButton>
        </template>
      </template>
    </UiDialog>
  </section>
</template>

<style scoped>
.apps nav { display:flex; flex-wrap:wrap; gap:4px 16px; border-bottom:1px solid var(--line); margin-bottom:18px }
.apps nav button { border:0; border-bottom:3px solid transparent; font:inherit; color:var(--text-2); background:transparent; cursor:pointer; padding:10px 2px }
.apps nav [aria-current] { color:var(--cyan); font-weight:700; border-color:currentColor }
@media(max-width:500px){.apps nav{flex-wrap:nowrap;overflow:auto;white-space:nowrap;max-width:100%;margin-bottom:6px}.apps nav button{flex:none}}

.apps, .form { color: var(--text-1); font-size: 14px; line-height: 1.6; overflow-wrap: anywhere; }
.apps { max-width: 1320px; margin: auto; }
header, footer, .tools, .credential, .options label { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; }
header, footer { justify-content: space-between; }
h2 { margin: 0; font-size: 20px; }
.inventory { padding: 20px; margin-top: 16px; background: var(--surface-1); border: 1px solid var(--line); border-radius: 14px; }
.tools { margin-bottom: 16px; }
.tools span { margin-left: auto; }
input:not([type=checkbox]), select {
  border: 1px solid var(--line-strong); border-radius: 8px; color: var(--text-1);
  background: var(--surface-1); padding: 0 10px; height: 40px; min-width: 0; font: inherit;
}
.tools input { flex: 1; max-width: 380px; }
.row { display: grid; grid-template-columns: 1.2fr 1.5fr 1fr 70px 100px; align-items: center; gap: 16px; padding: 16px 10px; border-top: 1px solid var(--line); }
.columns { background: var(--bg-panel-2); padding-block: 10px; }
.row b { display: none; }
.row button { color: var(--red); }
code, small { display: block; }
code { user-select: all; }
code, small, .tools span, .row span, .columns, p { color: var(--text-2); }
.row .active { color: var(--green); }
[role=alert] { color: var(--red); }
.form { display: grid; gap: 14px; grid-template-columns: minmax(0, 1fr); }
.form input:not([type=checkbox]) { width: 100%; box-sizing: border-box; margin-top: 5px; }
.form code { border-radius: 8px; background: var(--bg-panel-2); padding: 10px; }
.credential button:first-of-type { margin-left: auto; }
fieldset { min-width: 0; border: 1px solid var(--line); border-radius: 10px; padding: 12px; margin: 0; }
legend { font-weight: 600; }
.options { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(180px, 100%), 1fr)); gap: 4px; }
.options label { cursor: pointer; min-height: 34px; flex-wrap: nowrap; }
.departments { max-height: 155px; overflow: auto; margin-top: 8px; }
input[type=checkbox] { accent-color: var(--accent); width: 17px; height: 17px; flex-shrink: 0; vertical-align: middle; }
p { margin: 8px 0; }
@media (max-width: 1000px) {
  .row { grid-template-columns: minmax(0, 1fr) auto; padding: 16px 0; gap: 8px; }
  .columns { display: none; }
  .row div:not(:first-child) { grid-column: 1 / -1; }
  .row b { display: inline; margin-right: 8px; }
  .row span { grid-area: 1 / 2; }
  .row button { grid-column: 2; }
  .inventory { padding: 14px; }
}
@media (max-width: 600px) {
  .tools input { flex: 1 0 100%; max-width: none; }
  h2 { font-size: 16px; }
  .tools select { flex: 1; }
  .tools span { width: 100%; }
}
</style>
