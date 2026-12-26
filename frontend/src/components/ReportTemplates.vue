<script setup>
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { CheckCircle2, ChevronLeft, FileText, PenLine } from 'lucide-vue-next'
import { UiButton, UiDialog, UiSelect } from './ui'
import { http } from '../lib/http'
import { downloadArtifactFile } from '../lib/artifacts'

const props = defineProps({ seed: Object, shortcut: String, initialTemplate: String })
const emit = defineEmits(['generated'])
const endpoint = '/report-templates'
const open = ref(false), busy = ref(''), message = ref(''), error = ref(''), completed = ref('')
const templates = ref([]), tables = ref([]), columns = ref(null), current = ref(null)
const model = ref({}), dataset = ref(''), baseline = ref(''), blocked = ref(false)
const labels = { summary: '汇总与趋势图', detail: '明细附录' }
const errors = {
  no_rows: '这段时间没有可用记录，请调整日期或选择其他数据表。',
  invalid_dates: '请检查日期顺序，每次最多选择两年。',
  check_cells: '日期或数值有缺失、合并或重复，请先核对原表。',
  invalid_fields: '请选择可用的日期列和可以合计的数值列。',
  mixed_units: '单位或币种不一致，请先核对原表。',
  narrow_period: '记录超过 1500 条，请缩短日期范围。',
  source_unavailable: '暂时无法使用这份资料，请确认权限或改选其他数据。',
  source_changed: '数据版本有变化，请重新打开模板核对。',
  template_changed: '模板已在其他窗口保存，请重新打开核对。',
  unreadable: '无法读取这张表，请核对日期和数值列。',
}
function fail(e) {
  const code = e?.response?.data?.detail
  blocked.value = busy.value === 'load' || code === 'template_changed' || code === 'source_changed'
  error.value = typeof code === 'string' && Object.hasOwn(errors, code)
    ? errors[code]
    : busy.value === 'load' ? '未能读取报告模板，请重新读取。'
      : busy.value === 'fields' ? '未能读取表格内容，请检查资料权限或重新选表。'
        : '未能确认操作结果，请先在成果中心核对报告和已存模板。'
}
const recipes = computed(() => templates.value.map(r => ({ value: r.id,
  label: r.settings.name + ' · ' + r.settings.start + ' 至 ' + r.settings.end })))
const choices = computed(() => tables.value.map(d => ({ value: d.id, label: d.filename })))
const sameSource = computed(() => current.value && current.value.dataset_id === dataset.value &&
  ['metric','date_column'].every(k => current.value.settings[k] === model.value[k]))
const retained = computed(() => sameSource.value ? Object.entries(current.value.parts)
  .filter(([key]) => !model.value.update_parts.includes(key)) : [])
watch(() => JSON.stringify(model.value), () => {
  if (!busy.value && !blocked.value) message.value = error.value = ''
}, { flush: 'sync' })
function newTemplateId() {
  // Private intranet HTTP sites can use getRandomValues even without randomUUID.
  const bytes = crypto.getRandomValues(new Uint8Array(16))
  bytes[6] = bytes[6] & 15 | 64
  bytes[8] = bytes[8] & 63 | 128
  return Array.from(bytes, b => b.toString(16).padStart(2, '0')).join('')
}
const dirty = computed(() => JSON.stringify(model.value) !== baseline.value)
const saved = ref(false)
const valid = computed(() => !blocked.value && columns.value && model.value.name?.trim() &&
  model.value.metric && model.value.date_column && model.value.start && model.value.end &&
  model.value.start <= model.value.end && model.value.update_parts?.length)
