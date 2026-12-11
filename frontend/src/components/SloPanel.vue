<script>
export default { name: 'SloPanel' }
</script>

<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import {
  SLO_FACE_LOADING,
  SLO_FACE_READY,
  SLO_LOADING_TEXT,
  SLO_STATUS_INSUFFICIENT,
  SLO_STATUS_MEASURED,
  SLO_STATUS_NOT_MEASURABLE,
  loadSlo,
  sloBlankView,
  sloFaceView,
} from '../lib/slo'
import { UiButton, UiEmptyState, UiErrorState, UiLoadingState, UiTable } from './ui'

/** 取数闸门（沿用 R316 / R399 那一枚手法，不发明第二套）：每次读领一号，作废用旧号。 */
let sloToken = 0

const view = ref(sloBlankView())
const busy = ref(false)

const loading = computed(() => view.value.face === SLO_FACE_LOADING)
const ready = computed(() => view.value.face === SLO_FACE_READY)
const failure = computed(() => (!loading.value && !ready.value ? sloFaceView(view.value) : null))
const head = computed(() => view.value.head || {})
const tiers = computed(() => view.value.tiers || [])
const units = computed(() => view.value.units || [])
const pool = computed(() => view.value.pool || null)
const chosenLane = ref('')
const selectedTier = computed(() => tiers.value.find(tier => tier.id === chosenLane.value) || tiers.value[0])
const laneNames = { qa: '知识问答', analysis: '数据分析', report: '生成报告' }
const numberNames = {
  first_text_p95_ms: '看到第一行答案',
  progress_interval_p95_ms: '两次进度更新之间',
}
const durationNumber = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 2 })

function laneName(tier) {
  return laneNames[tier.lane] || textOrUnrecorded(tier.label)
}

function numberName(slot, tier) {
  if (slot.key === 'end_to_end_p95_ms') {
    if (tier.lane === 'qa') return '等问答结束'
    if (tier.lane === 'analysis') return '等分析结束'
    if (tier.lane === 'report') return '等报告任务结束'
  }
  return numberNames[slot.key] || slot.label
}

function seconds(ms) {
  return typeof ms === 'number' ? durationNumber.format(ms / 1000) + ' 秒' : '未记录'
}

function tierSummary(tier) {
  const total = tier.numbers.find(number => number.key === 'end_to_end_p95_ms') || tier.numbers[0]
  if (total?.status === SLO_STATUS_INSUFFICIENT) return { label: '记录太少', tone: 'notice' }
  if (total?.status === SLO_STATUS_MEASURED && total.p95Value !== null && total.hasTarget) {
    return total.p95Value <= total.targetValue
      ? { label: '总耗时达标', tone: 'good' }
      : { label: '总耗时超出目标', tone: 'risk' }
  }
  if (total?.status === SLO_STATUS_MEASURED) return { label: '已有实测', tone: 'neutral' }
  return { label: '暂未能测量', tone: 'neutral' }
}

const tierChoices = computed(() => tiers.value.map(tier => ({ tier, name: laneName(tier), ...tierSummary(tier) })))
const displayedNumbers = computed(() => {
  const numbers = selectedTier.value?.numbers || []
  const essentials = numbers.filter(slot => Object.hasOwn(numberNames, slot.key) || slot.key === 'end_to_end_p95_ms')
  return (essentials.length ? essentials : numbers).toSorted((left, right) =>
    Number(left.key === 'end_to_end_p95_ms') - Number(right.key === 'end_to_end_p95_ms'))
})

function unavailableText(slot) {
  if (slot.status === SLO_STATUS_INSUFFICIENT && slot.shortfallCount > 0) {
    return '还差 ' + slot.shortfallCount + ' 条记录。'
  }
  return slot.status === SLO_STATUS_NOT_MEASURABLE ? '这一项暂未开始测量。' : '目前没有可显示的耗时。'
}

/** 数字那一表：列就是回包里的格，formatter 一律不吃算术（值在 lib 层已经折成文本）。 */
const numberColumns = [
  { key: 'label', label: '指标' },
  { key: 'targetText', label: '目标值' },
  { key: 'p95Text', label: '95% 请求耗时（P95）' },
  { key: 'p50Text', label: '中位耗时（P50）' },
  { key: 'statusText', label: '测量状态' },
  { key: 'samples', label: '已有样本' },
  { key: 'requiredSamples', label: '所需样本' },
  { key: 'shortfall', label: '缺少样本' },
]

