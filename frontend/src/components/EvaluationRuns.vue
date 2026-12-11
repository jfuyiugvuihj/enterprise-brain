<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { errorDetail, http } from '../lib/http'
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
  evaluation_conditions_changed: '模型、代码或题集在执行前发生变化',
  queue_request_not_recorded: '任务未成功进入队列', model_unavailable: '本机模型无法回答',
  model_capacity: '本机模型容量不足', missing_answer: '未收到答案', answer_truncated: '答案被截断',
}
const conditions = {
  suite_version: '题集版本', model: '本机模型', scope_version: '合成资料版本',
  config: '配置修订', code_revision: '代码版本', coverage: '题目覆盖范围',
}
const metricNames = {
  answer_correctness: '答案正确率', evidence_coverage: '依据覆盖率', unsupported_claim_rate: '无依据断言比例',
}
const active = computed(() => runs.value.some(row => isRunning(row)) || isRunning(run.value))
const suiteOptions = computed(() => suites.value.map(row => ({ value: row.id, label: row.name })))
const runDate = new Intl.DateTimeFormat('sv-SE', { dateStyle: 'short', timeStyle: 'short' })
const runOptions = computed(() => runs.value.map(row => ({
  value: row.run_id,
  label: formatRunDate(row.created_at) + ' · ' + (statusText[row.status] || '状态未记录'),
})))
const previousOptions = computed(() => [{ value: '', label: '不比较' },
  ...runOptions.value.filter(row => row.value !== selected.value)])

const selectedSuite = computed(() => suites.value.find(item => item.id === suite.value))
const questions = computed(() => run.value?.report?.questions || [])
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
  return reasons[code] || code || '未记录'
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
    if (check === sequence) failed.value = errorDetail(err, '测试详情读取失败')
  } finally {
    if (check === sequence) detailLoading.value = false
  }
}

async function readRuns() {
  if (busy.value) return
  busy.value = true
  failed.value = ''
  try {
    const { data } = await http.get(endpoint)
    if (!opened) return
    if (!Array.isArray(data?.runs) || !Array.isArray(data?.suites)) throw new Error('评测记录不完整')
    runs.value = data.runs
    suites.value = data.suites
    if (!data.suites.some(item => item.id === suite.value)) suite.value = data.suites[0]?.id || ''
    if (!selected.value) selected.value = data.runs[0]?.run_id || ''
    await readRun()
  } catch (err) {
    failed.value = errorDetail(err, '评测记录无法读取')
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
    failed.value = err?.response?.status === 409 ? '已有评测正在执行。' : errorDetail(err, '未能启动评测')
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
</script>

<template>
  <div class="answer-test" data-testid="evaluation-runs">
    <section class="answer-test__start panel-card" aria-labelledby="answer-test-start">
      <div>
        <h3 id="answer-test-start">用内置题目检查回答</h3>
        <p v-if="selectedSuite" class="answer-test__suite">{{ selectedSuite.name }}</p>
        <p v-else class="demo-note">{{ busy ? '正在读取可用题目…' : '目前没有可用的测试题。' }}</p>
        <p class="demo-note">由本机模型作答。这里会显示进度和本次结果。</p>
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
        <UiButton v-for="option in runOptions" :key="option.value" :label="option.label"
          :aria-pressed="selected === option.value" class="answer-test__history-entry"
          :class="{ 'answer-test__history-entry--selected': selected === option.value }"
          @click="choose(option.value)" />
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
            variant="secondary" label="重新跑这套题" :disabled="active || busy" @click="start(run.run_id)"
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
              <h4>先看需要核对的题<span v-if="attention.length">（{{ attention.length }} 道）</span></h4>
              <p v-if="!attention.length && graded.length">这次已评分的题都通过了。</p>
              <p v-else-if="!attention.length">这次没有可核对的判分结果。</p>
              <AnswerTestQuestion v-for="row in attention" :key="row.id" :row="row"
                :status="questionStatus(row)" :error="row.error ? reason(row.error) : ''" />
            </section>
            <details v-if="otherQuestions.length" class="answer-test__disclosure">
              <summary>查看其他题（{{ otherQuestions.length }} 道）</summary>
              <AnswerTestQuestion v-for="row in otherQuestions" :key="row.id" :row="row"
                :status="questionStatus(row)" :error="row.error ? reason(row.error) : ''" />
            </details>
          </template>
          <p v-else-if="isRunning(run)" class="demo-note">页面每隔几秒更新。完成后可以查看具体答案。</p>
          <p v-else class="demo-note">这次没有生成结果。</p>

          <details v-if="(runOptions.length > 1 && run.report) || run.conditions || run.retry_of" class="answer-test__disclosure">
            <summary>对比或查看测试设置</summary>
            <UiSelect v-if="runOptions.length > 1 && run.report" :model-value="against"
              label="想和哪次比较？" :options="previousOptions" @update:model-value="pickPrevious" />
            <div v-if="run.comparison" data-testid="evaluation-comparison">
              <p v-if="!run.comparison.comparable">
                条件不同，无法直接比较。不同项是 {{ run.comparison.different.map(key => conditions[key] || key).join('、') }}。
              </p>
              <p v-for="(value, name) in run.comparison.deltas" :key="name">
                {{ metricNames[name] || name }} · {{ (value * 100).toFixed(2) }} 个百分点
              </p>
            </div>
            <dl v-if="run.conditions" class="answer-test__conditions">
              <div><dt>本机模型</dt><dd>{{ run.conditions.model || '未记录' }}</dd></div>
              <div><dt>使用的资料</dt><dd>{{ run.conditions.scope || '未记录' }}</dd></div>
              <div><dt>题目版本</dt><dd>{{ run.conditions.suite_version || '未记录' }}</dd></div>
              <div><dt>资料版本</dt><dd>{{ run.conditions.scope_version || '未记录' }}</dd></div>
              <div><dt>设置版本</dt><dd>{{ run.conditions.config?.revision || '未记录' }}</dd></div>
              <div><dt>程序版本</dt><dd>{{ run.conditions.code_revision || '未记录' }}</dd></div>
              <div v-if="run.retry_of"><dt>重试来源</dt><dd>{{ run.retry_of }}</dd></div>
            </dl>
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
.answer-test__questions, .answer-test__conditions { display: grid; gap: 10px; }
.answer-test__disclosure { border-top: 1px solid var(--border-1); }
.answer-test__disclosure > summary { padding-block: 10px; color: var(--accent); cursor: pointer; }
.answer-test__conditions > div { display: grid; gap: 2px; }
.answer-test__conditions dd { overflow-wrap: anywhere; margin: 0; color: var(--text-2); }
@media (max-width: 700px) {
  .answer-test__workspace { grid-template-columns: minmax(0, 1fr); }
  .answer-test__actions > .ui-button { min-height: 44px; }
}
</style>
