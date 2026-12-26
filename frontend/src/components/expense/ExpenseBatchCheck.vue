<script setup>
import { computed, nextTick, onDeactivated, onUnmounted, ref, shallowRef, watch } from 'vue'
import { UiButton, UiDialog } from '../ui'
import { http } from '../../lib/http'
import { normalizeError } from '../../lib/errcodes'
import { usePageReturn } from '../../composables/usePageReturn'
import { useVisibleAccessReview } from '../../composables/useVisibleAccessReview'
import RecordFinder from '../ui/RecordFinder.vue'
import ExpenseTypeField from './ExpenseTypeField.vue'

const props = defineProps({ materials: Object, departmentKey: String, canExport: Boolean })
const open = ref(false), entries = ref([]), result = shallowRef(null)
const error = ref(''), busy = ref(''), summary = ref(null), edit = ref(0)
const fields = ref([])
const errorRow = ref(null)
const rowError = computed(() => errorRow.value != null && errorRow.value === entries.value[edit.value]?.id)
const lodging = item => /住宿|酒店|宾馆/.test(item.expense_type)
const unknown = computed(() => result.value?.rows.filter(row => row.standard == null) || [])
const confirmed = computed(() => result.value?.rows.filter(row => row.standard != null) || [])
function describeExpense(row) {
  const category = row.standard == null ? '标准待确认' : Number(row.excess) > 0 ? '超出标准' : '未超标准'
  return { id: row.number, label: '第 ' + row.number + ' 笔 ' + (row.city || '') + row.type, category,
    detail: [row.date, row.amount + ' 元', row.missing.length ? '缺少' + row.missing.join('、') : '材料已勾选'].join(' · '),
    keywords: [row.status, row.notice, row.standard, row.excess, row.missing.length ? '缺少材料' : ''].join(' ') }
}
let serial = 0, request
function add() {
  const previous = entries.value.at(-1)
  entries.value.push({ id: ++serial, expense_type: previous?.expense_type || '住宿费',
    expense_date: previous?.expense_date || '', lodging_city: '', amount: '', materials: [] })
  edit.value = entries.value.length - 1
}
function remove(index) {
  entries.value.splice(index, 1)
  edit.value = Math.min(index, entries.value.length - 1)
}
function invalidate() {
  request?.abort()
  busy.value = ''
  if (result.value) error.value = '费用信息已修改，请重新核对。'
  else if (errorRow.value != null) error.value = ''
  errorRow.value = null
  result.value = null
}
watch([entries, () => props.departmentKey], invalidate, { deep: true, flush: 'sync' })
watch(open, value => {
  if (value && !entries.value.length) add()
  if (!value) {
    invalidate()
    entries.value = []
    error.value = ''
  }
})
onDeactivated(() => { open.value = false })
onUnmounted(invalidate)
let checking = false
async function recheck() {
  if (!open.value || !result.value || checking || busy.value) return
  const snapshot = result.value
  checking = true
  try {
    const { data } = await http.get('/documents/catalog')
    if (snapshot !== result.value) return
    const visible = new Set(data.documents.map(row => row.filename))
    if (snapshot.rows.every(row => row.sources.every(source => visible.has(source.filename)))) return
  } catch { /* drop results if access cannot be verified */ }
  finally { checking = false }
  if (snapshot === result.value) {
    result.value = null
    error.value = '无法确认制度的查看权限，请重新核对。'
  }
}
usePageReturn(recheck)
useVisibleAccessReview(() => open.value && !!result.value, recheck)
function missingField(row) {
  if (!row.expense_type.trim()) return ['input', '请填写费用类型。']
  if (!row.expense_date) return ['input[type=date]', '请选择费用发生日期。']
  if (lodging(row) && !row.lodging_city.trim()) return ['input[data-city]', '请填写住宿城市。']
  if (!(Number(row.amount) > 0) || !/^\d{1,12}(\.\d{1,2})?$/.test(String(row.amount))) {
    return ['input[inputmode=decimal]', '请输入大于零的金额，最多保留两位小数。']
  }
}
async function correctRow(index, message, selector) {
  edit.value = index
  errorRow.value = entries.value[index].id
  error.value = message
  await nextTick()
  const field = fields.value[0]?.querySelector(selector)
  field?.focus({ preventScroll: true })
  field?.scrollIntoView({ block: 'center' })
}
function payload() {
  return entries.value.map(item => ({
    expense_type: lodging(item) ? '住宿费' : item.expense_type.trim(),
    expense_date: item.expense_date, amount: String(item.amount), materials: item.materials,
    lodging_city: lodging(item) ? item.lodging_city.trim() : '', amount_per_person_night: lodging(item),
  }))
}
async function run(download = false) {
  if (busy.value || (download && !result.value)) return
  for (const [index, item] of entries.value.entries()) {
    const missing = missingField(item)
    if (missing) return correctRow(index, '第 ' + (index + 1) + ' 笔，' + missing[1], missing[0])
  }
  const controller = new AbortController()
  request = controller
  errorRow.value = null
  busy.value = download ? '下载' : '核对'
  error.value = ''
  if (!download) result.value = null
  try {
    const { data } = await http.post('/approval/check-batch', {
      entries: payload(), department_key: props.departmentKey || null,
      download_revision: download ? result.value.revision : undefined,
    }, { signal: controller.signal, timeout: 120000, responseType: download ? 'blob' : 'json' })
    if (controller.signal.aborted) return
    if (download) {
      const link = document.createElement('a')
      link.href = URL.createObjectURL(data)
      link.download = '费用逐笔核对.xlsx'
      link.click()
      setTimeout(() => URL.revokeObjectURL(link.href), 30000)
      return
    }
    result.value = data
    edit.value = -1
    await nextTick()
    summary.value?.focus()
  } catch (err) {
    if (controller.signal.aborted) return
    const problem = normalizeError(err)
    if (problem.rawCode === 'invalid_expense_row') {
      const row = Number(/^请核对第 (\d+) 笔/.exec(problem.message)?.[1]) - 1
      if (entries.value[row]) return correctRow(row, problem.message, 'input')
      error.value = problem.message
    } else if ([403, 404, 409].includes(err.response?.status)) {
      result.value = null
      error.value = '制度或查看范围已变化，请重新核对。'
    } else {
      error.value = err.response?.status === 422 ? '请检查每一笔的日期、金额和城市。' : '暂时无法核对制度，填写的内容已保留。请稍后再试。'
    }
  } finally {
    if (!controller.signal.aborted) busy.value = ''
  }
}
</script>