const stageColumns = [
  { key: 'label', label: '哪一段' },
  { key: 'statusText', label: '当前状态' },
  { key: 'samples', label: '已有样本' },
  { key: 'shortfall', label: '缺少样本' },
  { key: 'p95Text', label: '95% 请求耗时（P95）' },
]

const unitColumns = [
  { key: 'ownsTheName', label: '这个名字归谁' },
  { key: 'decidedBy', label: '由谁决定' },
  { key: 'membersText', label: '成员' },
  { key: 'unitText', label: '这是不是「三档」的那个单位' },
]

async function loadIntoView() {
  const mine = ++sloToken
  busy.value = true
  view.value = sloBlankView(SLO_FACE_LOADING)
  const next = await loadSlo()
  if (mine !== sloToken) return
  view.value = next
  busy.value = false
}

onMounted(loadIntoView)
onUnmounted(() => { sloToken += 1 })

/** 屏上一切数字都经由这两枚函数出口：读不到就是「未记录」，本文件一处都不写默认值。 */
function textOrUnrecorded(value) {
  const raw = typeof value === 'string' ? value.trim() : ''
  return raw || '未记录'
}

function memberText(list) {
  return Array.isArray(list) && list.length ? list.join('、') : '未记录'
}

function unitKindText(unit) {
  if (unit.unitOfSlo === true) return '用于服务目标分类'
  if (unit.unitOfSlo === false) return '用于其他配置分类'
  return '未记录'
}
</script>

