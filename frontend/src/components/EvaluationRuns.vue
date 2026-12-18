<script setup>
import RecordFinder from './ui/RecordFinder.vue'
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { errorCodeOf, errorText } from '../lib/errcodes'
import { http } from '../lib/http'
import AnswerTestQuestion from './AnswerTestQuestion.vue'
import { UiButton, UiEmptyState, UiErrorState, UiSelect } from './ui'

const endpoint = '/evaluations/runs'
const runs = ref([])
const suites = ref([])
const suite = ref('')
const selected = ref('')
const against = ref('')
const run = ref(null)
const busy = ref(false)
const failed = ref('')
const detailLoading = ref(false)
let timer
let opened = false
let sequence = 0
const statusText = { queued: '排队中', running: '正在答题', completed: '已完成', failed: '失败' }
const reasons = {
  queue_saturated: '任务队列已满', queue_unavailable: '任务队列无法连接',
  evaluation_queue_stopped: '任务队列已停止执行', evaluation_no_answers: '本机模型未交回有效答案',
  evaluation_conditions_changed: '测试条件发生变化，请重新开始一次测试。',
  queue_request_not_recorded: '任务未成功进入队列', model_unavailable: '本机模型无法回答',
  model_capacity: '本机模型容量不足', missing_answer: '未收到答案', answer_truncated: '答案被截断',
}
const conditions = {
  suite_version: '题目', model: '答题模型', scope_version: '参考资料',
  config: '答题设置', code_revision: '系统版本', coverage: '已答题目范围',
}
const metricNames = {
  answer_correctness: '答对的比例', evidence_coverage: '能找到依据的比例', unsupported_claim_rate: '含有无法核对说法的比例',
}
const active = computed(() => runs.value.some(row => isRunning(row)) || isRunning(run.value))
const suiteOptions = computed(() => suites.value.map(row => ({ value: row.id, label: row.name })))
const runDate = new Intl.DateTimeFormat('sv-SE', { dateStyle: 'short', timeStyle: 'short' })
const runOptions = computed(() => runs.value.map(row => ({
  value: row.run_id, category: statusText[row.status] || '状态未记录',
  label: formatRunDate(row.created_at) + ' · ' + (statusText[row.status] || '状态未记录'),
})))
const previousOptions = computed(() => [{ value: '', label: '不比较' },
  ...runOptions.value.filter(row => row.value !== selected.value)])

const selectedSuite = computed(() => suites.value.find(item => item.id === suite.value))
const questions = computed(() => run.value?.report?.questions || [])
const comparison = computed(() => run.value?.comparison)
const comparisonDifferences = computed(() => {
  if (!comparison.value || comparison.value.comparable) return []
  return [...new Set((comparison.value.different || []).map(key =>
    Object.hasOwn(conditions, key) ? conditions[key] : '其他测试条件'
  ))]
})
const comparisonResults = computed(() => Object.entries(comparison.value?.deltas || {})
  .filter(([name, value]) => Object.hasOwn(metricNames, name) && Number.isFinite(value))
  .map(([name, value]) => ({ name, label: metricNames[name], value: value * 100 })))
const attention = computed(() => questions.value.filter(needsReview))
const otherQuestions = computed(() => questions.value.filter(row => !needsReview(row)))
const graded = computed(() => questions.value.filter(row => typeof row.correct === 'boolean'))
const rightCount = computed(() => graded.value.filter(row => row.correct).length)
const percent = new Intl.NumberFormat('zh-CN', { style: 'percent', maximumFractionDigits: 1 })
const sec = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 2 })
const summaryCards = computed(() => {
  const metrics = run.value?.report?.metrics || {}
  return [
    { label: '已判分的题里，答对了', value: graded.value.length ? rightCount.value + ' / ' + graded.value.length + ' 题' : '暂无判分',
      note: '未作答或没有评分的题目单独列出' },
    { label: '能找到回答依据', value: Number.isFinite(metrics.evidence_coverage) ? percent.format(metrics.evidence_coverage) : '暂无读数',
      note: '回答中可以核对到资料的比例' },
    { label: '平均答题时间', value: Number.isFinite(metrics.latency_ms?.average) ? sec.format(metrics.latency_ms.average / 1000) + ' 秒' : '暂无读数',
      note: '仅统计记录了耗时的回答' },
  ]
})