const scheduleText = computed(() => {
  const status = current.value?.schedule_result
  if (!status) return ''
  return status === 'generated' ? '上次周报已生成，可在成果中心查看。'
    : '上次周报未生成。' + (errors[status] || '请检查数据后再手动生成。')
})
function reset() {
  saved.value = false
  blocked.value = false
  current.value = columns.value = null
  completed.value = dataset.value = message.value = error.value = ''
  model.value = { name: '', filename: '', version: '', date_column: '', metric: '', note: '',
    start: '', end: '', weekly: false, update_parts: ['summary', 'detail'] }
  baseline.value = JSON.stringify(model.value)
}
const pending = ref(null)
const keep = ref(null)
let previousFocus
function guard(action) {
  if (busy.value || pending.value) return
  if (!dirty.value) return action()
  previousFocus = document.activeElement
  pending.value = action
  nextTick(() => keep.value?.focus())
}
function decide(discard) {
  const action = pending.value
  pending.value = null
  if (discard) action?.()
  nextTick(() => { if (open.value) previousFocus?.focus() })
}
function close() {
  if (pending.value) decide(false)
  else guard(() => { open.value = false })
}
onMounted(() => {
  if (props.initialTemplate) start(props.initialTemplate)
})
async function start(initialId = '') {
  reset()
  open.value = true
  busy.value = 'load'
  blocked.value = false
  templates.value = tables.value = []
  try {
    const { data } = await http.get(endpoint)
    templates.value = data.templates
    tables.value = data.datasets
    if (initialId) {
      if (templates.value.some(t => t.id === initialId)) await select(initialId)
      else error.value = '这份模板已不可用，请重新选择模板或检查资料权限。'
    } else if (props.shortcut) {
      if (templates.value.some(t => t.id === props.shortcut)) await select(props.shortcut)
      else error.value = '这份模板已不可用，请到我的账号重新选择常用报告。'
    } else if (props.seed) {
      const match = data.datasets.find(d => d.filename === props.seed.filename && d.version === props.seed.version)
      if (!match) {
        error.value = '原分析的版本已变动或无法查看，请重新选择数据表和日期。'
        return
      }
      Object.assign(model.value, props.seed, { name: props.seed.metric + '分析报告' })
      await loadFields(match.id, true)
      if (columns.value && !error.value && model.value.version === props.seed.version) {
        message.value = '已带入本次分析，生成时会保存模板。'
      }
    }
    if (!data.datasets.length) message.value = '还没有可用的数据表，请先到资料中心添加或申请访问。'
  } catch (e) { fail(e) }
  finally { busy.value = '' }
}
async function loadFields(id, restore = false) {
  const data = tables.value.find(x => x.id === id)
  dataset.value = id
  columns.value = null
  error.value = message.value = ''
  if (!data) return
  const m = model.value
  if (!restore) {
    m.metric = m.date_column = ''
    m.update_parts = ['summary', 'detail']
  }
  m.filename = data.filename
  busy.value = 'fields'
  try {
    const { data: options } = await http.get(endpoint + '/fields', { params: { filename: m.filename, dataset_id: id } })
    columns.value = options
    if (restore && m.version !== options.version) {
      message.value = '数据表已更新到第 ' + options.number + ' 版，请核对统计项目和日期。'
    }
    m.version = options.version
    if (!options.metrics.includes(m.metric)) m.metric = ''
    if (!options.dates.includes(m.date_column)) m.date_column = options.dates.length === 1 ? options.dates[0] : ''
    if (!options.metrics.length || !options.dates.length) error.value = '需要包含具体日期和可合计数值的数据表，请重新选择。'
    if (restore) baseline.value = JSON.stringify(m)
  } catch (e) { fail(e) }
  finally { busy.value = '' }
}
async function select(id) {
  reset()
  const row = templates.value.find(t => t.id === id)
  if (!row) return
  current.value = row
  model.value = { ...row.settings, update_parts: [...row.settings.update_parts] }
  baseline.value = JSON.stringify(model.value)
  await loadFields(row.dataset_id, true)
}
async function submit(action) {
  if (!valid.value || busy.value) return
  busy.value = action
  message.value = error.value = ''
  try {
    const wasWeekly = current.value?.settings.weekly
    const { data } = await http.post(endpoint, { id: current.value?.id || newTemplateId(),
      revision: current.value?.revision || 0, dataset_id: dataset.value, settings: model.value, action },
      { timeout: 90000 })
    current.value = data
    saved.value = true
    baseline.value = JSON.stringify(model.value)
    templates.value = [data, ...templates.value.filter(r => r.id !== data.id)]
    if (action === 'generate') {
      completed.value = data.last_artifact
      emit('generated')
    } else message.value = '模板已保存。' + (model.value.weekly ? '已安排每周一生成。' : wasWeekly ? '已停止每周生成，已有报告仍可查看。' : '本次没有生成报告。')
  } catch (e) { fail(e) }
  finally { busy.value = '' }
}
async function download() {
  error.value = ''
  busy.value = 'download'
  try { await downloadArtifactFile(completed.value) }
  catch { error.value = '没能下载，请在成果中心检查报告和访问权限。' }
  finally { busy.value = '' }
}
defineExpose({ start, open })
</script>

