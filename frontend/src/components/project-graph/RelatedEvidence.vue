<script setup>
import { computed, onBeforeUnmount, onDeactivated, onMounted, ref, shallowRef, watch } from 'vue'
import { X } from 'lucide-vue-next'
import { http } from '../../lib/http'
import { useVisibleAccessReview } from '../../composables/useVisibleAccessReview'
import { usePageReturn } from '../../composables/usePageReturn'
import { projectGraphEvidence, projectGraphLocation, projectGraphVersionLabel } from '../../lib/project-graph'
import { UiButton } from '../ui'

const props = defineProps({ kind:{ type:String, required:true }, id:{ type:String, required:true }, title:String })
const emit = defineEmits(['close'])
const isReport = computed(() => props.kind === 'report')
const heading = computed(() => isReport.value ? '报告的计算依据' : '异常依据与影响')
const dialog = ref(null)
const content = ref(null)
const graph = shallowRef(null)
const error = ref('')
const offset = ref(0)
const selected = ref('')
const calculation = shallowRef(null)
const calculationError = ref('')
const direction = computed(() => isReport.value ? 'upstream' : 'both')
const labels = { report:'引用这条异常的报告', rule:'触发异常的规则', dataset:'使用的数据', metric:'计算规则',
  calculation:'计算记录', document:'引用的资料', alert:'相关异常' }
const groups = computed(() => {
  if (!graph.value) return []
  const { focus, nodes, edges } = graph.value
  return Object.entries(labels).map(([kind, label]) => ({
    kind, label, items:nodes.filter(n => n.kind === kind && n.key !== focus.key).map(node => {
      const edge = edges.find(e => e.source === node.key && e.target === focus.key)
        || edges.find(e => e.source === node.key || e.target === node.key)
      return { ...node, note:projectGraphEvidence(edge?.evidence?.text), versionText:projectGraphVersionLabel(node) }
    }),
  })).filter(group => group.items.length || (group.kind === 'report' && !isReport.value && !offset.value))
})
const metric = computed(() => calculation.value?.result?.metric_result)
const binding = computed(() => calculation.value?.parameters?.metric_binding || metric.value?.binding)
const formula = computed(() => {
  const rule = binding.value?.formula || ''
  const pair = /^\s*SUM\s*\((.+)\)\s*([-\/])\s*SUM\s*\((.+)\)\s*$/i.exec(rule)
  if (pair) return '「'+pair[1].trim()+'」合计'+(pair[2] === '-' ? '减去' : '除以')+'「'+pair[3].trim()+'」合计'
  const column = metric.value?.column
  const field = column && column !== '*' ? '「'+column+'」' : ''
  return { SUM:field+'求合计', MEAN:field+'求平均值', AVG:field+'求平均值', COUNT:field+'统计条数',
    RATIO:'两项合计相除', DIFFERENCE:'两项合计相减' }[metric.value?.operation]
})
let graphRequest
let detailRequest
let busy = false

function clearDetail() {
  detailRequest?.abort()
  calculation.value = null
  calculationError.value = ''
  selected.value = ''
}
async function readDetail(id, quiet = false) {
  if (!quiet) clearDetail()
  detailRequest?.abort()
  const { signal } = detailRequest = new AbortController()
  selected.value = id
  try {
    const { data } = await http.get('/calculations/' + encodeURIComponent(id), { signal })
    if (signal.aborted) return
    if (data.calculation_run_id !== id || data.status !== 'completed') throw Error('Changed')
    calculation.value = data
    calculationError.value = ''
  } catch (err) {
    if (signal.aborted) return
    calculation.value = null
    calculationError.value = [403,404].includes(err.response?.status) ? '该次计算已移除或当前无权查看。' : '暂时无法读取计算记录。'
  }
}
async function load(start = 0, quiet = false) {
  graphRequest?.abort()
  const { signal } = graphRequest = new AbortController()
  if (!quiet) {
    clearDetail()
    graph.value = null
    offset.value = start
    if (content.value) content.value.scrollTop = 0
  }
  busy = true
  error.value = ''
  try {
    const { data } = await http.get('/project-graph/neighborhood', { signal, params:{
      kind:props.kind, id:props.id, direction:direction.value, depth:isReport.value ? 2 : 1, offset:start, limit:20,
    } })
    if (signal.aborted) return
    if (data.focus?.kind !== props.kind || data.focus.id !== props.id) throw Error('Changed')
    if (!data.edges.length && start) return load(0)
    graph.value = data
    if (selected.value) {
      if (data.nodes.some(node => node.kind === 'calculation' && node.id === selected.value)) readDetail(selected.value, true)
      else clearDetail()
    }
  } catch (err) {
    if (signal.aborted) return
    graph.value = null
    clearDetail()
    error.value = [403,404].includes(err.response?.status) ? '这条记录已移除或当前无法查看。' : '暂时无法读取关联资料，请重试。'
  } finally {
    if (!signal.aborted) busy = false
  }
}
function refresh() {
  if (!busy && graph.value && dialog.value?.open) load(offset.value, true)
}
function close() {
  graphRequest?.abort()
  clearDetail()
  dialog.value?.close()
  emit('close')
}
onMounted(() => {
  dialog.value.showModal()
  load()
})
watch(() => [props.kind, props.id], close)
usePageReturn(refresh)
useVisibleAccessReview(() => !busy && graph.value && dialog.value?.open, refresh)
onDeactivated(close)
onBeforeUnmount(() => {
  graphRequest?.abort()
  detailRequest?.abort()
  dialog.value?.close()
})
</script>