<template>
  <div class="panel-shell admin-workspace" data-testid="slo-panel" :data-face="view.face">
    <header class="diagnostic-intro speed-intro">
      <div>
        <h2>大家通常要等多久？</h2>
        <p>按任务类型查看实际等待时间。记录太少时，这里会说明还差多少条。</p>
      </div>
      <UiButton
        label="重新读取"
        variant="secondary"
        size="sm"
        :disabled="busy"
        data-testid="reload-slo"
        @click="loadIntoView"
      />
    </header>

    <UiLoadingState v-if="loading" :label="SLO_LOADING_TEXT" :rows="3" data-testid="slo-loading" />

    <UiErrorState
      v-else-if="failure"
      :title="failure.title"
      :description="failure.description"
      :code-label="failure.codeLabel"
      :retryable="failure.retryable"
      :busy="busy"
      data-testid="slo-failure"
      @retry="loadIntoView"
    />

    <template v-else>
      <div class="speed-picker" role="group" aria-label="选择任务类型">
        <UiButton v-for="{ tier, name, label, tone } in tierChoices" :key="tier.id"
          variant="secondary" class="speed-choice" :class="{ 'speed-choice--selected': selectedTier?.id === tier.id }"
          :aria-pressed="selectedTier?.id === tier.id" :data-lane="tier.lane" data-testid="slo-tier"
          @click="chosenLane = tier.id">
          <span class="speed-choice__copy">
            <span class="speed-choice__heading">
              <strong>{{ name }}</strong>
              <span class="speed-status" :data-tone="tone">{{ label }}</span>
            </span>
            <span data-testid="slo-observed">已记录 {{ textOrUnrecorded(tier.observedRequests).replace('个请求窗口', ' 次请求') }}</span>
          </span>
        </UiButton>
      </div>
      <UiEmptyState v-if="!selectedTier" title="还没有可查看的速度记录" description="稍后可重新读取。" />
      <section v-for="tier in selectedTier ? [selectedTier] : []" :key="tier.id" class="panel-card speed-results">
        <h3>{{ laneName(tier) }}的等待时间</h3>
        <p class="demo-note">总耗时从发起任务算到任务结束，包含失败或取消的记录。</p>
        <div class="speed-metrics" data-testid="slo-numbers">
          <div v-for="slot in displayedNumbers" :key="slot.key" class="speed-metric">
            <strong>{{ numberName(slot, tier) }}</strong>
            <template v-if="slot.status === SLO_STATUS_MEASURED && (slot.p50Value !== null || slot.p95Value !== null)">
              <p v-if="slot.p50Value !== null" class="speed-metric__value">
                <strong>{{ seconds(slot.p50Value) }}</strong> <span>一半记录在这个时间内</span>
              </p>
              <p v-if="slot.p95Value !== null">约每 20 次中有 19 次在 {{ seconds(slot.p95Value) }}内</p>
            </template>
            <p v-else class="speed-metric__unavailable">{{ unavailableText(slot) }}</p>
            <p class="speed-metric__target">{{ slot.hasTarget ? '目标：' + seconds(slot.targetValue) + '内' : '尚未设定目标' }}</p>
          </div>
        </div>
        <RouterLink :to="{ name: 'traces' }" class="speed-link">查看每次任务的用时 →</RouterLink>
        <details class="slo-detail">
          <summary>时间怎么算？查看详细读数</summary>
          <UiTable :columns="numberColumns" :rows="tier.numbers" row-key="key"
            aria-label="该类请求的目标与实测" data-testid="slo-number-details" />
          <UiTable
            :columns="stageColumns"
            :rows="tier.stages"
            row-key="key"
            aria-label="该类请求的阶段耗时"
            data-testid="slo-stage-numbers"
          />

          <!-- 欠样本 / 不可测的因由：逐格原话，服务端给到哪儿就说到哪儿。 -->
          <ul class="slo-reasons" data-testid="slo-reasons">
            <li v-for="slot in tier.numbers" :key="slot.key" data-testid="slo-reason">
              <span>{{ textOrUnrecorded(slot.label) }}：{{ textOrUnrecorded(slot.statusText) }}</span>
              <span class="demo-note">{{ textOrUnrecorded(slot.reason) }}</span>
              <span class="demo-note">数据来源：{{ textOrUnrecorded(slot.sourceText) }}</span>
            </li>
          </ul>

          <!-- 🔴 blockers 逐条挂出来，码名留后端原名（技术信息区），一枚都不合并。 -->
          <div class="slo-blockers" data-testid="slo-blockers">
            <p class="eyebrow">待完善项</p>
            <p v-if="!tier.blockerList.length" class="demo-note">暂无待完善项。</p>
            <ul v-else>
              <li v-for="blocker in tier.blockerList" :key="blocker.id" data-testid="slo-blocker">
                <span class="demo-note">技术信息 · 码名 <code>{{ blocker.codeName }}</code></span>
                <p>{{ textOrUnrecorded(blocker.detail) }}</p>
              </li>
            </ul>
          </div>
          <p class="demo-note">
            使用页面：{{ textOrUnrecorded(tier.screenPath) }}；接口：{{ memberText(tier.endpoints) }}；配置来源：{{ textOrUnrecorded(tier.screenSource) }}。
          </p>
        </details>
      </section>

      <!-- 未归因那一池：它不是任何一档，屏上也不许把它当一档。 -->
      <details v-if="pool" class="panel-card slo-detail" data-testid="slo-pool">
        <summary>未分类的历史请求</summary>
        <div class="section-head">
          <span class="demo-note">这些请求尚未标记类型，单独统计，不计入三类请求的结果。</span>
        </div>
        <p class="demo-note">{{ textOrUnrecorded(pool.what) }}</p>
        <UiTable
          :columns="numberColumns"
          :rows="[{ ...pool.endToEnd, key: 'pool-end-to-end' }]"
          row-key="key"
          aria-label="历史请求的总耗时"
          data-testid="slo-pool-numbers"
        />
        <ul>
          <li v-for="blocker in pool.blockers" :key="blocker.id" data-testid="slo-pool-blocker">
            <span class="demo-note">技术信息 · 码名 <code>{{ blocker.codeName }}</code></span>
            <p>{{ textOrUnrecorded(blocker.detail) }}</p>
          </li>
        </ul>
      </details>

      <!-- 「三档」这个词在仓里撞在分类定义上：三枚都列出来，不挑一枚当真理。 -->
      <details v-if="units.length" class="panel-card slo-detail" data-testid="slo-units">
        <summary>请求分类与模型设置</summary>
        <div class="section-head">
          <span class="demo-note">请求类型、模型配置和性能档位使用不同的分类，具体定义如下。</span>
        </div>
        <UiTable
          :columns="unitColumns"
          :rows="units.map(unit => ({ ...unit, membersText: memberText(unit.members), unitText: unitKindText(unit) }))"
          row-key="id"
          aria-label="分类定义"
          data-testid="slo-unit-table"
        />
        <ul>
          <li v-for="unit in units.filter(item => item.bridge.length || item.bridgeNote)" :key="'bridge-' + unit.id">
            <span class="demo-note">请求与模型的对应关系：{{ memberText(unit.bridge) }}</span>
            <p v-if="unit.bridgeNote" class="demo-note">{{ unit.bridgeNote }}</p>
          </li>
        </ul>
      </details>
      <details class="panel-card slo-detail" data-testid="slo-head">
        <summary>统计范围与样本要求</summary>
        <div class="section-head">
          <span class="demo-note" data-testid="slo-floor">
            至少需要 {{ textOrUnrecorded(head.sampleFloor) }} 样本才能显示百分位；样本门槛由系统统一设置。
          </span>
        </div>
        <dl class="slo-facts">
          <div><dt>数据格式</dt><dd data-testid="slo-schema">{{ textOrUnrecorded(head.schema) }}</dd></div>
          <div><dt>目标状态</dt><dd data-testid="slo-target-status">{{ textOrUnrecorded(head.targetText) }}</dd></div>
          <div><dt>统计方式</dt><dd data-testid="slo-percentile-source">{{ textOrUnrecorded(head.percentileSource) }}</dd></div>
          <div><dt>当前账号</dt><dd data-testid="slo-requested-by">{{ textOrUnrecorded(head.requestedBy) }}</dd></div>
        </dl>
        <p class="demo-note" data-testid="slo-population-note">{{ textOrUnrecorded(head.populationNote) }}</p>
      </details>
    </template>
  </div>
