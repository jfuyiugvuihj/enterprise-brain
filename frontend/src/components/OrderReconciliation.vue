<script setup>
import { computed, nextTick, onDeactivated, onUnmounted, reactive, ref, shallowRef, watch } from 'vue'
import { ClipboardList, Download, CircleCheck, CircleAlert, ChevronDown } from 'lucide-vue-next'
import RecordFinder from './ui/RecordFinder.vue'
import NumberSource from './NumberSource.vue'
import { UiButton, UiDialog, UiSelect } from './ui'
import { http } from '../lib/http'
import { usePageReturn } from '../composables/usePageReturn'
import { useVisibleAccessReview } from '../composables/useVisibleAccessReview'

const props = defineProps({
  files: { type: Array, required: true },
  finding: { type: Object, default: null },
})
const emit = defineEmits(['refresh'])
const opened = ref(false), busy = ref(''), error = ref(''), result = shallowRef(null)
const outcome = ref(null)
const detail = shallowRef(null)
watch(result, () => { detail.value = null })
function openAmount(index, row) {
  detail.value = { pair: { ...request.value, revision: result.value.revision, code: row?.id || '',
    index, shown: (row?.amounts || result.value.totals)[index] } }
}
const sources = reactive(['订单表', '回款表'].map(label => ({
  label, filename: '', version: '', columns: [], key: '', amount: '', loading: false, error: '',
})))
const available = computed(() => props.files.filter(file => file.version_id))
const controllers = new Map()
let running
const request = computed(() => {
  const [orders, receipts] = sources.map(s => ({
    filename: s.filename, version_id: s.version, key: s.key, amount: s.amount,
  }))
  return { orders, receipts }
})
const hasYuan = name => /(?:（元）|\(元\)|人民币元|CNY)$/i.test(name.trim())
const pinned = computed(() => props.finding && available.value.some(f =>
  f.filename === props.finding.filename && f.version_id === props.finding.version_id))
async function open() {
  opened.value = true
  if (!props.finding) return
  refresh()
  if (!pinned.value) return stale()
  await choose(sources[0], props.finding.filename)
  if (sources[0].columns.includes(props.finding.metric)) sources[0].amount = props.finding.metric
}
const matchedScope = computed(() => {
  const r = result.value, e = props.finding
  if (!r || !e || r.unresolved || !r.totals || r.matched !== e.rows || e.missing) return false
  const cents = Math.round(e.current * 100)
  return Number.isSafeInteger(cents) && Math.abs(e.current * 100 - cents) < 0.00001
    && String(cents) === r.totals[0].replace('.', '').replace(/^0+(?=\d)/,'')
})
const ready = computed(() => (!props.finding || (pinned.value && sources[0].version === props.finding.version_id
  && sources[0].amount === props.finding.metric)) && sources.every(s => s.version && s.key && hasYuan(s.amount) && s.key !== s.amount && !s.loading))
