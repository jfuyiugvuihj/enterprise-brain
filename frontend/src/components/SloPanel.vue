<script>
export default { name: 'SloPanel' }
</script>

<script setup>
import OperationsOverview from './OperationsOverview.vue'
import { computed, onUnmounted, ref } from 'vue'
import {
  SLO_FACE_DENIED,
  SLO_FACE_LOADING,
  SLO_FACE_READY,
  SLO_FACE_STORAGE,
  SLO_FACE_UNAUTHORIZED,
  SLO_RETRYABLE_FACES,
  SLO_STATUS_INSUFFICIENT,
  SLO_STATUS_MEASURED,
  SLO_STATUS_NOT_MEASURABLE,
  loadSlo,
  sloBlankView,
} from '../lib/slo'
import { UiButton, UiEmptyState, UiErrorState, UiLoadingState } from './ui'

/** 取数闸门（沿用 R316 / R399 那一枚手法，不发明第二套）：每次读领一号，作废用旧号。 */
let sloToken = 0

const view = ref(sloBlankView())
const busy = ref(false)

const loading = computed(() => view.value.face === SLO_FACE_LOADING)
const ready = computed(() => view.value.face === SLO_FACE_READY)
const failureMessages = {
  [SLO_FACE_UNAUTHORIZED]: '登录后才能查看等待时间。',
  [SLO_FACE_DENIED]: '你没有权限查看等待时间，请联系管理员。',
  [SLO_FACE_STORAGE]: '暂时无法读取速度记录，请稍后再来。',
}
const tiers = computed(() => view.value.tiers || [])
const chosenLane = ref('')
const selectedTier = computed(() => tiers.value.find(tier => tier.id === chosenLane.value) || tiers.value[0])
const laneNames = { qa: '知识问答', analysis: '数据分析', report: '生成报告' }
const numberNames = {
  first_text_p95_ms: '看到第一行答案',
  progress_interval_p95_ms: '两次进度更新之间',
  end_to_end_p95_ms: '等任务结束',
}
const durationNumber = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 3 })

function laneName(tier) {
  return Object.hasOwn(laneNames, tier.lane) ? laneNames[tier.lane] : '其他任务'
}

function numberName(slot, tier) {
  if (slot.key === 'end_to_end_p95_ms') {
    if (tier.lane === 'qa') return '等问答结束'
    if (tier.lane === 'analysis') return '等分析结束'
    if (tier.lane === 'report') return '等报告任务结束'
  }
  return numberNames[slot.key]
}

function seconds(ms) {
  return typeof ms === 'number' ? durationNumber.format(ms / 1000) + ' 秒' : '未记录'
}

function tierSummary(tier) {
  const total = tier.numbers.find(number => number.key === 'end_to_end_p95_ms')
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
  return numbers.filter(slot => Object.hasOwn(numberNames, slot.key)).toSorted((left, right) =>
    Number(left.key === 'end_to_end_p95_ms') - Number(right.key === 'end_to_end_p95_ms'))
})

function unavailableText(slot) {
  if (slot.status === SLO_STATUS_INSUFFICIENT) {
    return slot.shortfallCount > 0 ? '还差 ' + slot.shortfallCount + ' 条记录。' : '记录太少，暂时无法给出等待时间。'
  }
  return slot.status === SLO_STATUS_NOT_MEASURABLE ? '这一项还没有开始记录。' : '目前没有可显示的等待时间。'
}

async function loadIntoView() {
  const mine = ++sloToken
  busy.value = true
  view.value = sloBlankView(SLO_FACE_LOADING)
  const next = await loadSlo()
  if (mine !== sloToken) return
  view.value = next
  busy.value = false
}

const opened = ref(false)
function openMeasures(event) {
  if (event.target.open && !opened.value) {
    opened.value = true
    void loadIntoView()
  }
}
onUnmounted(() => { sloToken += 1 })

function observedText(tier) {
  return tier.observedCount === null ? '记录条数未知' : '已记录 ' + tier.observedCount + ' 次任务'
}
</script>

<template>
  <div class="panel-shell admin-workspace" data-testid="slo-panel" :data-face="view.face">
    <OperationsOverview />
    <details class="extra-speed" @toggle.self="openMeasures">
      <summary>按任务类型查看等待时间和目标</summary>
      <p>以下只统计本次服务启动后收集的记录，不随上方时间切换。</p>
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

    <UiLoadingState v-if="loading" label="正在读取等待时间" :rows="3" data-testid="slo-loading" />

    <UiErrorState
      v-else-if="!ready"
      :title="failureMessages[view.face] || '未能读取等待时间，请重试。'"
      :retryable="SLO_RETRYABLE_FACES.includes(view.face)"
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
            <span data-testid="slo-observed">{{ observedText(tier) }}</span>
          </span>
        </UiButton>
      </div>
      <UiEmptyState v-if="!selectedTier" title="还没有可查看的速度记录" description="稍后可重新读取。" />
      <section v-for="tier in selectedTier ? [selectedTier] : []" :key="tier.id" class="panel-card speed-results">
        <h3>{{ laneName(tier) }}的等待时间</h3>
        <div class="speed-metrics" data-testid="slo-numbers">
          <p v-if="!displayedNumbers.length" class="demo-note">这类任务暂时没有可显示的等待时间。</p>
          <div v-for="slot in displayedNumbers" :key="slot.key" class="speed-metric">
            <strong>{{ numberName(slot, tier) }}</strong>
            <template v-if="slot.status === SLO_STATUS_MEASURED && (slot.p50Value !== null || slot.p95Value !== null)">
              <p v-if="slot.p50Value !== null" class="speed-metric__value">
                <strong>{{ seconds(slot.p50Value) }}</strong> <span>一半记录在这个时间内</span>
              </p>
              <p v-if="slot.p95Value !== null">约每 20 次中有 19 次在 {{ seconds(slot.p95Value) }}内</p>
            </template>
            <p v-else class="speed-metric__unavailable">{{ unavailableText(slot) }}</p>
            <p class="speed-metric__target">{{ slot.hasTarget ? '目标在 ' + seconds(slot.targetValue) + '内完成' : '尚未设定目标' }}</p>
          </div>
        </div>
        <RouterLink :to="{ name: 'traces' }" class="speed-link">查看每次任务的用时 →</RouterLink>
        <details class="slo-detail" data-testid="slo-explanation">
          <summary>时间怎么算？</summary>
          <p v-if="tier.lane === 'qa'">等到第一行答案，是指从发送问题到屏幕上出现第一行文字。</p>
          <p>总耗时从发起任务算到任务结束，包含成功、失败和取消的任务。</p>
          <p>记录太少时，先显示还差多少条，等记录够了再显示实际等待时间。</p>
        </details>
      </section>
    </template>
    </details>
  </div>
</template>

<style scoped>
.extra-speed { padding: 16px 20px; border: 1px solid var(--border-1); background:white; border-radius:14px; }
.extra-speed > summary { cursor:pointer; font-weight:600; }
.extra-speed > p { margin-block: 12px; color:var(--text-2); }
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

.slo-detail > p {
  margin: 0 0 8px;
  color: var(--text-2);
}
</style>
