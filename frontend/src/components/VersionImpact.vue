<script setup>
import RecordFinder from './ui/RecordFinder.vue'
import { ref, onUnmounted, watch } from 'vue'
import { ChevronDown, CircleAlert, FileText, ChartColumn, Info, Users } from 'lucide-vue-next'
import { http } from '../lib/http'
import { generatedReportSuffix } from '../lib/artifactNames'
import { projectGraphVersionLabel } from '../lib/project-graph'
import { usePageReturn } from '../composables/usePageReturn'
import { useApprovalUpdates } from '../composables/useApprovalUpdates'
import { useWorkspaceAccess } from '../composables/useWorkspaceAccess'
import { UiButton, UiDialog } from './ui'

const props = defineProps({
  kind: { type: String, required: true },
  source: { type: Object, required: true },
  incoming: { type: String, required: true },
  access: String, busy: Boolean, disabled: Boolean, error: String,
})
const emit = defineEmits(['cancel', 'confirm'])
const permissions = useWorkspaceAccess()
const state = ref('loading')
const check = ref([])
const kept = ref([])
const checkFilter = ref({})
const keptFilter = ref({})
let request
const isData = () => props.kind === 'dataset'
const labels = { rule:'巡检规则', alert:'异常提醒', metric:'计算规则', document:'引用文档',
  report:'报告', calculation:'计算记录', expense:'费用申请' }
function summarize(nodes, metrics, rules, pending, templates, decisions) {
  const review = new Map()
  const history = []
  const business = { project:[], customer:[] }
  const source = props.source
  for (const { session, approval, steps } of decisions) {
    const actions = steps.map(step => step === 'export' ? '导出报告' : step === 'chart' ? '生成图表' : '助手操作')
    review.set('decision:'+approval, {
      type:'待确认', name:actions.join('、') + ' · 尾号 ' + approval.slice(-8),
      reason:'这项操作用的是当前版本。更新前请先核对原问题和数据，更新表格不会自动确认。',
      href:'/approval?' + new URLSearchParams({ session, approval }),
    })
  }
  for (const template of templates) {
    if (template.dataset_id !== source.dataset_id) continue
    const { name, weekly, metric, date_column, start, end } = template.settings
    review.set('template:'+template.id, {
      type: weekly ? '自动周报' : '报告模板',
      name: name + ' · ' + (weekly ? '每周一' : start + ' 至 ' + end),
      reason: (weekly ? '下次生成周报会使用新表。' : '下次使用这个模板时需要核对新表。') +
        '请检查「' + date_column + '」和「' + metric + '」两列。已生成的报告不会改变。',
      href: '/artifacts?template=' + encodeURIComponent(template.id),
    })
  }
  for (const item of pending) {
    if (item.status !== 'candidate' || !item.source_document_version) continue
    const isTarget = item.target === source.filename && item.target_document_version === source.version
    const isSource = item.source_entity === source.filename && item.source_document_version === source.version
    if (!isTarget && !isSource) continue
    const name = isTarget ? item.source_entity : item.target
    const version = isTarget ? item.source_document_version : item.target_document_version
    review.set('pending:'+item.relation_id, {
      type:'待复核', name:name+' · 第 '+version+' 版',
      reason:'原文提到这份资料，尚未核实。更新后请按对应版本重新核对这条关系。',
      href:'/docs?'+new URLSearchParams({ document:name, version }),
    })
  }
  for (const rule of rules) {
    const opts = rule.options || {}
    if (opts.data_filename !== source.filename || opts.version_policy === 'fixed') continue
    review.set('rule:'+rule.id, { type:'巡检规则', name:rule.name, href:'/insights?rule='+encodeURIComponent(rule.id),
      reason: (rule.enabled === false ? '已暂停。重新启用后，' : '') + '下次巡检将使用新数据，请核对检查条件和金额单位。' })
  }
  for (const metric of metrics) {
    if (!metric.source_scope?.some(item => item === source.filename || item === source.dataset_id)) continue
    review.set('metric:'+metric.provenance?.definition_id+':'+metric.metric_name, {
      type:'计算规则', name:metric.metric_name, reason:'这条规则适用于该表。下次计算前请核对列名、单位和计算方法。' })
  }
  let calculations = 0
  for (const node of nodes) {
    if (Object.hasOwn(business, node.kind)) {
      business[node.kind].push(node.label)
      continue
    }
    const type = labels[node.kind]
    if (!type) continue
    const href = /^\/[a-z][a-z0-9/-]*(?:\?[^\\]*)?$/i.test(node.href) ? node.href : ''
    const row = { type, name:node.label, href }
    if (node.kind === 'document' && node.version) row.name += ' · 第 ' + node.version + ' 版'
    if (node.kind === 'calculation') {
      if (node.margin_sources?.length === 2) {
        history.push({ type:'商品毛利', name:node.label.replace(/^商品毛利 · /, ''),
          sources:node.margin_sources.map(({ name, version }, i) => ({
            role:i === 0 ? '销售表' : '成本表', name,
            version:projectGraphVersionLabel({ kind:'dataset', version }),
          })),
          href:'/project-graph?' + new URLSearchParams({ kind:'calculation', id:node.id, direction:'upstream', view:'list' }) })
      } else calculations++
      continue
    }
    if (node.kind === 'metric' || node.kind === 'document' || node.kind === 'expense') {
      row.reason = node.kind === 'metric' ? '这条规则依据旧版制定。请对照新条款，决定是否修订规则。'
        : '请核对原有依据是否仍适用，更新文件不会替你修改这条记录。'
      review.set(node.key, row)
    } else if (node.kind === 'rule' && !isData()) {
      review.set(node.key, { ...row, reason:'这项巡检使用相关计算规则，请核对新条款。' })
    } else {
      if (node.kind === 'report') row.name = row.name.replace(generatedReportSuffix, '.pdf')
      if (node.kind === 'rule') row.name += '（固定版本）'
      history.push(row)
    }
  }
  if (calculations) history.push({ type:'计算记录', name:calculations+' 次计算仍以原数据为准' })
  for (const [kind, names] of Object.entries(business)) {
    if (!names.length) continue
    review.set(kind, { type:kind === 'project' ? '项目' : '客户', name:'本表登记了 ' + names.length + ' 个编号',
      reason:'换版后按新表重新识别，请核对编号和名称。' + names.slice(0, 6).join('、') + (names.length > 6 ? '等' : '') })
  }
  check.value = [...review.values()]
  kept.value = history
}