function describeOrder(row) {
  return { id: row.id, label: String(row.id), category: row.issue ? '待核对' : '已匹配',
    detail: row.issue || row.receipts.length + ' 次回款 · 未回款 ' + money(row.amounts[2]),
    keywords: [...(row.amounts || []), ...row.receipts.map(item => item.amount)].join(' ') }
}
function choices(names, taken) {
  return names.map(name => ({ value: name, label: name, disabled: name === taken }))
}
const totals = ['订单金额', '已回款', '未回款']
const money = n => n == null ? '待核对' : '¥' + n.replace(/\B(?=(\d{3})+(?!\d))/g, ',')
function revealOrder(event) {
  const detail = event.currentTarget
  if (detail.open) detail.scrollIntoView({ block:'nearest' })
}
function clear() {
  running?.abort()
  busy.value = error.value = ''
  result.value = null
}
function reset(source) {
  controllers.get(source)?.abort()
  Object.assign(source, { filename: '', version: '', columns: [], key: '', amount: '', loading: false, error: '' })
}
function close() {
  clear()
  sources.forEach(reset)
}
function stale() {
  close()
  error.value = '文件版本或查看范围已变化，请核对两份资料并重新选择。'
  emit('refresh')
}
watch(request, clear, { flush: 'sync' })
watch(opened, value => { if (!value) close() })
watch(available, files => {
  if (opened.value && sources.some(s => s.filename && !files.some(f => f.filename === s.filename && f.version_id === s.version))) stale()
})
onDeactivated(() => { opened.value = false })
onUnmounted(close)
function refresh() {
  if (opened.value && !busy.value) emit('refresh')
}
usePageReturn(refresh)
useVisibleAccessReview(() => opened.value && sources.some(s => s.version) && !busy.value, refresh)
function single(columns, pattern) {
  const list = columns.filter(name => pattern.test(name))
  return list.length === 1 ? list[0] : ''
}
async function choose(source, filename) {
  reset(source)
  const file = available.value.find(f => f.filename === filename)
  if (!file) return
  const controller = new AbortController()
  controllers.set(source, controller)
  source.filename = filename
  source.version = file.version_id
  source.loading = true
  try {
    const { data } = await http.get('/data-files/' + encodeURIComponent(filename) + '/preview', {
      params: { version_id: file.version_id }, signal: controller.signal,
    })
    if (controller.signal.aborted) return
    if (data.version_id !== file.version_id || data.filename !== filename) return stale()
    source.columns = data.columns.filter(name => typeof name === 'string')
    source.key = single(source.columns, /^(订单号|订单编号|订单编码|合同号|合同编号|单号)$/)
    source.amount = single(source.columns, source === sources[0]
      ? /^(订单金额|销售金额|订单总额|合同金额|金额)(（元）|\(元\)|人民币元|CNY)$/i
      : /^(到账金额|回款金额|实收金额|收款金额|金额)(（元）|\(元\)|人民币元|CNY)$/i)
    if (source.columns.length < 2) source.error = '至少需要编号、金额两列。请检查文件及查看范围。'
  } catch (e) {
    if (!controller.signal.aborted) {
      if ([403, 404, 409].includes(e.response?.status)) return stale()
      source.error = '没有读到列名，请重新选择文件。'
    }
  } finally {
    if (!controller.signal.aborted) source.loading = false
  }
}
async function check(download = false) {
  if (!ready.value || busy.value || (download && !result.value)) return
  const controller = new AbortController()
  running = controller
  busy.value = download ? '下载' : '核对'
  error.value = ''
  const payload = { ...request.value }
  if (download) payload.download_revision = result.value.revision
  else result.value = null
  try {
    const { data } = await http.post('/data-files/reconcile', payload, {
      signal: controller.signal, responseType: download ? 'blob' : 'json',
    })
    if (controller.signal.aborted) return
    if (download) {
      const a = document.createElement('a')
      a.href = URL.createObjectURL(data)
      a.download = '订单与回款核对.xlsx'
      a.click()
      setTimeout(() => URL.revokeObjectURL(a.href), 30000)
    } else {
      result.value = data
      await nextTick()
      outcome.value?.focus()
    }
  } catch (e) {
    if (controller.signal.aborted) return
    if ([403, 404, 409].includes(e.response?.status)) return stale()
    const issue = e.response?.data?.detail
    error.value = typeof issue === 'string' && /[\u4e00-\u9fff]/.test(issue)
      ? issue : (download ? '下载未完成，请检查权限或重新核对。' : '暂时无法核对，请检查所选资料。')
  } finally {
    if (!controller.signal.aborted) busy.value = ''
  }
}
</script>