<template>
  <UiButton v-if="!shortcut" class="recipe-launch" :variant="seed ? 'secondary' : 'primary'" size="sm" @click="start()"><FileText v-if="!seed" :size="17" />{{ seed ? '存为报告模板' : '报告定制' }}</UiButton>
  <UiDialog :model-value="open" :title="pending ? '放弃未保存的修改？' : '报告定制'" :size="pending ? 'sm' : 'lg'" :layout="pending ? 'report-discard' : 'report-recipe'" :busy="!!busy"
    :close-on-backdrop="false" @update:model-value="close">
    <template v-if="!pending" #icon><FileText :size="25" /><UiButton variant="ghost" :aria-label="seed || shortcut ? '返回原对话' : '返回成果中心并关闭'" :disabled="!!busy" @click="close"><ChevronLeft :size="22" /></UiButton></template>
    <div v-if="pending" role="alert">之前保存的模板和报告都会保留。</div>
    <div v-show="!pending">
    <div v-if="completed" class="recipe-done" role="status">
      <CheckCircle2 :size="24" /><div><strong>报告已生成</strong><div>{{ model.name }} · 模板已保存</div>
        <div v-if="current.parts.summary && current.parts.summary === current.parts.detail">汇总与明细 · {{ current.parts.summary }}</div>
        <template v-else><div v-for="(label, key) in current.parts" :key="key">{{ labels[key] }} · {{ label }}</div></template>
      </div>
    </div>
    <div v-else-if="busy === 'load'" role="status">正在读取模板和数据表…</div>
    <fieldset v-else class="recipe-grid" :disabled="!!busy">
      <div class="recipe-choice">
        <UiSelect label="已存模板" :options="recipes" :model-value="current?.id || ''" searchable
          placeholder="选择模板" empty-text="还没有保存的模板" data-testid="recipe-saved" @change="id => guard(() => select(id))" />
        <UiButton variant="secondary" @click="guard(() => select(''))">新建模板</UiButton>
      </div>
      <label>模板名称<input v-model="model.name" placeholder="例如 交付周报" maxlength="48" /></label>
      <UiSelect label="数据表" :options="choices" searchable :model-value="dataset" data-testid="recipe-source"
        placeholder="输入表名查找" @change="loadFields" />
      <UiSelect label="统计项目" v-model="model.metric" :options="columns?.metrics || []" searchable
        data-testid="recipe-metric" :disabled="!columns" :placeholder="busy === 'fields' ? '正在读取…' : '选择要合计的数值列'" />
      <UiSelect v-if="columns?.dates.length > 1" v-model="model.date_column" label="按哪一列统计日期" :options="columns.dates" />
      <div class="recipe-dates">
        <div>日期范围 <small v-if="columns">第 {{ columns.number }} 版 · {{ model.date_column }}</small></div>
        <div><input v-model="model.start" type="date" aria-label="开始日期" />至<input v-model="model.end" type="date" aria-label="结束日期" /></div>
      </div>
      <div class="recipe-parts">
        <strong>更新内容</strong>
        <label v-for="(label, key) in labels" :key="key"><input v-model="model.update_parts" :value="key" type="checkbox" />{{ label }}</label>
        <small v-if="!model.update_parts.length">请至少选一项。</small>
        <small v-else-if="retained.length" v-for="[key, label] in retained" :key="key">{{ labels[key] }}沿用上次结果 · {{ label }}</small>
        <small v-else>{{ sameSource && Object.keys(current.parts).length ? '只更新勾选的部分，其他内容沿用上次结果。' : '首次生成或更换统计项目时，只包含勾选的部分。' }}</small>
      </div>
      <label class="recipe-note">我的说明
        <PenLine :size="17" /><textarea v-model="model.note" rows="3" maxlength="500" placeholder="写下需要保留的说明，更新数据时会保留这段文字。" />
      </label>
      <div class="recipe-week">
        <label><input v-model="model.weekly" type="checkbox" />每周一生成上周报告</label>
        <small v-if="model.weekly">北京时间 8:10 按最新可用版本更新汇总和明细，保留我的说明。仅本人使用。</small>
      </div>
    </fieldset>
    </div>
    <template #footer>
      <template v-if="pending">
        <UiButton ref="keep" @click="decide(false)">继续编辑</UiButton>
        <UiButton variant="danger" @click="decide(true)">放弃修改</UiButton>
      </template>
      <template v-else>
      <div v-if="error" role="alert">{{ error }}
        <UiButton v-if="blocked" variant="ghost" size="sm" @click="guard(start)">重新读取模板</UiButton>
      </div>
      <div v-else-if="message || busy === 'generate' || (model.end && model.start > model.end) || (scheduleText && !completed && !dirty)" role="status">
        {{ busy === 'generate' ? '正在生成报告…' : model.start > model.end ? '结束日期不能早于开始日期。' : message || scheduleText }}
      </div>
      <template v-if="completed">
        <UiButton variant="secondary" :disabled="!!busy" @click="close">{{ seed || shortcut ? '返回原对话' : '返回成果中心' }}</UiButton>
        <UiButton variant="primary" :loading="busy === 'download'" @click="download">下载 PDF</UiButton>
      </template>
      <template v-else>
        <UiButton variant="ghost" :disabled="!!busy" @click="close">{{ saved && !dirty ? '完成' : '取消' }}</UiButton>
        <UiButton variant="secondary" :disabled="!valid || !!busy" :loading="busy === 'save'" @click="submit('save')">保存模板</UiButton>
        <UiButton variant="primary" :disabled="!valid || !!busy" :loading="busy === 'generate'" @click="submit('generate')">生成报告</UiButton>
      </template>
      </template>
    </template>
  </UiDialog>
