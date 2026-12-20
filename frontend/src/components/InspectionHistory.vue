<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import AlertPeriodComparison from './AlertPeriodComparison.vue'
import RecordFinder from './ui/RecordFinder.vue'
import { UiButton } from './ui'
import { http } from '../lib/http'
import { operatorLabel } from '../lib/alerts'
import { diagnosticTime } from '../lib/diagnostic-time'
import { datasetVersionLabel } from '../lib/analysis-reuse'
const props = defineProps({ rules: Array, health: Boolean })
const runs = ref([])
const open = ref('')
const details = ref(null)
const readError = ref('')
const runState = ref({})
const healthState = ref({})
let request = 0
function closeDetails() {
  request++
  open.value = ''
  details.value = null
  readError.value = ''
}
watch(() => props.health, closeDetails)
async function show(row) {
  if (row.id === open.value) return closeDetails()
  closeDetails()
  const id = ++request
  open.value = row.id
  try {
    const {data} = await http.get('/calculations/' + encodeURIComponent(row.id))
    if (id !== request) return
    if (data.calculation_run_id !== row.id || data.dataset_version_id !== row.version_id || !data.result) throw Error()
    details.value = data.result
  } catch {
    if (id === request) readError.value = '暂时无法查看这次检查的数据，请确认文件权限或稍后重试。'
  }
}
const describeRecord = row => ({ id:row.index,label:row.text,detail:'',category:'' })
const records = computed(() => (details.value?.records || []).map((r,index) => ({
  index, fields:r, text:Object.entries(r).map(([key,val]) => key+' '+(val ?? '未填写')).join(' · ')
})))
const busy = ref(false)
const failed = ref(false)
async function load() {
  closeDetails()
  busy.value = true
  failed.value = false
  try {
    const {data} = await http.get('/alerts/runs')
    runs.value = data.items
  } catch { failed.value = true; runs.value = [] }
  finally { busy.value = false }
}
onMounted(load)
function describe(row) {
  return { id: row.id, label: row.name, category: row.label,
    detail: [row.filename, row.metric, row.date].filter(Boolean).join(' '),
    keywords:[row.reason,row.scheduled==null?'':row.scheduled?'定时':'手动'].join(' ') }
}
const items = computed(() => {
  const names = new Map(props.rules.map(rule => [String(rule.id),rule.name]))
  const records = runs.value.map(row => ({ ...row, date:diagnosticTime(row.time),
    name: row.name || names.get(String(row.rule_id)) || row.metric || '历史巡检',
    label: row.status === 'failed' ? '未完成判断' : row.status !== 'completed' ? '未确认结果'
      : row.missing ? '有缺失值' : row.breached ? '发现异常' : '未发现异常' }))
  if (!props.health) return records
  const newest = new Map()
  for (const row of records) {
    const key = JSON.stringify([row.rule_id,row.filename])
    if (!newest.has(key)) newest.set(key, { ...row,
      label:row.status !== 'completed' || row.missing ? row.label : '已完成检查' })
  }
  const inspected = new Set(records.map(row => String(row.rule_id)))
  const unknown = props.rules.filter(rule => !inspected.has(String(rule.id))).map(rule => ({
    id:'rule-'+rule.id, name:rule.name, filename:rule.options.data_filename || '可见数据',
    label: rule.enabled ? '暂无执行记录' : '已停用', reason:'没有可查看的检查结果。' }))
  return [...unknown, ...newest.values()]
})
</script>
<template>
  <section class="panel-card" data-testid="inspection-history">
    <div class="history-head"><h4>{{ health ? '各任务最近一次检查' : '执行记录' }}</h4>
      <UiButton variant="secondary" label="更新" :loading="busy" @click="load" /></div>
    <p v-if="busy" role="status">正在读取巡检结果…</p>
    <p v-else-if="failed" role="alert">暂时无法读取巡检结果，请稍后点更新。</p>
    <p v-else-if="!items.length">还没有可查看的记录，请先在巡检任务里执行检查。</p>
    <template v-else>
      <p v-if="health">按任务和文件列出上次可见结果。完成检查只表示能计算，仍需查看异常事项。</p>
      <RecordFinder v-slot="{ rows }" :key="String(health)" :items="items" :describe="describe"
        :state="health ? healthState : runState" @update:state="health ? healthState=$event : runState=$event"
        :chronological="!health" label="查找巡检结果" placeholder="任务、文件、指标或日期">
        <article v-for="row in rows" :key="row.id" :class="{ issue: row.status !== 'completed' || row.missing || row.breached }">
          <div class="history-head"><strong>{{ row.name }}</strong><b>{{ row.label }}</b></div>
          <p><template v-if="!health && row.status === 'completed'">检查完成 · </template>{{ row.filename }}　{{ datasetVersionLabel(row.version_id) }}　{{ row.date }}
            {{ row.scheduled == null ? '' : row.scheduled ? '定时' : '手动' }}</p>
          <p v-if="row.reason">{{ row.reason }}</p>
          <p v-if="row.status === 'completed' && row.rows != null">
            <template v-if="row.scanned_rows != null">检查 {{ row.scanned_rows }} 行，</template>纳入 {{ row.rows }} 行 · {{ row.metric }}
            <template v-if="health && row.breached"> · 发现异常</template>
            <template v-if="row.checked_count != null"> · 核对 {{ row.checked_count }} {{ row.mode === 'row' ? '笔' : '组' }}</template>
            <template v-if="row.hits != null"> · {{ row.hits }} {{ row.mode === 'row' ? '笔' : '组' }}符合条件</template>
            <template v-else> {{ row.current }}</template>
            <template v-if="row.missing"> · 缺失 {{ row.missing }} 条</template></p>
          <UiButton size="sm" v-if="row.status==='completed'" :aria-expanded="open===row.id" @click="show(row)">{{open===row.id?'收起明细':'查看本次明细'}}</UiButton>
          <div v-if="open===row.id" class="run-detail">
            <p v-if="readError" role="alert">{{readError}}</p>
            <p v-else-if="!details" role="status">正在读取本次记录…</p>
            <template v-else>
              <strong>{{details.period}} · {{details.metric}} {{operatorLabel(details.op)}} {{details.threshold}}</strong>
              <p>{{details.filter}}</p>
              <p v-if="details.check_mode==='change'">各组与 {{details.previous_period}} 比较增减额</p>
              <p v-for="group in details.hit_groups" :key="group.label">{{group.label}}　{{group.value}}
                <template v-if="group.previous!=null">（上期 {{group.previous}} → 本期 {{group.current}}）</template></p>
              <AlertPeriodComparison v-if="details.comparison || details.trend" :evidence="details" />
              <p v-if="records.length && !details.comparison && !details.trend">{{details.check_mode ? '符合条件的明细' : '计算所用明细'}} · 展示 {{records.length}} / {{details.matched_rows ?? details.rows}} 条</p>
              <RecordFinder v-if="records.length && !details.comparison && !details.trend" v-slot="{rows:lines}" :items="records" :describe="describeRecord" label="查找本次明细" placeholder="订单号、日期或分组">
                <dl v-for="line in lines" :key="line.index">
                  <template v-for="(value,key) in line.fields" :key="key"><dt>{{key}}</dt><dd>{{value ?? '未填写'}}</dd></template>
                </dl>
              </RecordFinder>
            </template>
          </div>
        </article>
      </RecordFinder>
    </template>
  </section>
</template>
<style scoped>
.history-head {display:flex;justify-content:space-between;gap:12px;align-items:center}
h4 {font-size:17px;margin:0}
article {padding:16px 4px;border-bottom:1px solid var(--line);overflow-wrap:anywhere}
b {color:#176050;background:#e9f8f1;border-radius:8px;font-size:13px;padding:4px 8px;flex:none}
.issue b {color:#874917;background:#fff3dc}
p {color:#506481;line-height:1.65;margin:6px 0;font-size:14px}
button {background:white;color:#1552d6;font:inherit;font-size:14px;padding:8px 11px;border:1px solid #bfd0f2;border-radius:8px;cursor:pointer}
.run-detail {background:#f4f7fd;padding:14px;border-radius:12px;margin-top:10px}
dl {display:grid;grid-template-columns:minmax(0,2fr) minmax(0,3fr);gap:8px;padding:12px;background:white;border-radius:8px;font-size:14px}
dt {color:#526583}
dd {margin:0;font-weight:600}
</style>