function needsReview(row) {
  return row.correct === false || row.status === 'not_run' || Boolean(row.error)
    || (row.requires_evidence && row.evidence_status === 'missing')
}

function questionStatus(row) {
  if (row.error) return reason(row.error)
  if (row.status === 'not_run') return '这道题还没运行'
  if (row.correct === false && row.requires_evidence && row.evidence_status === 'missing') return '未通过，且缺少可核对的依据'
  if (row.correct === false) return '回答未达到这道题的要求'
  if (row.requires_evidence && row.evidence_status === 'missing') return '缺少可核对的依据'
  return row.correct === true ? '通过评分' : '这道题未判分'
}

function formatRunDate(raw) {
  const date = new Date(raw || '')
  return Number.isNaN(date.getTime()) ? '日期未记录' : runDate.format(date)
}

function isRunning(value) {
  return ['queued', 'running'].includes(value?.status)
}

function reason(code) {
  return Object.hasOwn(reasons, code) ? reasons[code] : '这次测试遇到了问题。'
}

function requestError(err, fallback) {
  const code = errorCodeOf(err)
  if (['authentication_required', 'permission_denied', 'account_unavailable'].includes(code)) return errorText(code)
  if (err?.response?.status === 409) return '已有测试在进行，请刷新后查看进度。'
  return fallback
}

function haltTimer() {
  if (timer !== undefined) clearTimeout(timer)
  timer = undefined
}

async function readRun() {
  haltTimer()
  const check = ++sequence
  const id = selected.value
  if (!id) {
    run.value = null
    return
  }
  detailLoading.value = !run.value
  try {
    const { data } = await http.get(`${endpoint}/${encodeURIComponent(id)}`, {
      params: against.value ? { against: against.value } : {},
    })
    if (!opened || check !== sequence) return
    run.value = data
    if (isRunning(data)) timer = setTimeout(readRun, 4000)
    else {
      runs.value = runs.value.map(row => row.run_id === id ? { ...row, status: data.status } : row)
      if (active.value) timer = setTimeout(readRuns, 4000)
    }
  } catch (err) {
    if (check === sequence) failed.value = requestError(err, '暂时无法读取这次结果，请刷新后再试。')
  } finally {
    if (check === sequence) detailLoading.value = false
  }
}

async function readRuns() {
  if (busy.value) return
  busy.value = true
  failed.value = ''
  try {
    const { data } = await http.get(endpoint, { params: { directory: true } })
    if (!opened) return
    if (!Array.isArray(data?.runs) || !Array.isArray(data?.suites)) throw new Error('评测记录不完整')
    runs.value = data.runs
    suites.value = data.suites
    if (!data.suites.some(item => item.id === suite.value)) suite.value = data.suites[0]?.id || ''
    if (!selected.value) selected.value = data.runs[0]?.run_id || ''
    await readRun()
  } catch (err) {
    failed.value = requestError(err, '暂时无法读取历次结果，请刷新后再试。')
  } finally {
    busy.value = false
  }
}

async function start(retryOf = null) {
  if (busy.value || active.value || !suite.value) return
  busy.value = true
  failed.value = ''
  try {
    const { data } = await http.post(endpoint, { suite_id: suite.value, retry_of: retryOf })
    if (!opened) return
    selected.value = data.run_id
    against.value = ''
    run.value = data
  } catch (err) {
    failed.value = requestError(err, '这次测试未能开始，请刷新后查看最新进度。')
    return
  } finally {
    busy.value = false
  }
  await readRuns()
}

