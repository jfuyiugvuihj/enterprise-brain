<script setup>
import { computed, onUnmounted, ref } from 'vue'
import { errorDetail, http } from '../lib/http'
import { UiButton, UiErrorState, UiSelect } from './ui'

const endpoint = '/evaluations/runs'
const runs = ref([])
const suites = ref([])
const suite = ref('')
const selected = ref('')
const against = ref('')
const run = ref(null)
const busy = ref(false)
const failed = ref('')
let timer
let opened = false
let sequence = 0
const statusText = { queued: '排队中', running: '评测中', completed: '已完成', failed: '失败' }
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
const runOptions = computed(() => runs.value.map(row => ({
  value: row.run_id,
  label: `${row.created_at?.slice(0, 19).replace('T', ' ') || ''} · ${statusText[row.status] || row.status}`,
})))
const previousOptions = computed(() => [{ value: '', label: '不比较' },
  ...runOptions.value.filter(row => row.value !== selected.value)])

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
  try {
    const { data } = await http.get(`${endpoint}/${encodeURIComponent(id)}`, {
      params: against.value ? { against: against.value } : {},
    })
    if (!opened || check !== sequence) return
    run.value = data
    if (isRunning(data)) timer = setTimeout(readRun, 4000)
    else if (runs.value.some(row => row.run_id === id && isRunning(row))) void readRuns()
  } catch (err) {
    if (check === sequence) failed.value = errorDetail(err, '评测进度读取失败')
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
    if (!suite.value) suite.value = data.suites[0]?.id || ''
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

function toggle(event) {
  opened = event.target.open
  if (opened) void readRuns()
  else {
    haltTimer()
    sequence += 1
  }
}

onUnmounted(() => {
  opened = false
  haltTimer()
  sequence += 1
})
</script>

<template>
  <details class="panel-card" data-testid="evaluation-runs" @toggle="toggle">
    <summary>运行合成题集</summary>
    <p>题集只使用内置合成资料，由本机模型作答。任务完成后可在这里查逐题结果。</p>
    <UiErrorState v-if="failed" title="评测运行" :description="failed" retryable @retry="readRuns" />
    <div class="evaluation-actions">
      <UiSelect v-if="suiteOptions.length" v-model="suite" label="题集" :options="suiteOptions" />
      <UiButton label="开始评测" :loading="busy" :disabled="active || !suite" @click="start()" />
      <UiButton variant="secondary" label="刷新运行" :disabled="busy" @click="readRuns" />
    </div>
    <div v-if="runOptions.length" class="evaluation-actions">
      <UiSelect :model-value="selected" label="历史运行" :options="runOptions" @update:model-value="choose" />
      <UiSelect v-if="runOptions.length > 1 && run?.report" :model-value="against" label="对比历史" :options="previousOptions" @update:model-value="pickPrevious" />
    </div>
    <template v-if="run">
      <p role="status" data-testid="evaluation-progress">
        {{ statusText[run.status] }} · 已处理 {{ run.processed }}/{{ run.total }} 题 · 失败 {{ run.failed_count }} 题
      </p>
      <p v-if="run.error">{{ reason(run.error) }}</p>
      <p v-if="run.retry_of">重试自 {{ run.retry_of }}</p>
      <UiButton
        v-if="run.status === 'failed' || (run.status === 'completed' && run.failed_count)"
        variant="secondary" label="重新运行此题集" :disabled="active || busy" @click="start(run.run_id)"
      />
      <p>{{ run.conditions?.model }} · {{ run.conditions?.scope }} · 配置修订 {{ run.conditions?.config?.revision }}</p>
      <details v-if="run.conditions">
        <summary>运行版本</summary>
        <p>题集 {{ run.conditions.suite_version }}</p>
        <p>合成资料 {{ run.conditions.scope_version }}</p>
        <p>代码 {{ run.conditions.code_revision }}</p>
      </details>
      <section v-if="run.comparison" data-testid="evaluation-comparison">
        <h4>历史对比</h4>
        <p v-if="!run.comparison.comparable">
          比较条件有差异：{{ run.comparison.different.map(key => conditions[key] || key).join('、') }}。
        </p>
        <p v-for="(value, name) in run.comparison.deltas" :key="name">
          {{ metricNames[name] || name }} · {{ (value * 100).toFixed(2) }} 个百分点
        </p>
      </section>
      <details v-if="run.report">
        <summary>逐题结果 · {{ run.report.answered }} 条回答，{{ run.report.failed }} 条失败</summary>
        <ol class="evaluation-questions">
          <li v-for="row in run.report.questions" :key="row.id">
            <strong>{{ row.question }}</strong>
            <p v-if="row.answer">{{ row.answer }}</p>
            <p v-if="row.error">{{ reason(row.error) }}</p>
            <p v-if="row.correct !== null">{{ row.correct ? '评分通过' : '评分未通过' }}</p>
            <p v-if="row.requires_evidence && row.evidence_status === 'missing'">缺少可核对的依据</p>
            <ul v-if="row.evidence?.length">
              <li v-for="evidence in row.evidence" :key="evidence.source_name">{{ evidence.source_name }} · {{ evidence.excerpt }}</li>
            </ul>
          </li>
        </ol>
      </details>
    </template>
  </details>
</template>

<style scoped>
.evaluation-actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--s-3);
  align-items: end;
  margin-block: var(--s-3);
}

.evaluation-questions {
  overflow-wrap: anywhere;
}
</style>