</template>

<style scoped>
.speed-intro { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px; }
.speed-picker, .speed-metrics { display: grid; gap: 14px; }
.speed-picker { grid-template-columns: repeat(3, minmax(0, 1fr)); }
.speed-metrics { grid-template-columns: repeat(auto-fit, minmax(min(100%, 230px), 1fr)); margin-block: 16px; }
.speed-choice.ui-button { height: auto; min-height: 104px; padding: 14px 16px; justify-content: stretch; border-color: var(--border-1); }
.speed-choice :deep(.ui-button__label) { display: block; width: 100%; min-width: 0; text-align: left; }
.speed-choice--selected.ui-button { color: var(--text-1); background: var(--surface-3); border-color: var(--accent); }
.speed-choice__copy { display: grid; gap: 12px; color: var(--text-2); white-space: normal; }
.speed-choice__heading { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px; }
.speed-choice__heading strong { color: var(--text-1); font-size: 17px; }
.speed-status { color: var(--text-2); border-radius: 6px; padding: 4px 8px; font-size: 12px; background: var(--surface-2); }
.speed-status[data-tone="good"] { color: var(--success); }
.speed-status[data-tone="risk"] { color: var(--danger); }
.speed-status[data-tone="notice"] { color: var(--warning); }
.speed-results h3 { margin-block: 0 6px; }
.speed-metric { min-width: 0; display: grid; align-content: start; gap: 10px; padding: 16px; background: var(--surface-3); border-radius: 10px; }
.speed-metric p { margin: 0; }
.speed-metric__value strong { font-size: 28px; }
.speed-metric__value span, .speed-metric__target, .speed-metric__unavailable { color: var(--text-2); }
.speed-link { display: inline-block; padding-block: 10px; color: var(--accent); font-weight: 650; }
.speed-results .slo-detail { border-top: 1px solid var(--border-1); margin-top: 8px; }
@media (max-width: 650px) {
  .speed-picker { grid-template-columns: minmax(0, 1fr); gap: 8px; }
  .speed-choice.ui-button { min-height: 52px; padding: 10px 12px; }
  .speed-choice__copy { gap: 4px; }
  .speed-intro > .ui-button { min-height: 44px; }
}

.slo-detail > summary {
  cursor: pointer;
  padding-block: var(--s-2);
}

.slo-facts {
  display: grid;
  gap: 6px;
  margin: 0;
}

.slo-reasons,
.slo-blockers ul {
  display: grid;
  gap: 8px;
  margin: 12px 0 0;
  padding-left: 20px;
}
</style>