<template>
  <UiButton size="sm" variant="secondary" data-testid="reconcile-open" @click="open">
    <ClipboardList :size="17" aria-hidden="true" />{{ finding ? '核对回款影响' : '订单与回款核对' }}
  </UiButton>
  <UiDialog v-model="opened" title="订单与回款核对" size="lg" layout="reconcile" :close-on-backdrop="false">
    <template #icon><ClipboardList :size="30" aria-hidden="true" /></template>
    <section class="check">
      <p v-if="finding" class="explain">已选用本次巡检的订单表和金额列。请选择同一范围的回款表，按订单号核实未回款金额。</p>
      <p v-else>按订单号合并回款，每笔订单只算一次。请选同一业务范围的两张表，仅核对你能查看的记录。</p>
      <div class="sources">
        <section v-for="(source,i) in sources" :key="source.label">
          <strong>{{ source.label }}</strong>
          <small v-if="source.version">第 {{ source.version.split(':v').at(-1) }} 版</small>
          <UiSelect class="source-file" searchable :model-value="source.filename" :disabled="!!busy || (i===0 && !!finding)" :aria-label="source.label"
            :placeholder="'请选择' + source.label" :options="choices(available.map(f => f.filename), sources[1-i].filename)"
            @update:model-value="choose(source, $event)" />
          <span v-if="source.loading" role="status">正在读取列名…</span>
          <span v-else-if="source.error" role="alert">{{ source.error }}</span>
          <template v-else-if="source.columns.length">
            <div v-for="field in ['key','amount']" :key="field" class="column-choice">
              <span>{{ field === 'key' ? '对应编号' : '金额（元）' }}</span>
              <UiSelect searchable v-model="source[field]" :disabled="!!busy || (!!finding && i===0 && field==='amount')" placeholder="请选择列"
                :aria-label="source.label + (field === 'key' ? '编号列' : '金额列')"
                :options="choices(source.columns, source[field === 'key' ? 'amount' : 'key'])" />
            </div>
          </template>
          <span v-if="source.amount && !hasYuan(source.amount)" role="alert">所选列未标明单位为元，请使用“金额（元）”这样的列名。</span>
        </section>
      </div>
      <p v-if="!ready && sources.some(s => s.columns.length >= 2 && (!s.key || !s.amount))" class="explain">请确认两张表中相互对应的编号列，并选择以元为单位的金额列。缺列时请更换表格。</p>
      <div class="action match">
        <UiButton variant="secondary" :disabled="!!busy || !ready" @click="check()">{{ busy === '核对' ? '正在核对…' : '核对匹配' }}</UiButton>
      </div>
      <p v-if="error" role="alert">{{ error }}</p>
      <section v-if="result" ref="outcome" class="outcome" tabindex="-1">
        <div role="status" :class="{ warn: result.unresolved }">
          <component :is="result.unresolved ? CircleAlert : CircleCheck" :size="22" aria-hidden="true" />
          <span>已匹配 {{ result.matched }} 笔订单，共 {{ result.receipt_count }} 次回款。
          <template v-if="result.unresolved">{{ result.unresolved }} 个编号待核对，未计入合计。</template></span>
        </div>
        <div v-if="result.totals" class="totals">
          <div v-for="(name,i) in totals" :key="name">{{ name }}<strong><button type="button" class="amount-link" title="查看订单与回款来源" @click="openAmount(i)">{{ money(result.totals[i]) }}</button></strong></div>
        </div>
        <div v-if="finding" class="impact" data-testid="impact-summary">
          <template v-if="matchedScope">
            <strong>已核实 · 这批订单尚有 {{money(result.totals[2])}} 未回款</strong>
            <p>两表按编号匹配，订单合计与巡检金额一致。请核实付款期限和到账时间，仅凭这两张表无法判断是否逾期或原因。</p>
          </template>
          <strong v-else>尚不能确定本次巡检的整体影响。请核对两表的编号、金额和范围，合计仅涵盖已匹配的订单。</strong>
        </div>
        <small v-if="result.rows.length > 1">筛选只改变下方明细，合计仍按全部已匹配订单计算。</small>
        <RecordFinder v-slot="{ rows }" :items="result.rows" :describe="describeOrder" label="查找订单明细" placeholder="订单编号、金额或待核对原因">
        <details v-for="row in rows" :key="row.id" @toggle="revealOrder">
          <summary>
            <ChevronDown :size="19" aria-hidden="true" /><strong>{{ row.id }}</strong>
            <span v-if="row.issue">{{ row.issue }}</span>
            <span v-else>{{ row.receipts.length }} 次回款<template v-if="row.receipts.length && row.receipts.length <= 3">　{{ row.receipts.map(entry => money(entry.amount).replace(/\.00$/, '')).join(' + ') }}</template> · 未回款 <button type="button" class="amount-link" title="查看这笔订单的回款" @click.stop.prevent="openAmount(2,row)">{{ money(row.amounts[2]) }}</button></span>
          </summary>
          <div v-for="(field,i) in ['orders','receipts']" :key="field">
            <div v-for="entry in row[field]" :key="entry.n">{{ sources[i].label }}第 {{ entry.n }} 条可见记录　{{ money(entry.amount) }}</div>
          </div>
        </details>
        </RecordFinder>
      </section>
    </section>
    <template #footer="{ close: dismiss }">
      <UiButton variant="secondary" @click="dismiss">{{ finding ? '返回异常详情' : '返回经营数据' }}</UiButton>
      <UiButton variant="primary" :disabled="!!busy || !result" @click="check(true)">
        <Download :size="16" aria-hidden="true" />{{ busy === '下载' ? '正在下载…' : '下载核对明细' }}
      </UiButton>
    </template>
  </UiDialog>
  <NumberSource v-if="detail && opened && result" :target="detail" @close="detail = null"/>
</template>

