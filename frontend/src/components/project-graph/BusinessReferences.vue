<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { ArrowLeft, ArrowRight, BookOpen, ChevronRight, FileText, Search, X } from 'lucide-vue-next'
import { http } from '../../lib/http'
import { usePageReturn } from '../../composables/usePageReturn'
import { useVisibleAccessReview } from '../../composables/useVisibleAccessReview'
import ProjectRecordRows from './ProjectRecordRows.vue'
import { expenseAmount, expenseTime, handledStepLabel } from '../../lib/expense-workflow'
import { projectGraphKinds, projectGraphVersionLabel } from '../../lib/project-graph'
import { UiButton } from '../ui'

const props = defineProps({ request:Object, documentName:String, projectCodes:Array })
const contract = computed(() => Boolean(props.documentName))
const title = computed(() => contract.value ? '客户与收付款' : '相关资料')
const dialog = ref(null)
const content = ref(null)
const tab = ref('policy')
const tabs = { policy:'费用制度', history:'同类申请', project:'项目记录' }
const placeholders = { policy:'查找费用制度', history:'搜索申请人、日期、用途或单号', project:'输入项目编号或名称' }
const query = ref('')
const exactCode = ref('')
const rows = ref([])
const current = ref(null)
const preview = ref(null)
const status = ref('')
const pdf = ref('')
const more = ref(false)
const offset = ref(0)
let active
let timer
let checking = false
let previousTop = 0
const clean = value => String(value || '').toLowerCase().replace(/\s/g, '')
const matches = computed(() => {
  const term = clean(query.value)
  if (tab.value !== 'policy') return rows.value
  return rows.value.filter(row => term ? clean(row.search).includes(term) : row.suggested)
})
function release() {
  clearTimeout(timer)
  active?.abort()
  checking = false
  if (pdf.value) URL.revokeObjectURL(pdf.value)
  pdf.value = ''
  preview.value = null
  status.value = ''
}
function close() {
  release()
  current.value = null
  rows.value = []
  query.value = ''
  dialog.value?.close()
}
function back() {
  release()
  current.value = null
  if (!rows.value.length) load()
  else status.value = 'ready'
  requestAnimationFrame(() => { if (content.value) content.value.scrollTop = previousTop })
}
function changeTab(id) {
  release()
  tab.value = id
  offset.value = 0
  current.value = null
  rows.value = []
  query.value = contract.value ? (props.projectCodes?.length === 1 ? props.projectCodes[0] : '')
    : id === 'project' ? (props.request.description?.match(/(?:^|[^a-zA-Z0-9_-])([a-zA-Z]{1,12}-[0-9]{1,12})(?![a-zA-Z0-9_-])/)?.[1] || '') : ''
  exactCode.value = contract.value ? query.value : ''
  if (content.value) content.value.scrollTop = 0
  load()
}
function open() {
  dialog.value.showModal()
  changeTab(contract.value ? 'project' : 'policy')
}
function onSearchKey(event) {
  if (event.isComposing || event.key !== 'Escape') return
  event.preventDefault()
  close()
}
function onInput(code) {
  exactCode.value = typeof code === 'string' ? code : ''
  if (content.value) content.value.scrollTop = 0
  if (tab.value === 'policy') return
  offset.value = 0
  release()
  rows.value = []
  more.value = false
  if (tab.value === 'project' && !query.value.trim()) return
  status.value = 'loading'
  timer = setTimeout(load, 360)
}
async function history(signal) {
  const { data } = await http.get('/expense-workflows/requests', { signal, params:{
    view:'handled', offset:offset.value, expense_type:props.request.expense_type, search:query.value.trim(),
  } })
  if (signal.aborted) return []
  more.value = data.next_offset != null
  return data.requests.filter(row => row.id !== props.request.id && row.expense_type === props.request.expense_type)
    .map(row => {
      const step = row.steps.find(item => item.sequence === row.handled_step)
      const time = expenseTime(step?.decided_at)
      return {
        key:row.id, title:row.description || row.expense_type,
        subtitle:[row.applicant, '¥'+expenseAmount(row.amount), row.expense_date].join(' · '),
        detail:[step && handledStepLabel(step), time, '单号末 '+row.id.slice(-6)].filter(Boolean).join(' · '),
        text:[step?.note && '我的意见\n'+step.note, '单据编号 '+row.id].filter(Boolean).join('\n\n'),
      }
    })
}
function pageBy(delta) {
  offset.value += delta
  content.value.scrollTop = 0
  load()
}
function policies(docs) {
  const type = props.request.expense_type.replace(/费$/, '')
  return docs.filter(doc => doc.filename && doc.version).map(doc => {
    const title = doc.filename
    const score = (type && title.includes(type) ? 8 : 0) + (/差旅|报销|费用/.test(title) ? 4 : 0)
      + (/管理办法|标准|制度|规定|细则/.test(title) ? 2 : 0)
    return { key:title, title, subtitle:'第 '+doc.version+' 版', version:doc.version, search:title,
      score, suggested:score >= 4 }
  }).sort((a,b) => b.score - a.score || a.title.localeCompare(b.title,'zh-CN'))
}
async function load(quiet = false) {
  if (quiet) active?.abort()
  else release()
  if (tab.value === 'project' && !query.value.trim()) return
  const signal = (active = new AbortController()).signal
  checking = quiet
  if (!quiet) {
    status.value = 'loading'
    if (!current.value) more.value = false
  }
  const item = current.value
  try {
    if (item && tab.value === 'policy') {
      if (quiet) {
        const { data } = await http.get('/documents/catalog', { signal })
        if (signal.aborted) return
        rows.value = policies(data.documents)
        if (!rows.value.some(row => row.key === item.key && row.version === item.version)) {
          throw Error('Unavailable')
        }
      }
      const prefix = '/documents/'+encodeURIComponent(item.title)
      const params = { version_number:item.version }
      const { data } = await http.get(prefix+'/preview', { signal, params })
      if (signal.aborted) return
      if (data.kind === 'pdf' && !pdf.value) {
        const blob = await http.get(prefix+'/file', { signal, responseType:'blob', params:{ ...params, inline:true } })
        if (signal.aborted) return
        pdf.value = URL.createObjectURL(blob.data)
      }
      preview.value = data
    } else if (item && tab.value === 'project') {
      const { data } = await http.get('/project-graph/neighborhood', { signal,
        params:{ kind:'project', id:item.key, direction:'both', depth:1, limit:100 } })
      if (signal.aborted) return
      current.value = { ...item, title:data.focus.label }
      const related = data.nodes.filter(node => node.key !== data.focus.key)
      if (contract.value) {
        const order = node => node.kind === 'customer' ? 0 : /回款|收款|付款|到账|应收|应付|结算/.test(node.label) ? 1 : 2
        related.sort((a,b) => order(a) - order(b))
      }
      preview.value = { related:related.map(node => ({
        source:node.kind === 'dataset' ? node.version : '',
        name:node.label, key:node.key, kind:node.kind === 'dataset' ? '数据表' : projectGraphKinds[node.kind], version:projectGraphVersionLabel(node),
        evidence:data.edges.find(e => e.source === node.key || e.target === node.key)?.evidence?.text,
      })), more:data.next_offset != null }
    } else if (tab.value === 'history') {
      const items = await history(signal)
      if (signal.aborted) return
      if (item) {
        const fresh = items.find(i => i.key === item.key)
        if (!fresh) throw Error('Unavailable')
        current.value = fresh
        preview.value = fresh
      }
      rows.value = items
    } else if (tab.value === 'project') {
      const { data } = await http.get('/project-graph/nodes', { signal, params:{ q:query.value.trim(), kind:'project', offset:offset.value, limit:20 } })
      if (signal.aborted) return
      const nodes = exactCode.value ? data.nodes.filter(n => n.id === exactCode.value) : data.nodes
      rows.value = nodes.map(n => ({ key:n.id, title:n.label, subtitle:contract.value ? '查看项目客户和收付款记录' : '查看客户、任务和数据表明细' }))
      more.value = !exactCode.value && data.next_offset != null
    } else {
      const { data } = await http.get('/documents/catalog', { signal })
      if (signal.aborted) return
      rows.value = policies(data.documents)
    }
    status.value = 'ready'
  } catch (err) {
    if (signal.aborted) return
    release()
    rows.value = []
    status.value = err.message === 'Unavailable' || [403, 404].includes(err.response?.status) ? 'lost' : 'failed'
  } finally {
    if (active.signal === signal) checking = false
  }
}
function inspect(item) {
  previousTop = content.value.scrollTop
  current.value = item
  content.value.scrollTop = 0
  if (tab.value === 'history') {
    release()
    preview.value = item
    status.value = 'ready'
  }
  else load()
}
function refresh() {
  if (dialog.value?.open && status.value === 'ready' && !checking) load(true)
}
usePageReturn(refresh)
useVisibleAccessReview(() => Boolean(dialog.value?.open && status.value === 'ready'), refresh)
watch(() => props.request?.id ?? props.documentName, close)
onBeforeUnmount(release)
</script>