async function reload() {
  if (props.busy) return
  request?.abort()
  request = new AbortController()
  const signal = request.signal
  state.value = 'loading'
  check.value = []
  kept.value = []
  const source = props.source
  const id = isData() ? source.dataset_id : source.filename
  const version = isData() ? source.version_id : source.version
  if (!id || !version) { state.value = 'changed'; return }
  const optional = path => http.get(path, { signal }).catch(err => {
    if (err.response?.status === 403) return { data:{} }
    throw err
  })
  try {
    async function relatedNodes(direction, depth) {
      const related = new Map()
      let offset = 0
      while (offset != null && !signal.aborted) {
        const { data } = await http.get('/project-graph/neighborhood', {
          signal, params:{ kind:props.kind, id, version, direction, depth, limit:100, offset },
        })
        for (const node of data.nodes) {
          if (node.key !== data.focus.key) related.set(node.key, node)
        }
        offset = data.next_offset
      }
      return [...related.values()]
    }
    async function pendingDecisions() {
      const items = []
      let offset = 0
      while (offset != null && !signal.aborted) {
        const { data } = await http.get('/hitl/dataset-impact', {
          signal, params:{ filename:source.filename, version, offset },
        })
        items.push(...data.items)
        offset = data.next_offset
      }
      return items
    }
    const [downstream, upstream, metrics, rules, pending, recipes, decisions] = await Promise.all([
      relatedNodes('downstream', 2),
      isData() ? relatedNodes('upstream', 1) : [],
      isData() && optional('/semantics/metrics'),
      isData() && optional('/alerts/rules'),
      !isData() && http.get('/knowledge-graph/relations', { signal }),
      isData() && permissions.value.canAnalyze && http.get('/report-templates', { signal }),
      isData() && permissions.value.canAnalyze ? pendingDecisions() : [],
    ])
    if (signal.aborted) return
    const registered = upstream.filter(item => ['project','customer'].includes(item.kind))
    summarize([...downstream, ...registered], metrics?.data?.metrics || [], rules?.data?.rules || [],
      pending?.data?.relations || [], recipes?.data?.templates || [], decisions)
    state.value = 'ready'
  } catch (err) {
    if (!signal.aborted) state.value = [403,404,409].includes(err.response?.status) ? 'changed' : 'failed'
  }
}
watch(() => [props.source, props.kind, props.incoming], () => {
  checkFilter.value = {}
  keptFilter.value = {}
  reload()
}, { immediate:true })
usePageReturn(reload)
useApprovalUpdates(() => {
  if (isData() && permissions.value.canAnalyze) reload()
}, { local:true })
onUnmounted(() => request?.abort())
function describeImpact(row) {
  return { id: row.href || row.type + ':' + row.name, label: row.name, detail: row.reason, category: row.type,
    keywords:row.sources?.map(s => [s.role, s.name, s.version].join(' ')).join(' ') }
}
</script>