</template>

<style>
[data-layout="report-discard"] .ui-dialog__panel { padding:22px; gap:16px; max-width:400px; }
[data-layout="report-discard"] .ui-dialog__title { font-size:18px; line-height:1.5; }
[data-layout="report-discard"] .ui-dialog__body { font-size:15px; color:var(--text-2); }
[data-layout="report-discard"] .ui-dialog__foot { flex-wrap:wrap; }
[data-layout="report-discard"] .ui-dialog__foot button { min-height:44px; padding-inline:12px; }
.ui-dialog[data-layout="report-recipe"] { background: rgb(21 39 72 / 16%); padding: 16px; }
[data-layout="report-recipe"] .ui-dialog__panel { max-width: 760px; max-height: calc(100dvh - 32px); overflow: hidden; gap: 20px; padding: 26px 30px 20px; border-radius: 15px; }
[data-layout="report-recipe"] .ui-dialog__title { display:flex; gap:10px; align-items:center; font-size:22px; }
[data-layout="report-recipe"] .ui-dialog__title svg { color:#245aeb; }
[data-layout="report-recipe"] .ui-dialog__body { flex-shrink:1; padding: 3px; }
[data-layout="report-recipe"] .ui-dialog__foot { border-top:1px solid #dfe7f4; padding-top:16px; flex-wrap:wrap; }
[data-layout="report-recipe"] .ui-dialog__foot div[role] { flex-basis:100%; font-size:14px; color:#22519a; overflow-wrap:anywhere; }
[data-layout="report-recipe"] .ui-dialog__foot div[role=alert] { color:#b42230; }
.recipe-grid { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:16px 22px; min-width:0; border:0; padding:0; margin:0; color:#152644; }
.recipe-grid > *, .recipe-choice > * { min-width:0; }
.recipe-grid label,.recipe-dates,.recipe-parts { font-size:15px; font-weight:600; }
.recipe-grid .ui-select__label { color:inherit; margin:0; }
.recipe-grid .ui-select { gap:5px; }
.recipe-choice { display:grid; grid-template-columns:minmax(0,1fr) auto; align-items:start; gap:8px; }
.recipe-choice > .ui-button { margin-top: 28px; }
[data-layout="report-recipe"] .ui-dialog__title .ui-button { display:none; }
.recipe-grid :is(input:not([type=checkbox],[type=search]),textarea) { box-sizing:border-box; width:100%; min-width:0; min-height:40px; border-radius:8px; background:white; color:#162745; border:1px solid #bdcfea; padding:7px 12px; font:inherit; font-weight:400; line-height:1.5; }
.recipe-grid :is(input,textarea):focus-visible { outline:2px solid #4378ed; outline-offset:1px; }
.recipe-grid > label input, .recipe-grid textarea,.recipe-dates > div + div { margin-top:5px; display:block; }
.recipe-dates > div + div { display:grid; grid-template-columns:minmax(0,1fr) auto minmax(0,1fr); align-items:center; gap:10px; max-width:540px; font-weight:400; }
.recipe-grid > :is(.recipe-parts,.recipe-note,.recipe-week,.recipe-dates) { grid-column:1/-1; }
.recipe-parts { display:flex; flex-wrap:wrap; align-items:center; gap:8px 24px; padding:15px 19px; border-radius:10px; background:#edf4ff; }
.recipe-grid :is(.recipe-parts,.recipe-week) label { display:flex; align-items:center; gap:8px; font-weight:500; cursor:pointer; }
.recipe-grid input[type=checkbox] { width:18px; height:18px; accent-color:#2259eb; margin:0; }
.recipe-grid small { display:block; flex-basis:100%; color:#526986; font-size:13px; font-weight:400; overflow-wrap:anywhere; }
.recipe-dates small { display:inline; margin-left:8px; }
.recipe-note { position:relative; }
.recipe-note svg { position:absolute; top:42px; left:14px; color:#587093; }
.recipe-grid .recipe-note textarea { resize:vertical; padding-left:42px; min-height:76px; }
.recipe-done { display:flex; gap:12px; align-items:flex-start; border-radius:12px; padding:18px; color:#116848; background:#edfbf4; overflow-wrap:anywhere; }
.recipe-done svg { flex-shrink:0; }
@media(max-width:650px) {
  .ui-dialog[data-layout="report-recipe"] { padding:0; }
  .ui-dialog[data-layout="report-recipe"] .ui-dialog__panel { max-width:100vw; width:100vw; max-height:100dvh; height:100dvh; padding:14px 16px max(12px,env(safe-area-inset-bottom)); gap:12px; border-radius:0; }
  [data-layout="report-recipe"] .ui-dialog__body { flex:1 1 auto; }
  [data-layout="report-recipe"] .ui-dialog__titles { width:100%; }
  [data-layout="report-recipe"] .ui-dialog__title { position:relative; justify-content:center; font-size:18px; min-height:44px; }
  [data-layout="report-recipe"] .ui-dialog__title > svg, [data-layout="report-recipe"] .ui-dialog__close { display:none; }
  .ui-dialog[data-layout="report-recipe"] .ui-dialog__title .ui-button { position:absolute; left:0; display:inline-flex; }
  .recipe-choice > .ui-button { margin-top:24px; }
  [data-layout="report-recipe"] .ui-dialog__foot { gap:6px; padding-top:10px; }
  [data-layout="report-recipe"] .ui-dialog__foot .ui-button { padding-inline:10px; min-height:44px; }
  .recipe-grid { grid-template-columns:minmax(0,1fr); gap:9px; }
  .recipe-grid .recipe-note textarea { height:76px; }
  .analysis-result-actions:has(.recipe-launch) { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:8px; }
  .analysis-result-actions:has(.recipe-launch) p { grid-column:1/-1; }
  .analysis-result-actions:has(.recipe-launch) .ui-button { width:100%; padding-inline:6px; }
  .analysis-result-actions:has(.recipe-launch) .ui-button:last-child:nth-of-type(odd) { grid-column:1/-1; }
  .recipe-parts { gap:6px 12px; padding:12px; }
  .recipe-parts strong { flex-basis:100%; }
  .recipe-dates > div + div { gap:5px; }
  .recipe-dates input[type=date] { padding-inline:5px; font-size:14px; }
  .recipe-grid label { font-size:14px; }
  .recipe-grid :is(.recipe-week,.recipe-parts) label { min-height:32px; }
}
</style>