<style scoped>
.amount-link { font: inherit; font-weight: 700; cursor: pointer; padding: 3px 0; border: none; background: transparent; color: var(--accent); text-decoration: underline dashed; text-underline-offset: 4px; }
.impact {padding:12px 15px;margin-block:12px;border-radius:10px;background:var(--surface-3);color:var(--ink)}
.impact p {margin:5px 0 0;color:var(--ink-soft);font-size:14px}
.check { font-size:15px; line-height:1.65; overflow-wrap:anywhere; color:var(--text-1); }
p { margin:0 0 14px; }
.sources,.sources section,.totals { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:12px; }
.sources section { padding:16px; background:#f5f8fd; border-radius:12px; border:1px solid #d8e3f3; gap:10px; }
.sources small { text-align:right; color:var(--text-2); }
.sources section>.source-file,.sources section>span { grid-column:1/-1; }
label { font-size:14px; color:var(--text-2); }
.column-choice { min-width: 0; display: grid; gap: 5px; align-content: start; font-size: 14px; }
.sources :deep(.ui-select__trigger) { min-height: 44px; }
.explain { margin:10px 0; color:#576985; }
.action { display:flex; align-items:center; justify-content:center; gap:8px; margin:14px 0; }
.outcome { border-top:1px solid #dce6f4; padding:16px 0 2px; outline:none; }
[role=status], [role=alert] { padding:10px 14px; background:#e6f8ee; color:#166243; border-radius:10px; }
[role=alert],.warn { color:#884408; background:#fff4df; }
.totals { grid-template-columns:repeat(3,minmax(0,1fr)); gap:0; text-align:center; padding:14px 0; background:#edf5ff; border-radius:12px; margin:12px 0; }
.totals div+div { border-left:1px solid #d2def2; }
.totals strong { display:block; font-size:clamp(16px,2vw,24px); font-variant-numeric:tabular-nums; }
.totals div:last-child strong { color:#995300; }
details { border:1px solid #dce6f4; margin-top:8px; border-radius:10px; padding:10px 14px; }
summary { display:grid; grid-template-columns:auto minmax(90px,auto) minmax(0,1fr); gap:12px; align-items:center; cursor:pointer; list-style:none; min-height:32px }
summary::-webkit-details-marker { display:none }
summary strong { font-size:18px }
summary span { padding-left:20px; border-left:1px solid var(--border-2) }
details[open] summary svg { transform:rotate(180deg) }
details[open] summary { margin-bottom:6px }
.match :deep(button) { min-width:182px; min-height:48px; border:2px solid var(--accent); color:var(--accent); font-size:18px; font-weight:700 }
.sources strong { font-size:18px }
.sources small { font-size:14px; align-self:center }
.outcome [role=status] { display:flex; align-items:center; gap:10px; font-size:17px; font-weight:700 }
.outcome [role=status] svg { flex:none; fill:currentColor; stroke:white }
.totals { background:#e5f1ff; font-size:16px }
.totals strong { font-size:clamp(20px,2.15vw,32px); line-height:1.45 }
.totals div+div { border-color:#abc4e8 }
details>div { font-size:14px; color:var(--text-2); }
@media(max-width:720px) {
  .sources { grid-template-columns:1fr; }
  .sources section { padding:8px 10px; gap:4px; }
  .sources { gap:8px }
  .check>p:first-child { margin-bottom:8px; line-height:1.45 }
  .outcome { padding-top:8px }
  .action.match { margin:8px 0 }
  .totals { margin:8px 0 }
  .check { font-size:14px; }
  .sources strong { font-size:16px }
  .totals { font-size:14px; padding:10px 0 }
  .totals strong { font-size:clamp(14px,4.35vw,18px); }
  .match :deep(button) { width:100%; min-height:44px; font-size:16px }
  .outcome [role=status] { font-size:15px; gap:6px; padding:10px }
  summary { grid-template-columns:auto minmax(0,1fr); gap:4px 8px }
  summary span { grid-column:2; padding:0; border:0; font-size:13px }
  summary strong { font-size:16px }
  details { padding:8px 10px }
  .action { margin:10px 0; }
}
</style>

<style>
.ui-dialog[data-layout="reconcile"] .ui-dialog__panel { max-width:1100px; gap:16px; background:var(--surface-1,#fff); padding:22px 32px }
.ui-dialog[data-layout="reconcile"] .ui-dialog__head { align-items:center; border-bottom:1px solid var(--border-1); padding-bottom:14px }
.ui-dialog[data-layout="reconcile"] .ui-dialog__title { display:flex; gap:14px; align-items:center; font-size:26px }
.ui-dialog[data-layout="reconcile"] .ui-dialog__title svg { color:var(--accent) }
.ui-dialog[data-layout="reconcile"] .ui-dialog__foot { border-top:1px solid var(--border-1); padding-top:16px }
.ui-dialog[data-layout="reconcile"] .ui-dialog__foot .ui-button { min-width:168px; min-height:46px; font-size:16px }
@media (max-width:720px) {
  .ui-dialog[data-layout="reconcile"] { padding:6px }
  .ui-dialog[data-layout="reconcile"] .ui-dialog__panel { padding:8px 14px 12px; gap:10px }
  .ui-dialog[data-layout="reconcile"] .ui-dialog__head { padding-bottom:6px }
  .ui-dialog[data-layout="reconcile"] .ui-dialog__title { gap:8px; font-size:20px }
  .ui-dialog[data-layout="reconcile"] .ui-dialog__title svg { width:24px }
  .ui-dialog[data-layout="reconcile"] .ui-dialog__foot { padding-top:10px }
  .ui-dialog[data-layout="reconcile"] .ui-dialog__foot .ui-button { min-width:0; flex:1; font-size:14px; padding:0 4px }
}
</style>