function choose(value) {
  selected.value = value
  against.value = ''
  run.value = null
  failed.value = ''
  void readRun()
}

function pickPrevious(value) {
  against.value = value
  failed.value = ''
  void readRun()
}

onMounted(() => {
  opened = true
  void readRuns()
})

onUnmounted(() => {
  opened = false
  haltTimer()
  sequence += 1
})
function describeQuestion(row) {
  return { id: row.id, label: row.question, detail: questionStatus(row), category: needsReview(row) ? '需核对' : '其他题',
    keywords: [row.expected_answer, row.answer].join(' ') }
}
</script>

<template>
  <div class="answer-test" data-testid="evaluation-runs">
    <section class="answer-test__start panel-card" aria-labelledby="answer-test-start">
      <div>
        <h3 id="answer-test-start">用内置题目检查回答</h3>
        <p v-if="selectedSuite" class="answer-test__suite">{{ selectedSuite.name }}</p>
        <p v-else class="demo-note">{{ busy ? '正在读取可用题目…' : '目前没有可用的测试题。' }}</p>
        <p class="demo-note">系统会自动答题。测试完成后，可以逐题查看回答和依据。</p>
      </div>
      <div class="answer-test__actions">
        <UiSelect v-if="suiteOptions.length > 1" v-model="suite" label="选择一套题" :options="suiteOptions" />
        <UiButton variant="primary" label="开始测试" :loading="busy" :disabled="active || !suite" @click="start()" />
      </div>
      <p v-if="active" role="status" class="answer-test__queued">已有测试在进行，结束后可以开始下一次。</p>
    </section>

    <UiErrorState v-if="failed" title="暂时无法读取或运行测试" :description="failed" retryable @retry="readRuns" />

    <div v-if="runOptions.length" class="answer-test__workspace">
      <section class="panel-card answer-test__history" aria-labelledby="answer-test-history">
        <div class="answer-test__heading">
          <h3 id="answer-test-history">历次结果</h3>
          <UiButton variant="ghost" size="sm" label="刷新" :disabled="busy" @click="readRuns" />
        </div>
        <RecordFinder v-slot="{ rows }" :items="runOptions" chronological :describe="row => ({ ...row, id: row.value })"
          label="查找测试记录" placeholder="搜索日期或结果">
        <UiButton v-for="option in rows" :key="option.value" :label="option.label"
          :aria-pressed="selected === option.value" class="answer-test__history-entry"
          :class="{ 'answer-test__history-entry--selected': selected === option.value }"
          @click="choose(option.value)" />
        </RecordFinder>
      </section>

      <section class="panel-card answer-test__result" aria-labelledby="answer-test-result">
        <h3 id="answer-test-result">本次测试结果</h3>
        <p v-if="detailLoading" role="status">正在读取这次结果…</p>
        <template v-else-if="run">
          <p class="demo-note" role="status" data-testid="evaluation-progress">
            {{ statusText[run.status] || '状态未记录' }} · 已处理 {{ run.processed }}/{{ run.total }} 题
          </p>
          <p v-if="run.error" role="status">{{ reason(run.error) }}</p>
          <UiButton
            v-if="run.status === 'failed' || (run.status === 'completed' && run.failed_count)"
            variant="secondary" label="重新测试这套题" :disabled="active || busy" @click="start(run.run_id)"
          />

          <template v-if="run.report">
            <dl class="answer-test__metrics">
              <div v-for="card in summaryCards" :key="card.label">
                <dt>{{ card.label }}</dt>
                <dd>
                  <strong>{{ card.value }}</strong>
                  <span>{{ card.note }}</span>
                </dd>
              </div>
            </dl>
            <section class="answer-test__questions" aria-label="需要先看的题">
              <h4>全部测试题<span v-if="attention.length">（{{ attention.length }} 道需核对，已排在前面）</span></h4>
              <p v-if="!attention.length && graded.length">这次已评分的题都通过了。</p>
              <p v-else-if="!attention.length">这次没有可核对的判分结果。</p>
              <RecordFinder :key="selected" v-slot="{ rows }" :items="[...attention, ...otherQuestions]" :describe="describeQuestion"
                label="查找测试题" placeholder="搜索问题、参考答案或实际回答">
                <AnswerTestQuestion v-for="row in rows" :key="row.id" :row="row"
                  :status="questionStatus(row)" :error="row.error ? reason(row.error) : ''" />
              </RecordFinder>
            </section>
          </template>
          <p v-else-if="isRunning(run)" class="demo-note">页面每隔几秒更新。完成后可以查看具体答案。</p>
          <p v-else class="demo-note">这次没有生成结果。</p>

          <details v-if="runOptions.length > 1 && run.report" class="answer-test__disclosure">
            <summary>与以前的结果比较</summary>
            <UiSelect searchable :model-value="against" label="想和哪次比较？" :options="previousOptions"
              @update:model-value="pickPrevious" />
            <div v-if="comparison" data-testid="evaluation-comparison">
              <p v-if="!comparison.comparable">
                这两次测试的条件不同，结果无法直接比较。<template v-if="comparisonDifferences.length">不同之处包括{{ comparisonDifferences.join('、') }}。</template>
              </p>
              <p v-for="result in comparisonResults" :key="result.name">
                {{ result.label }}{{ result.value === 0 ? '相同' : (result.value > 0 ? '高出 ' : '低了 ') + sec.format(Math.abs(result.value)) + ' 个百分点' }}
              </p>
            </div>
          </details>
        </template>
      </section>
    </div>
    <UiEmptyState v-else-if="!busy && !failed" title="还没有测试结果"
      description="点上方「开始测试」，完成后会显示答对了多少题，也可以打开每道题核对。" />
  </div>
