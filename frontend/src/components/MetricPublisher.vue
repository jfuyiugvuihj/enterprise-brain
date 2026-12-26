<script setup>
import { computed, ref } from 'vue'
import { FileText } from 'lucide-vue-next'
import { http } from '../lib/http'
import { UiButton, UiDialog, UiSelect } from './ui'

defineProps({ review: Object, admin: Boolean, busy: Boolean, error: String })
const emit = defineEmits(['publish'])
const show = ref(false)
const tables = ref([])
const columns = ref([])
const state = ref('')
const warning = ref('')
const attempted = ref(false)
const draft = ref({ metric_name: '', metric_id: '', definition_text: '', definition_version: '1', dataset: '',
  unit: '元', period_type: 'month', sharing: 'personal', examples: '', filterField: '', filterValue: '' })
const operation = ref('SUM')
const first = ref('')
const second = ref('')
const aliases = ref('')
const methods = { SUM: '合计', MEAN: '平均值', COUNT: '计数', DIFFERENCE: '两列合计相减', RATIO: '两列合计相除' }
const pair = computed(() => ['DIFFERENCE', 'RATIO'].includes(operation.value))
const symbol = computed(() => operation.value === 'DIFFERENCE' ? '-' : '/')
const formula = computed(() => pair.value
  ? 'SUM(' + first.value + ') ' + symbol.value + ' SUM(' + second.value + ')'
  : operation.value + '(' + first.value + ')')
const summary = computed(() => pair.value
  ? first.value + '合计 ' + (symbol.value === '-' ? '−' : '÷') + ' ' + second.value + '合计'
  : first.value === '*' ? '统计记录总数' : first.value + '的' + methods[operation.value])
let token = 0
async function loadTables() {
  show.value = true
  if (tables.value.length) return
  const id = ++token
  state.value = 'loading'
  try {
    const { data } = await http.get('/data-files')
    if (id !== token) return
    tables.value = data.files.map(row => row.filename)
    state.value = tables.value.length ? 'ready' : 'empty'
  } catch { if (id === token) state.value = 'error' }
}
async function loadColumns() {
  const name = draft.value.dataset
  const id = ++token
  columns.value = []
  first.value = second.value = draft.value.filterField = draft.value.filterValue = ''
  if (!name) { state.value = 'ready'; return }
  state.value = 'columns'
  try {
    const { data } = await http.get('/data-files/' + encodeURIComponent(name) + '/preview')
    if (id !== token) return
    columns.value = data.columns
    state.value = columns.value.length ? 'ready' : 'missing'
  } catch { if (id === token) state.value = 'missing' }
}
function methodChanged() {
  if (first.value === '*') first.value = ''
  second.value = ''
  if (operation.value === 'RATIO') draft.value.unit = '%'
  else if (operation.value === 'COUNT') draft.value.unit = '条'
  else if (['%', '条'].includes(draft.value.unit)) draft.value.unit = '元'
}
function submit() {
  if (state.value !== 'ready') return
  attempted.value = false
  warning.value = ''
  const terms = [...new Set(aliases.value.split(/[，,、]/).map(word => word.trim()).filter(Boolean))]
  if (terms.length > 12 || terms.some(word => word.length > 80)) warning.value = '最多填写 12 个别名，每个最多 80 字。'
  else if (!first.value || (pair.value && !second.value)) warning.value = '请选择要计算的列。'
  else if (pair.value && first.value === second.value) warning.value = '请选两个不同的列。'
  else if (!draft.value.metric_name || !draft.value.definition_text || !draft.value.definition_version || !draft.value.unit)
    warning.value = '请填写名称、定义、版本号和单位。'
  if (warning.value) return
  attempted.value = true
  emit('publish', { ...draft.value, metric_id: draft.value.metric_id || draft.value.metric_name,
    filterValue: draft.value.filterField ? draft.value.filterValue : '', formula: formula.value, aliases: terms })
}
</script>