<template>
  <UiButton variant="secondary" size="sm" data-testid="batch-check-open" @click="open=true">多笔费用自查</UiButton>
  <UiDialog v-model="open" title="多笔费用自查" size="lg" :close-on-backdrop="false">
    <div class="batch">
      <p>按每笔费用发生当天的制度核对，不会提交申请。一次最多 10 笔，关闭窗口后清空。</p>
      <section v-for="(item,i) in entries" :key="item.id" class="entry" :class="{active:edit===i}">
        <UiButton custom-layout type="button" :aria-expanded="edit===i" @click="edit = edit===i ? -1 : i">
          <b>{{ String(i+1).padStart(2,'0') }}</b>
          {{ lodging(item) && item.lodging_city ? item.lodging_city : item.expense_type || '费用' }}
          · {{ item.expense_date || '待填日期' }} · {{ item.amount ? item.amount+' 元' : '' }}
          <span>{{ edit===i ? '收起' : '编辑' }}</span>
        </UiButton>
        <div v-if="edit===i" ref="fields" class="fields">
          <ExpenseTypeField v-model="item.expense_type" :disabled="!!busy" />
          <label>发生日期<input v-model="item.expense_date" type="date" :disabled="!!busy" /></label>
          <label v-if="lodging(item)">住宿城市<input v-model="item.lodging_city" data-city maxlength="40" placeholder="如上海" :disabled="!!busy" /></label>
          <label>{{ lodging(item) ? '每人每晚（元）' : '金额（元）' }}<input v-model="item.amount" inputmode="decimal" placeholder="0.00" :disabled="!!busy" /></label>
        </div>
        <p v-if="edit===i && rowError && error" class="row-error" role="alert">{{ error }}</p>
        <div v-if="edit===i" class="materials">
          <span>已备材料</span>
          <label v-for="(label,key) in materials" :key="key"><input v-model="item.materials" :value="key" type="checkbox" :disabled="!!busy" />{{ label }}</label>
          <UiButton v-if="entries.length>1" variant="ghost" size="sm" :disabled="!!busy" @click="remove(i)">移除此笔</UiButton>
        </div>
      </section>
      <UiButton v-if="entries.length<10" variant="ghost" :disabled="!!busy" @click="add">＋ 再加一笔</UiButton>
      <p v-if="error && !rowError" role="alert">{{ error }}</p>
      <p v-if="busy" role="status">正在逐笔核对制度和材料，请稍候…</p>
      <section v-if="result" ref="summary" tabindex="-1" class="review">
        <h3>核对结果</h3>
        <p>共 {{ entries.length }} 笔　超出标准 {{ confirmed.filter(r=>Number(r.excess)>0).length }} 笔　标准待确认 {{ unknown.length }} 笔　缺少材料 {{ result.rows.filter(r=>r.missing.length).length }} 笔</p>
        <RecordFinder v-slot="{ rows }" :items="[...confirmed, ...unknown]" :describe="describeExpense"
          label="查找核对结果" placeholder="城市、日期、金额或缺少的材料">
        <template v-for="(group,index) in [rows.filter(r=>r.standard!=null),rows.filter(r=>r.standard==null)]" :key="index">
          <h4 v-if="index && group.length">标准待确认</h4>
          <div v-if="group.length" class="cards">
            <article v-for="row in group" :key="row.number" :class="{ok:row.standard!=null && !Number(row.excess)}">
              <strong>第 {{ row.number }} 笔　{{ row.city }}{{ row.type }}</strong>
              <b>{{ Number(row.excess)>0 ? '超出 '+Number(row.excess)+' 元' : row.status }}</b>
              <p>{{ row.date }} · {{ row.amount }} 元{{ row.city ? '／人／晚' : '' }}</p>
              <p v-if="row.standard!=null">适用标准 {{ row.standard }} 元</p>
              <p v-if="row.notice">{{ row.notice }}</p>
              <a v-for="source in row.sources" :key="source.filename+source.version" target="_blank" rel="noopener" :href="'/feed?tab=docs&document='+encodeURIComponent(source.filename)+'&version='+source.version">{{ source.filename }} · 第 {{ source.version }} 版</a>
              <div class="missing">{{ row.missing.length ? '按勾选还缺 '+row.missing.join('、') : '已勾选全部通用材料' }}</div>
            </article>
          </div>
        </template>
        </RecordFinder>
      </section>
    </div>
    <template #footer="{close}">
      <UiButton variant="secondary" size="sm" @click="close">返回</UiButton>
      <UiButton v-if="canExport" variant="secondary" size="sm" :disabled="!!busy||!result" @click="run(true)">{{ busy==='下载' ? '下载中…' : '下载明细' }}</UiButton>
      <UiButton variant="primary" size="sm" :disabled="!!busy" @click="run()">{{ busy==='核对' ? '核对中…' : result ? '重新核对' : '开始核对' }}</UiButton>
    </template>
  </UiDialog>