</template>

<style scoped>
.answer-test { display: grid; gap: 16px; min-width: 0; }
.answer-test h3, .answer-test h4, .answer-test p { margin-block: 0; }
.answer-test p + p { margin-block-start: 6px; }
.answer-test__start { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px 18px; background: var(--surface-3); }
.answer-test__start h3 { margin-bottom: 6px; }
.answer-test__suite { color: var(--text-1); }
.answer-test__actions, .answer-test__heading { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
.answer-test__heading { justify-content: space-between; }
.answer-test__queued { flex-basis: 100%; color: var(--text-2); }
.answer-test__workspace { display: grid; grid-template-columns: minmax(180px, 1fr) minmax(0, 2.8fr); gap: 14px; align-items: start; }
.answer-test__history, .answer-test__result { display: grid; gap: 12px; min-width: 0; }
.answer-test__history-entry.ui-button { width: 100%; min-height: 44px; height: auto; white-space: normal; justify-content: flex-start; text-align: left; }
.answer-test__history-entry--selected.ui-button { background: var(--surface-3); border-color: var(--accent); }
.answer-test__metrics { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 140px), 1fr)); gap: 10px; margin: 0; }
.answer-test__metrics > div { display: grid; gap: 4px; min-width: 0; padding: 10px 12px; border-radius: 8px; background: var(--surface-3); }
.answer-test__metrics dt { font-weight: 650; }
.answer-test__metrics dd { display: grid; gap: 3px; margin: 0; }
.answer-test__metrics dd strong { font-size: 23px; }
.answer-test__metrics dd span { color: var(--text-2); font-size: 12px; }
.answer-test__questions { display: grid; gap: 10px; }
.answer-test__disclosure { border-top: 1px solid var(--border-1); }
.answer-test__disclosure > summary { padding-block: 10px; color: var(--accent); cursor: pointer; }
@media (max-width: 700px) {
  .answer-test__workspace { grid-template-columns: minmax(0, 1fr); }
  .answer-test__actions > .ui-button { min-height: 44px; }
}
</style>