<template>
  <UiDialog :model-value="true" title="更新前，先看影响" size="lg" :close-on-backdrop="false"
    :close-on-esc="!busy" @update:model-value="!busy && emit('cancel')">
    <div class="impact" :data-testid="kind+'-version-confirmation'">
      <strong>{{ source.filename }} · {{ source.version ? '第 ' + source.version + ' 版' : '当前版本' }}</strong>
      <div class="impact-meta">
        <div><b><FileText />新文件</b>{{ incoming }}</div>
        <div><b><Users />{{ isData() ? '当前权限' : '本次上传范围' }}</b>{{ access }}</div>
      </div>
      <div v-if="!isData() && source.visibility==='enterprise_shared'" class="warn">原文档已在企业内共享。新版本不会自动共享，更新后请重新确认共享范围。</div>
      <div class="impact-note"><Info />只显示你有权查看的关联记录</div>
      <div v-if="state==='loading'" role="status">正在查找关联记录…</div>
      <div v-else-if="state==='changed'" role="alert">文件或权限可能已变更，请取消并刷新列表后重新选择。</div>
      <div v-else-if="state==='failed'" role="alert">暂时无法查看影响。<UiButton variant="secondary" @click="reload">重试</UiButton></div>
      <template v-else>
        <div v-if="!check.length && !kept.length">当前未找到可见关联。</div>
        <section v-if="check.length">
          <h3>更新后请核对</h3>
          <RecordFinder v-slot="{ rows }" v-model:state="checkFilter" :items="check" :describe="describeImpact" label="查找需核对的内容" placeholder="名称或影响范围">
          <details v-for="item in rows" :key="item.href || item.name">
            <summary><ChevronDown /><CircleAlert class="warn" /><b>{{ item.type }}</b><span>{{ item.name }}</span></summary>
            <div class="reason">{{ item.reason }} <a v-if="item.href" :href="item.href" target="_blank" rel="noopener">查看</a></div>
          </details>
          </RecordFinder>
        </section>
        <section v-if="kept.length">
          <h3>继续保留原版</h3>
          <RecordFinder v-slot="{ rows }" v-model:state="keptFilter" :items="kept" :describe="describeImpact" label="查找保留原版的内容" placeholder="搜索报告、资料或核算记录">
          <template v-for="item in rows" :key="item.href || item.name">
          <div v-if="item.sources" class="history margin-history">
            <header><ChartColumn /><b>{{ item.type }}</b>
              <a :href="item.href" target="_blank" rel="noopener" :aria-label="'查看来源，'+item.name">查看来源</a>
            </header>
            <small>{{ item.name }}</small>
            <div v-for="s in item.sources" :key="s.role" class="margin-source">
              <b>{{ s.role }}</b><span>{{ s.name }}</span><small>{{ s.version }}</small>
            </div>
          </div>
          <div v-else class="history">
            <component :is="item.type==='报告' ? ChartColumn : FileText" /><b>{{ item.type }}</b><span>{{ item.name }}</span>
            <a v-if="item.href" :href="item.href" target="_blank" rel="noopener" :aria-label="'查看'+item.name">查看</a>
          </div>
          </template>
          </RecordFinder>
        </section>
        <small>{{ isData() ? '保留原文件名和权限。旧任务与报告不变，跟随最新版的巡检下次使用新数据。' : '同名文档将作为新版本上传，历史引用仍指向原版。' }}</small>
      </template>
      <div v-if="error" class="warn" role="alert">{{ error }}</div>
    </div>
    <template #footer>
      <UiButton variant="secondary" :data-testid="kind+'-version-cancel'" :disabled="busy" @click="emit('cancel')">取消</UiButton>
      <UiButton variant="primary" class="confirm-version" :data-testid="kind+'-version-confirm'" :disabled="busy || disabled || state!=='ready'"
        @click="state==='ready' && !busy && !disabled && emit('confirm')">{{ busy ? '正在更新…' : '确认更新' }}</UiButton>
    </template>
  </UiDialog>
