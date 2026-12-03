<script setup>
import { computed } from 'vue'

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
const note = computed(() => previous.value?.reason || notes[previous.value?.status])
const periods = computed(() => [
  { key: 'current', name: '本期', ...props.evidence },
  { key: 'previous', name: '上期', ...previous.value },
])
</script>

<template>
  <section v-if="previous" aria-label="上期比较" class="period-comparison" data-testid="alert-period-comparison">
    <h4>上期比较</h4>
    <p v-if="previous.period">上期 {{ previous.period }} · 同一资料版本 {{ evidence.version_id }}</p>
    <p v-if="previous.delta != null" data-testid="alert-period-change">
      本期 {{ amount.format(evidence.current) }} · 上期 {{ amount.format(previous.current) }} ·
      增量 {{ change.format(previous.delta) }} {{ evidence.unit }}
      <span v-if="previous.percent_change != null">（{{ change.format(previous.percent_change) }}%）</span>
    </p>
    <p v-if="note">{{ note }}</p>
    <template v-if="previous.contributions?.length">
      <h5>{{ evidence.dimension }}增量</h5>
      <ul data-testid="alert-period-contributions">
        <li v-for="(part, index) in previous.contributions" :key="index">
          {{ part.label }} {{ change.format(part.delta) }} {{ evidence.unit }}
          （本期 {{ amount.format(part.current) }}，上期 {{ amount.format(part.previous) }}）
        </li>
      </ul>
    </template>
    <details v-for="period in periods.filter(item => item.rows != null)" :key="period.key" :data-testid="'alert-period-records-' + period.key">
      <summary>{{ period.name }}明细（{{ period.rows }} 条）</summary>
      <p>{{ period.period }}</p>
      <p v-if="period.missing">有 {{ period.missing }} 条记录的指标值为空。</p>
      <p v-if="!period.records?.length">这一期没有可展示的记录。</p>
      <p v-else-if="period.rows > period.records.length">这里显示前 {{ period.records.length }} 条，完整数据请查阅来源资料。</p>
      <ol v-if="period.records?.length">
        <li v-for="(record, index) in period.records" :key="index">
          <span v-for="(value, column) in record" :key="column" class="field">{{ column }} {{ value ?? '空' }}</span>
        </li>
      </ol>
    </details>
  </section>
</template>

<style scoped>
.period-comparison { display: grid; gap: .4rem; margin-block: .75rem; overflow-wrap: anywhere; }
h4, h5, p, ul, ol { margin-block: 0; }
li + li { margin-top: .25rem; }
.field { display: inline-block; margin-inline-end: .6rem; }
</style>
