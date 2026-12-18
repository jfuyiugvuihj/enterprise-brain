<script>
export default { name: 'EvaluationsPanel' }
</script>

<script setup>
import AnswerReview from './AnswerReview.vue'
import EvaluationRuns from './EvaluationRuns.vue'
import { ROLE_KEY } from '../lib/http'
import { computed, onMounted, onUnmounted, reactive, ref } from 'vue'
import {
  EVAL_FACE_DENIED,
  EVAL_FACE_UNAUTHORIZED,
  EVAL_FACE_EMPTY,
  EVAL_FACE_LOADING,
  EVAL_FACE_READY,
  EVAL_LOADING_TEXT,
  evaluationsFaceView,
  evaluationsBlankView,
  loadEvaluations,
} from '../lib/evaluations'
import { UiButton, UiEmptyState, UiErrorState, UiField, UiLoadingState, UiTable } from './ui'

/** 取数闸门（与 R316 / R399 / R494 同一手法）：每次读领一号，作废用旧号。 */
let evaluationsToken = 0

const view = ref(evaluationsBlankView())
const busy = ref(false)
/** 表单里只躺一枚 limit：它是这份回执唯一一枚查询参数，空着就是不带。 */
const form = reactive({ limit: '' })

const isAdmin = typeof localStorage !== 'undefined' && localStorage.getItem(ROLE_KEY) === 'admin'
const canRun = computed(() => isAdmin && ![EVAL_FACE_DENIED, EVAL_FACE_UNAUTHORIZED].includes(view.value.face))
const loading = computed(() => view.value.face === EVAL_FACE_LOADING)
const ready = computed(() => view.value.face === EVAL_FACE_READY)
const isEmpty = computed(() => view.value.face === EVAL_FACE_EMPTY)
const failure = computed(() => {
  if (loading.value || ready.value || isEmpty.value) return null
  return evaluationsFaceView(view.value)
})
const rows = computed(() => (ready.value ? view.value.rows || [] : []))
const suites = computed(() => (ready.value || isEmpty.value ? view.value.suites || [] : []))
const limits = computed(() => view.value.limits || {})
const head = computed(() => view.value.head || {})

const reportColumns = [
  { key: 'id', label: '报告名称' },
  { key: 'metrics', label: '关键指标' },
  { key: 'statusText', label: '读取情况' },
  { key: 'modifiedText', label: '更新时间' },
]

const reportSummaryMetrics = new Set([
  'total', 'answer_correctness', 'evidence_coverage', 'overall_pass_rate', 'latency_average',
])

const suiteColumns = [
  { key: 'id', label: '题目清单' },
  { key: 'existsText', label: '可用情况' },
  { key: 'caseCountText', label: '题目数量' },
]

async function loadIntoView() {
  const mine = ++evaluationsToken
  busy.value = true
  view.value = evaluationsBlankView(EVAL_FACE_LOADING)
  const next = await loadEvaluations(form.limit)
  if (mine !== evaluationsToken) return
  view.value = next
  busy.value = false
}

onMounted(loadIntoView)
onUnmounted(() => { evaluationsToken += 1 })

function textOrUnrecorded(value) {
  const raw = typeof value === 'string' ? value.trim() : ''
  return raw || '未记录'
}

function metricText(metrics) {
  const summary = metrics.filter(item => reportSummaryMetrics.has(item.key))
  return summary.length ? summary.map(item => `${item.label} ${item.valueText}`).join('；') : '暂无可查看的结果'
}
</script>

<template>
  <div class="panel-shell admin-workspace" data-testid="evaluations-panel" :data-face="view.face">
    <header class="diagnostic-intro">
      <h2>系统答得对吗？</h2>
      <p>用带参考答案的题目，检查回答是否正确、有没有资料可核对。</p>
    </header>

    <AnswerReview v-if="canRun" />
    <EvaluationRuns v-if="canRun" />

    <UiLoadingState v-if="loading" :label="EVAL_LOADING_TEXT" :rows="3" data-testid="evaluations-loading" />

    <UiErrorState
      v-else-if="failure"
      :title="failure.title"
      :description="failure.description"
      :retryable="failure.retryable"
      :busy="busy"
      data-testid="evaluations-failure"
      @retry="loadIntoView"
    />

    <template v-else>
      <details class="panel-card eval-disclosure" data-testid="evaluations-reports">
        <summary>查看从服务器保存的报告</summary>
        <div class="eval-tools">
          <UiField v-model="form.limit" label="显示报告数" :hint="limits.maxReports === '未记录' ? '留空使用默认数量' : '留空使用默认数量，最多显示 ' + limits.maxReports" type="number" />
          <UiButton label="重新读取" variant="secondary" size="sm" :loading="busy" data-testid="reload-evaluations" @click="loadIntoView" />
        </div>
        <div class="section-head">
          <strong>已保存报告</strong>
          <span class="demo-note" data-testid="eval-status">{{ head.statusText }} · 共 <span data-testid="eval-total">{{ textOrUnrecorded(head.reportsTotal) }}</span> 份</span>
        </div>
        <p v-if="head.truncated" class="demo-note" data-testid="eval-truncated">{{ head.truncatedText }}</p>
        <p v-if="limits.clamped" class="demo-note">已按最多 {{ limits.maxReports }} 显示。</p>
        <UiEmptyState
          v-if="isEmpty"
          :title="view.title"
          :description="view.description"
          data-testid="evaluations-empty"
        />
        <UiTable
          v-else
          :columns="reportColumns"
          :rows="rows"
          row-key="id"
          aria-label="存着的评测报告"
          data-testid="eval-reports-table"
        >
          <template #cell-metrics="{ row }">
            <span class="eval-metrics" data-testid="eval-report-metrics">{{ metricText(row.metrics) }}</span>
          </template>
        </UiTable>
      </details>
    </template>

    <details v-if="(ready || isEmpty) && suites.length" class="panel-card eval-disclosure" data-testid="evaluations-sets">
      <summary>查看服务器上的题目清单</summary>
      <UiTable :columns="suiteColumns" :rows="suites" row-key="id" aria-label="可用题目清单" data-testid="eval-sets-table">
        <template #cell-id="{ row }">{{ row.id === 'business_evaluation_30' ? '经营场景练习题' : row.id }}</template>
      </UiTable>
    </details>
  </div>
</template>

<style scoped>
.eval-tools {
  display: flex;
  flex-wrap: wrap;
  align-items: end;
  gap: var(--s-3);
}

.eval-tools > :first-child {
  min-width: 8rem;
}

.eval-disclosure > summary {
  cursor: pointer;
  font-weight: 600;
  padding-block: var(--s-2);
}

.eval-metrics {
  display: block;
  min-width: 12rem;
  white-space: normal;
  line-height: 1.65;
}

</style>
