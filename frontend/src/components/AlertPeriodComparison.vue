<script setup>
import { computed } from 'vue'
import { datasetVersionLabel } from '../lib/analysis-reuse'
import RecordFinder from './ui/RecordFinder.vue'

function describeRecord({record,index}) {
  const priority = ['项目编号','订单号','日期','部门','客户']
  const rank = name => priority.includes(name) ? priority.indexOf(name) : priority.length
  const entries = Object.entries(record).sort(([a],[b])=>rank(a)-rank(b))
  const fields = entries.map(([key,value]) => key + ' ' + (value ?? '空'))
  return { id:index, label:fields.slice(0,2).join(' · '), detail:fields.slice(2).join(' · '), category:'' }
}

const props = defineProps({ evidence: { type: Object, required: true } })
const previous = computed(() => props.evidence.comparison)
const amount = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 10 })
const change = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 10, signDisplay: 'exceptZero' })
const notes = {
  no_prior_data: '上期没有符合条件的记录，无法计算增量。',
  no_prior_value: '上期记录的指标值均为空，无法计算增量。',
  zero_baseline: '上期合计为零，不能计算变化比例。',
  negative_baseline: '上期合计为负，本次仅显示增量。',
}
const prior = computed(() => previous.value?.yearly ? '去年同期' : '上期')
const note = computed(() => previous.value?.reason || notes[previous.value?.status]?.replace('上期',prior.value))
const percent = new Intl.NumberFormat('zh-CN', {maximumFractionDigits:2,signDisplay:'exceptZero'})
const gap = computed(() => {
  const rows = previous.value?.contributions
  if (!rows?.length || !Number.isFinite(previous.value.delta)) return 0
  const difference = previous.value.delta - rows.reduce((sum,x) => sum + x.delta,0)
  return Math.abs(difference) > 1e-8 ? difference : 0
})
const weeks = computed(() => props.evidence.trend?.groups || [])
const points = computed(() => {
  const values = weeks.value.map(row=>row[1])
  const lo = Math.min(...values)
  const range = Math.max(...values) - lo
  return values.map((v,i)=>[4+292*i/Math.max(1,values.length-1),range ? 76-68*(v-lo)/range : 42])
})
const weekItem = row => ({ id:row[0], label:row[0], detail:amount.format(row[1]), category:'' })
const periods = computed(() => [
  { key: 'current', name: '本期', ...props.evidence },
  { key: 'previous', name: prior.value, ...previous.value },
])
</script>