<template>
  <Teleport to="body">
    <dialog ref="dialog" class="refs-drawer" :aria-label="heading" @cancel.prevent="close" @click.self="close">
      <div class="refs-layout">
        <header>
          <h3>{{ heading }}</h3>
          <UiButton custom-layout type="button" class="plain" aria-label="关闭资料" @click="close"><X :size="20" /></UiButton>
        </header>
        <div ref="content" class="records">
          <p class="summary">{{ title }}</p>
          <slot v-if="graph" />
          <div v-if="error" role="alert">{{ error }} <UiButton label="重试" variant="secondary" @click="load(offset)" /></div>
          <p v-else-if="!graph" role="status">正在查找关联资料…</p>
          <template v-else>
            <p v-if="isReport && !groups.length">没有找到你可查看的来源记录。请核对报告中的引用和说明。</p>
            <p v-if="!isReport && !graph.edges.length" class="limited">没有找到可查看的关联记录。仅凭这条提醒无法判断影响范围。</p>
            <section v-for="group in groups" :key="group.kind">
              <h4>{{ group.label }}</h4>
              <p v-if="!group.items.length">{{ graph.next_offset != null ? '本页未列出相关报告。' : '没有找到你可查看的直接引用报告。' }}</p>
              <div v-for="(node,index) in group.items" :key="node.key" class="source">
                <strong>{{ node.kind==='calculation' ? '第 '+(index+1)+' 条计算记录' : node.label }}</strong>
                <small v-if="node.versionText">{{ node.versionText }}</small>
                <p>{{ node.note }}</p>
                <template v-if="node.kind==='calculation'">
                  <UiButton custom-layout type="button" class="action" :aria-expanded="selected===node.id"
                    @click="selected===node.id ? clearDetail() : readDetail(node.id)">{{ selected===node.id ? '收起计算' : '查看怎么算的' }}</UiButton>
                  <div v-if="selected===node.id" class="calc">
                    <p v-if="calculationError" role="alert">{{ calculationError }} <UiButton label="重试" variant="ghost" @click="readDetail(node.id)" /></p>
                    <p v-else-if="!calculation" role="status">正在读取计算记录…</p>
                    <template v-else-if="calculation.parameters?.operation === 'template_report'">
                      <p v-if="calculation.result.source">{{ calculation.result.source }}</p>
                      <p v-else>{{ calculation.result.analysis_scope?.period }} · {{ calculation.parameters.filename }}</p>
                      <p>按「{{ calculation.result.metric }}」求合计<span v-if="calculation.result.analysis_scope?.rows_after != null">，共 {{ calculation.result.analysis_scope.rows_after }} 条记录</span></p>
                      <strong>合计 {{ calculation.result.total }}{{ calculation.result.unit === '单位未标注' ? '（原表未标单位）' : calculation.result.unit }}</strong>
                    </template>
                    <template v-else>
                      <p v-if="calculation.parameters?.filename">文件　{{ calculation.parameters.filename }}</p>
                      <p v-if="calculation.parameters?.query">问题　{{ calculation.parameters.query }}</p>
                      <p v-if="binding?.metric_name">指标　{{ binding.metric_name }}</p>
                      <p v-if="formula">计算方式　{{ formula }}</p>
                      <p v-if="calculation.result?.filter_note">筛选条件　{{ calculation.result.filter_note }}</p>
                      <p v-if="calculation.result?.rows != null">参与计算　{{ calculation.result.rows }} 行</p>
                      <p v-if="calculation.result?.answer?.[0]?.includes?.('检查范围为零金额')">逐行检查零金额、缺失、格式异常、负金额和已标注的冲销。同一笔可能命中多项，空白不作零，冲销需核对原单。</p>
                      <p v-if="metric?.value != null"><strong>当时结果　{{ metric.value }} {{ binding?.unit }}</strong></p>
                      <p v-if="metric?.missing">跳过 {{ metric.missing }} 条空值</p>
                      <p v-if="!formula && !calculation.parameters?.query">未记录可说明计算方式的内容，请核对原始数据。</p>
                    </template>
                  </div>
                </template>
                <RouterLink v-else-if="node.href && /^\/(data|docs|artifacts|insights)\?/.test(node.href)" :to="node.href" class="action" @click="close">
                  {{ node.kind==='report' ? '打开报告' : '打开来源' }}
                </RouterLink>
              </div>
            </section>
            <div v-if="offset || graph.next_offset != null" class="pages">
              <UiButton label="上一页" variant="secondary" :disabled="!offset" @click="load(offset-20)" />
              <span>第 {{ offset/20+1 }} 页</span>
              <UiButton label="下一页" variant="secondary" :disabled="graph.next_offset == null" @click="load(graph.next_offset)" />
            </div>
            <RouterLink class="action" :to="projectGraphLocation(kind, id, '', direction, 'list')" @click="close">在关系探索中查看</RouterLink>
          </template>
        </div>
        <footer><UiButton variant="primary" :label="isReport ? '返回成果' : '返回异常记录'" @click="close" /></footer>
      </div>
    </dialog>
  </Teleport>
</template>

<style scoped src="./references.css"></style>
<style scoped>
.summary,.calc { background:var(--surface-3,#f4f7fd); border-radius:12px; padding:12px 14px }
.limited { color:var(--muted) }
.records h4 { margin:0; font-size:16px }
.source { margin-top:14px; font-size:15px }
.source small { display:inline-block; margin-left:8px; color:var(--accent) }
.source p { color:var(--text-2); margin:4px 0 0 }
.action { display:inline-flex; align-items:center; background:none; cursor:pointer; padding:0; border:none; font:inherit; color:var(--accent); font-size:14px; font-weight:600; min-height:44px; text-decoration:none }
.action:hover { text-decoration:underline }
.action:focus-visible { outline-offset:-2px; border-radius:6px }
</style>