</template>

<style scoped>
.row-error { margin-top: 10px; }
.batch { font-size:14px; line-height:1.6; overflow-wrap:anywhere; color:var(--text-1); }
p { margin:0 0 10px; color:var(--text-2); }
.entry,article { padding:0 14px; margin-top:10px; border:1px solid #d4e0f2; border-radius:10px; }
.entry.active { background:#f2f7ff; padding-bottom:10px; }
.entry>button { font:inherit; font-weight:600; border:none; background:none; padding:8px 0; color:inherit; display:flex; align-items:center; text-align:left; gap:10px; width:100%; min-height:46px; cursor:pointer; }
.entry>button:focus-visible { outline-offset: 1px; border-radius: 6px; }
.entry>button + .fields { margin-top: 8px; }
.entry>button span { margin-left:auto; color:#2257ce; flex:none; }
b { font-size:14px; border-radius:6px; padding:3px 7px; color:#224e9c; background:#dfebff; }
.fields,.cards { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:10px; }
.fields label { min-width:0; }
.fields :deep(input) { display:block; width:100%; min-width:0; height:42px; padding:0 10px; border-radius:8px; border:1px solid #bacae5; box-sizing:border-box; color:inherit; background:white; font:inherit; }
.materials,.materials label { display:flex; gap:8px; align-items:center; flex-wrap:wrap; min-height:40px; }
.materials { margin-top:6px; column-gap:16px; }
.materials input { margin:0; width:17px; height:17px; }
.review { outline:0; border-top:1px solid #dbe4f2; margin-top:8px; }
h3 { font-size:19px; margin:10px 0 4px; }
h4 { margin:12px 0 0; font-size:16px; }
article { padding:14px; margin-top:4px; border-left:4px solid #efa244; }
article b { display:inline-block; margin:2px 0 6px 6px; color:#914905; background:#fff1de; }
article.ok { border-left-color:#36a16f; }
article.ok b { color:#11613e; background:#e1f8ec; }
a { display:block; color:var(--accent); }
.cards article:only-child { grid-column:1/-1; }
.missing { margin-top:10px; border-top:1px solid #dce5f3; padding-top:8px; }
[role=alert] { color:#923b12; background:#fff4e7; padding:10px; border-radius:8px; }
@media(max-width:600px){
  .cards { grid-template-columns:1fr; }
  .entry>button { font-size:13px; gap:6px; }
  .entry { padding-inline:10px; }
  .materials { gap:0 10px; }
  .fields :deep(input) { font-size:16px; padding:0 5px; }
}
</style>