<template>
  <section class="period-comparison" aria-label="变化和明细" data-testid="alert-period-comparison">
    <template v-if="evidence.trend">
      <h4>{{evidence.metric}} · 每周变化</h4>
      <div v-if="weeks.length" class="spark">
        <div><b>{{amount.format(weeks[0][1])}}</b><b>{{amount.format(weeks.at(-1)[1])}}</b></div>
        <svg viewBox="0 0 300 84" preserveAspectRatio="none" role="img" :aria-label="evidence.trend.summary">
          <path d="M4 8H296 M4 42H296 M4 76H296" stroke="#dbe7fc" stroke-dasharray="3 2" />
          <polyline :points="points.join(' ')" stroke="#215fee" fill="none" stroke-width="2.4" vector-effect="non-scaling-stroke" stroke-linejoin="round" />
          <template v-if="points.length<=26">
            <circle v-for="([x,y],i) in points" :key="i" :cx="x" :cy="y" r="1.6" fill="#215fee" stroke="white" stroke-width=".5"><title>{{weeks[i][0]}} 起 · {{amount.format(weeks[i][1])}}</title></circle>
          </template>
        </svg>
        <div><span>{{weeks[0][0]}}</span><span>{{weeks.at(-1)[0]}}</span></div>
      </div>
      <p class="trend-summary">{{evidence.trend.summary}}</p>
      <details v-if="weeks.length">
        <summary>查看每周合计（{{weeks.length}} 周）</summary>
        <RecordFinder v-slot="{rows}" :items="weeks" :describe="weekItem" label="查找周合计" placeholder="周一日期或合计数值" :page-size="6">
          <div v-for="week in rows" :key="week[0]" class="line">{{week[0]}} 起　{{amount.format(week[1])}}</div>
        </RecordFinder>
      </details>
    </template>
    <template v-if="previous">
    <h4>与{{prior}}比较</h4>
    <p v-if="previous.period">{{prior}} {{ previous.period }} · {{ datasetVersionLabel(evidence.version_id) || '版次未记录' }}</p>
    <p v-if="previous.delta != null" data-testid="alert-period-change">
      本期 {{ amount.format(evidence.current) }} · {{prior}} {{ amount.format(previous.current) }} ·
      变化 {{ change.format(previous.delta) }} {{ evidence.unit==='单位未标注'?'':evidence.unit }}
      <span v-if="previous.percent_change != null">（{{ percent.format(previous.percent_change) }}%）</span>
    </p>
    <p v-if="note" class="hint">{{ note }}</p>
    <template v-if="previous.contributions?.length">
      <h5>按{{ evidence.dimension }}查看增减</h5>
      <ul data-testid="alert-period-contributions">
        <li v-for="(part, index) in previous.contributions" :key="index">
          {{ part.label }} {{ change.format(part.delta) }}
          （本期 {{ amount.format(part.current) }}，{{prior}} {{ amount.format(part.previous) }}）
        </li>
      </ul>
      <p v-if="gap">还有 {{ change.format(gap) }} 未在以上分组中列出，请核对新增、缺失或未列出的分组。</p>
      <p class="hint">分组变化只能说明差额来自哪里，具体原因还需核对业务记录。</p>
    </template>
    </template>
    <details v-for="period in periods.filter(item => item.rows != null)" :key="period.key" :data-testid="'alert-period-records-' + period.key">
      <summary>{{ period.name }}明细（{{ period.rows }} 条）</summary>
      <p>{{ period.period }}</p>
      <p v-if="period.missing">有 {{ period.missing }} 条记录的指标值为空。</p>
      <p v-if="!period.records?.length">这一期没有可展示的记录。</p>
      <p v-else-if="period.rows > period.records.length">这里显示前 {{ period.records.length }} 条，完整数据请查阅来源资料。</p>
      <RecordFinder v-if="period.records?.length" v-slot="{rows}" :items="period.records.map((record,index)=>({record,index}))" :describe="describeRecord"
        :label="'查找'+period.name+'明细'" placeholder="搜索已展示的日期、项目或数值" :page-size="5">
        <div v-for="{record,index} in rows" :key="index" class="line">
          <span v-for="(value, column) in record" :key="column" class="field">{{ column }} {{ value ?? '空' }}</span>
        </div>
      </RecordFinder>
    </details>
  </section>
</template>

<style scoped>
.spark {background:white;border-radius:10px;padding:12px;color:#476188;font-size:13px}
.spark svg {display:block;width:100%;max-height:170px}
.spark div {display:flex;justify-content:space-between}
.spark b {font-size:16px;color:#164cbd}
.trend-summary {white-space:pre-line}
.period-comparison { display: grid; gap: 9px; margin-block: 14px; padding: 14px; border-radius: 10px; background: #f5f8fe; overflow-wrap: anywhere; line-height:1.65; grid-template-columns:minmax(0,1fr) }
.period-comparison ul {display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:7px;list-style:none;padding:0}
.period-comparison li {margin:0;padding:8px;background:white;border-radius:7px}
.period-comparison .hint {font-size:13px;color:#415778}
.period-comparison details {min-width:0}
.period-comparison [data-testid="alert-period-change"] {font-weight:600;color:#153877}
h4, h5, p, ul, ol { margin-block: 0; }
li + li { margin-top: .25rem; }
summary {cursor:pointer;color:#1952ba;padding:8px 0}
.line {padding:8px 0; border-bottom:1px solid var(--line);line-height:1.7}
.field { display: inline-block; margin-inline-end: .6rem; }
</style>