<template>
  <UiButton v-if="contract" label="客户与收付款" variant="secondary" @click="open" />
  <UiButton custom-layout v-else class="refs-entry" type="button" @click="open" data-testid="review-references">
    <BookOpen :size="23" /><span><strong>查看相关资料</strong><small>费用制度、同类申请、项目记录</small></span><ChevronRight :size="18" />
  </UiButton>
  <Teleport to="body">
  <dialog ref="dialog" class="refs-drawer" :aria-label="title" @keydown.stop @cancel.prevent="current ? back() : close()" @click.self="close">
    <div class="refs-layout">
      <header>
        <UiButton custom-layout v-if="current" type="button" class="plain" @click="back"><ArrowLeft :size="18" />资料列表</UiButton>
        <h3 v-else>{{ title }}</h3>
        <UiButton custom-layout type="button" aria-label="关闭资料" class="plain" @click="close"><X :size="20" /></UiButton>
      </header>
      <div v-if="!current" class="filters">
        <template v-if="contract">
          <p>{{ documentName }}</p>
          <div v-if="projectCodes?.length > 1" class="codes">
            <UiButton v-for="code in projectCodes.slice(0,6)" :key="code" variant="ghost" :label="code" @click="query=code; onInput(code)" />
          </div>
        </template>
        <template v-else>
        <p>{{ request.expense_type }} · {{ request.expense_date }}</p>
        <div class="tabs">
          <UiButton custom-layout v-for="(label,id) in tabs" :key="id" type="button" :aria-pressed="tab===id" @click="changeTab(id)">{{ label }}</UiButton>
        </div>
        </template>
        <label><Search :size="18" /><input v-model="query" type="search" maxlength="160" :placeholder="placeholders[tab]" :aria-label="placeholders[tab]" @input="onInput" @keydown="onSearchKey" /></label>
        <small v-if="contract">按项目编号核对客户和款项。一个项目可能有多份合同，请核对单据上的合同号。</small>
        <small v-if="tab==='history'">仅显示你处理过的同类申请，最近办理的排在前面。</small>
        <small v-if="tab==='policy'">按文件名推荐，请核对费用发生日适用的条款。</small>
      </div>
      <div ref="content" class="records">
        <p v-if="status==='loading'" role="status">正在查找…</p>
        <div v-else-if="status==='failed' || status==='lost'" role="alert">
          <p>{{ status==='lost' ? '资料已移除或当前无法查看。' : '暂时无法读取。' }}</p>
          <UiButton label="重试" variant="secondary" @click="load()" />
        </div>
        <template v-else-if="current">
          <h3>{{ current.title }}</h3>
          <p v-if="contract">下列记录按项目编号查找，不能直接当作本合同的已收或已付金额。</p>
          <small v-else>{{ current.subtitle }}</small>
          <small v-if="current.detail">{{ current.detail }}</small>
          <iframe v-if="pdf" :src="pdf" title="制度原文"></iframe>
          <template v-else-if="preview?.related">
            <section v-for="record in preview.related" :key="record.key">
              <strong>{{ record.name }}</strong>
              <small>{{ record.kind }} {{ record.version }}</small>
              <p>{{ record.evidence }}</p>
              <ProjectRecordRows v-if="record.source" :project="current.key" :filename="record.name" :version="record.source" />
            </section>
            <p v-if="!preview.related.length">没有可查看的项目记录。</p>
            <small v-if="preview.more">这里只展示前 100 条关系。</small>
          </template>
          <p v-else class="original">{{ preview?.text || '这份文件没有可预览的正文。' }}</p>
          <small v-if="preview?.truncated">仅显示部分正文，请到资料中心核对全文。</small>
        </template>
        <template v-else>
          <UiButton custom-layout v-for="item in matches" :key="item.key" type="button" class="record" @click="inspect(item)">
            <FileText :size="20" /><span><strong>{{ item.title }}</strong><small>{{ item.subtitle }}</small><small v-if="item.detail">{{ item.detail }}</small></span><ArrowRight :size="17" />
          </UiButton>
          <p v-if="exactCode && !matches.length">未找到与合同编号信息相符的项目。请核对项目编号或输入项目名称。</p>
          <p v-else-if="!matches.length">{{ tab==='project' && !query ? '请按项目编号或名称查找。' : '在你可查看的范围内没有匹配资料。' }}</p>
          <div v-if="offset || more" class="pages" role="group" aria-label="资料翻页">
            <UiButton label="上一页" :disabled="!offset" variant="secondary" @click="pageBy(tab==='history' ? -100 : -20)" />
            <span>第 {{ 1 + offset / (tab==='history' ? 100 : 20) }} 页</span>
            <UiButton label="下一页" :disabled="!more" variant="secondary" @click="pageBy(tab==='history' ? 100 : 20)" />
          </div>
        </template>
      </div>
      <footer><UiButton :label="contract ? '返回合同' : '返回审批'" variant="primary" @click="close" /></footer>
    </div>
  </dialog>
  </Teleport>