</template>

<style scoped>
.confirm-version { min-height:44px; min-width:116px }
.impact { display:grid; gap:16px; color:var(--text); font-size:15px; line-height:1.55; overflow-wrap:anywhere }
.impact-meta { display:grid; grid-template-columns:1fr 1fr; gap:18px; border-bottom:1px solid var(--line); padding:2px 0 16px }
.impact-meta div + div { border-left:1px solid var(--line); padding-left:20px }
.impact-meta b,.impact-note,summary,.history { display:flex; align-items:center; gap:10px }
.impact-meta b { margin-bottom:5px; font-size:16px }
.impact svg { color:var(--primary,#215be5); width:19px; height:19px; flex:none }
.impact-note { padding:9px 12px; background:#eaf3ff; color:#234978; border-radius:8px; font-size:14px }
.impact h3 { margin:0 0 8px; font-size:17px }
.impact details,.impact .history { border:1px solid var(--line,#dae1ee); border-radius:9px; margin-top:6px }
summary,.history { padding:8px 12px; min-height:44px; box-sizing:border-box }
summary { cursor:pointer; list-style:none }
summary::-webkit-details-marker { display:none }
summary svg:first-child { color:inherit; width:16px }
details[open] summary svg:first-child { transform:rotate(180deg) }
.impact .warn { color:#b45309 }
.reason,small { color:var(--muted); font-size:14px }
.reason { padding:0 14px 12px 42px }
.impact b,.impact a { flex:none }
.impact a { margin-left:auto; text-decoration:none; color:var(--primary,#215be5); font-weight:600 }
.margin-history { display:grid; gap:4px; padding:0 12px 8px }
.margin-history header { display:flex; align-items:center; gap:8px }
.margin-history a { display:inline-flex; align-items:center; min-height:44px }
.margin-history > small { margin:-5px 0 4px; text-wrap:balance }
.margin-source { display:grid; align-items:baseline; grid-template-columns:auto minmax(0,1fr) auto; gap:10px; border-top:1px solid var(--line); padding:6px 0 2px; font-size:14px }
.margin-source small { color:var(--primary); white-space:nowrap }
@media(max-width:600px){
  .margin-source { grid-template-columns:1fr auto; gap:2px }
  .margin-source span { grid-column:1/-1; grid-row:2 }
  .impact { gap:12px; font-size:14px }
  .impact-meta { grid-template-columns:1fr; gap:10px; padding-bottom:12px }
  .impact-meta div + div { border-left:none; border-top:1px solid var(--line); padding:10px 0 0 }
  summary,.history { gap:6px; padding:8px }
  .reason { padding-left:12px }
}
</style>