<template>
  <UiButton label="发布计算规则" variant="primary" @click="loadTables" />
  <UiDialog v-model="show" size="lg" title="发布计算规则" :busy="busy" :close-on-backdrop="false" :close-on-esc="!busy">
    <form id="metric-rule" class="rule" data-testid="graph-publish-definition" @submit.prevent="submit">
      <div class="rule-note rule-source"><FileText :size="18" /><span>依据 {{ review.verified_document }} · 第 {{ review.verified_document_version }} 版 · {{ review.verified_section }}</span></div>
      <fieldset :disabled="busy">
        <legend>名称与用法</legend>
        <label>指标名称<input v-model.trim="draft.metric_name" required maxlength="80" placeholder="例如净销售额"></label>
        <label>别名（选填）<input v-model="aliases" placeholder="例如实收销售额，多个用逗号分开"></label>
        <label>定义<textarea v-model.trim="draft.definition_text" rows="2" required maxlength="500" placeholder="说明哪些金额需要计入或扣除" /></label>
        <label>规则版本<input v-model.trim="draft.definition_version" required maxlength="100"></label>
      </fieldset>
      <fieldset :disabled="busy">
        <legend>计算方式</legend>
        <p v-if="state === 'loading'" role="status">正在读取可用数据表…</p>
        <p v-else-if="state === 'empty' || state === 'error'" role="alert">
          {{ state === 'empty' ? '暂无可选数据表，请先到资料中心上传经营表。' : '暂时无法读取数据表。' }}
          <UiButton custom-layout type="button" @click="loadTables">重新读取</UiButton>
        </p>
        <UiSelect searchable label="数据表" v-model="draft.dataset" :options="tables" placeholder="请选择数据表" @change="loadColumns" />
        <label>计算方式<select aria-label="计算方式" v-model="operation" @change="methodChanged">
          <option v-for="(label, key) in methods" :key="key" :value="key">{{ label }}</option>
        </select></label>
        <p v-if="state === 'columns'" role="status">正在读取列名…</p>
        <p v-if="state === 'missing'" role="alert">没有读到可用列，请核对数据表和查看权限。<UiButton custom-layout type="button" @click="loadColumns">重试</UiButton></p>
        <UiSelect searchable :label="pair ? '第一列' : '统计列'" v-model="first"
          :options="operation === 'COUNT' ? [{ label: '全部记录', value: '*' }, ...columns] : columns" />
        <UiSelect v-if="pair" searchable :label="symbol === '-' ? '减去哪一列' : '除以哪一列'" v-model="second"
          :options="columns.map(col => ({ label: col, value: col, disabled: first === col }))" />
        <label>单位<input v-model.trim="draft.unit" required maxlength="30"></label>
        <label>周期<select aria-label="周期" v-model="draft.period_type">
          <option v-for="(title, key) in {day:'日',month:'月',quarter:'季',year:'年',event:'事件'}" :value="key" :key="key">{{ title }}</option>
        </select></label>
        <label>谁能用<select aria-label="谁能用" v-model="draft.sharing">
          <option value="personal">仅登记关系的账号</option>
          <option v-if="admin" value="authorized">有权访问相关资料的员工</option>
        </select></label>
        <details>
          <summary>限定数据、补充问法或沿用已有编号</summary>
          <UiSelect searchable label="筛选列" v-model="draft.filterField" :options="[{ label: '不限', value: '' }, ...columns]" />
          <label v-if="draft.filterField">只统计值为<input v-model.trim="draft.filterValue" required></label>
          <label>示例问法<textarea v-model="draft.examples" rows="2" maxlength="1932" placeholder="每行一条，用 {月份} 代替年月" /></label>
          <label>指标编号<input v-model.trim="draft.metric_id" maxlength="100" placeholder="默认使用指标名称，换版时沿用原编号"></label>
        </details>
      </fieldset>
      <div v-if="first && (!pair || second)" class="rule-note" aria-live="polite">计算预览 · {{ summary }}（{{ draft.unit }}）
        <span v-if="draft.filterField">只统计{{ draft.filterField }}为{{ draft.filterValue }}的记录</span>
      </div>
    </form>
    <template #footer="{ close }">
      <p v-if="warning || (attempted && error)" role="alert" class="rule-warning">{{ warning || error }}</p>
      <UiButton label="取消" variant="ghost" :disabled="busy" @click="close" />
      <UiButton custom-layout type="submit" form="metric-rule" class="rule-publish" :disabled="busy || state !== 'ready'">{{ busy ? '正在发布…' : '发布规则' }}</UiButton>
    </template>
  </UiDialog>
</template>

<style scoped>
.rule { display: grid; gap: 1rem; min-width: 0; padding: .3rem; }
.rule fieldset { min-width: 0; margin: 0; padding: 1rem; border: 1px solid var(--border-1,#d5e2f5); border-radius: .8rem; display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: .95rem; }
.rule legend { padding: 0 .35rem; font-weight: 700; font-size: 1rem; }
.rule label { display: grid; align-content: start; gap: .35rem; min-width: 0; color: var(--text-1); }
.rule :is(input,select,textarea) { font: inherit; min-width: 0; width: 100%; box-sizing: border-box; color: inherit; background: var(--surface-1); border: 1px solid var(--border-1,#d5e2f5); border-radius: .5rem; padding: .65rem; }
.rule p,.rule details { grid-column: 1/-1; margin: 0; }
.rule details label { margin-top: .7rem; }
.rule-note { display: flex; gap: .5rem; flex-wrap: wrap; padding: .8rem 1rem; background: var(--brand-soft,#eef5ff); color: var(--text-1); overflow-wrap: anywhere; border-radius: .65rem; }
.rule .rule-source { display: grid; grid-template-columns: auto 1fr; }
.rule summary,.rule button { color: var(--accent); cursor: pointer; }
.rule-warning { flex: 1; font-size: .85rem; color: var(--danger); overflow-wrap: anywhere; margin: 0; }
.rule-publish { padding: .68rem 1.1rem; background: var(--accent); color: white; border-radius: .6rem; border: none; font: inherit; cursor: pointer; }
.rule-publish:disabled { opacity: .55; cursor: default; }
@media(max-width:640px) { .rule fieldset { grid-template-columns: minmax(0,1fr); } }
</style>