</template>

<style scoped src="./references.css"></style>
<style scoped>
.refs-entry,.record { display:grid; grid-template-columns:auto minmax(0,1fr) auto; align-items:center; gap:12px; text-align:left; width:100%; padding:14px; font:inherit; border:none; cursor:pointer; color:var(--text); background:transparent }
.refs-entry { margin:14px 0; border:1px solid #c9dcfb; border-radius:12px; background:#f4f8ff; color:#152a4d }
.refs-entry svg,.record svg { color:var(--accent,#245aea) }
.refs-entry small,.refs-drawer small { display:block; font-size:13px; color:var(--muted); margin-top:5px; line-height:1.5 }
.codes { display:flex; flex-wrap:wrap; max-height:96px; overflow:auto }
.filters p { margin:0; color:var(--muted) }
.tabs { border-bottom:1px solid var(--border-1); margin:12px 0 16px }
.tabs button { flex:1; padding:0; white-space:nowrap; font-size:15px; border-bottom:3px solid transparent }
.tabs button[aria-pressed=true] { color:var(--accent); border-color:currentColor }
.filters label { padding:0 12px; border:1px solid var(--border-1); border-radius:9px }
.filters label:focus-within { border-color:var(--accent); box-shadow:0 0 0 3px #2361db1f }
.filters input:focus-visible { outline:none; box-shadow:none }
.filters input { background:none; font:inherit; color:inherit; border:none; width:100%; min-height:44px }
.record strong { display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden }
.records h3 { margin-top:16px }
.record { padding:14px 0; border-bottom:1px solid var(--border-1); font-size:15px }
.record:hover,.record:focus-visible { background:var(--surface-2) }
.records iframe { border:0; width:100%; height:calc(100% - 100px) }
</style>
