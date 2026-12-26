<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { FileText, RefreshCw } from 'lucide-vue-next'
import { http } from '../lib/http'
import { UiButton, UiDialog } from './ui'
import RecordFinder from './ui/RecordFinder.vue'

const endpoint = '/feedback/answers'
const labels = { all: '全部', pending: '待核实', published: '已发布', stale: '需重新核实' }
const list = ref([]), tab = ref('all'), loading = ref(false), failed = ref(false)
const open = ref(false), detail = ref(null), saving = ref(false), error = ref(''), notice = ref('')
const answer = ref(''), aliases = ref(''), checked = ref(false), changed = ref(false)
const filtered = computed(() => list.value.filter(row => tab.value === 'all' || row.state === tab.value))
const sources = computed(() => {
  const row = detail.value
  if (!row) return []
  const same = row.original_version === row.current_version
  return [{ label: same ? '原始来源 · 当前仍有效' : '原始来源', version: row.original_version },
    ...same ? [] : [{ label: '当前来源', version: row.current_version }]]
})
const readable = computed(() => !!detail.value?.previews[detail.value.current_version]?.text)
function describe(row) {
  return { id: row.id, label: row.question, detail: row.filename, keywords: labels[row.state] }
}
async function refresh() {
  if (loading.value) return
  failed.value = false
  loading.value = true
  try {
    const { data } = await http.get(endpoint)
    list.value = data.items
  } catch {
    list.value = []
    failed.value = true
  } finally { loading.value = false }
}

let serial = 0
watch(open, current => { if (!current) { serial++; detail.value = null } })
async function inspect(id) {
  const ticket = ++serial
  detail.value = null
  changed.value = checked.value = false
  notice.value = error.value = ''
  open.value = true
  try {
    const { data } = await http.get(endpoint + '/' + id)
    if (ticket !== serial) return
    detail.value = { ...data, reports: data.reports ?? [data], supportsGroups: Array.isArray(data.reports) }
    answer.value = data.version === data.current_version ? data.answer || '' : ''
    aliases.value = (data.aliases || []).join('\n')
  } catch {
    if (ticket === serial) error.value = '原始记录或资料暂时无法查看。请返回列表刷新后再试。'
  }
}
async function publish() {
  if (saving.value || changed.value || !checked.value || !answer.value.trim() || !readable.value) return
  saving.value = true
  error.value = ''
  const row = detail.value
  try {
    const { data } = await http.post(endpoint + '/' + row.id + '/publish', {
      revision: row.revision, stamp: row.stamp, checked: true, answer: answer.value.trim(),
      ...(row.supportsGroups ? { reviewed_ids: row.reports.map(item => item.id) } : {}),
      aliases: aliases.value.split('\n').map(x => x.trim()).filter(Boolean),
    })
    open.value = false
    notice.value = '已按第 ' + data.version + ' 版发布。' + (row.reports.length > 1
      ? '已处理 ' + row.reports.length + ' 条反馈，同事可在各自的原对话中查看结果。'
      : '原回答已保留，可用同义问法验证。')
    if (tab.value !== 'all') tab.value = 'published'
    await refresh()
  } catch (e) {
    changed.value = e.response?.data?.detail === 'version_changed'
    checked.value = false
    error.value = changed.value ? '反馈、资料版本或核实结果有更新，未发布。请重新核对。'
      : e.response?.data?.detail === 'duplicate_phrase' ? '这份资料已有相同问法，请先核对已发布的回答。'
      : e.response?.status === 422 ? '同义问法不能重复或与原问题相同，最多 10 行。'
      : '未能确认发布结果。请先刷新列表查看，避免重复操作。'
  } finally { saving.value = false }
}
onMounted(refresh)
</script>
<template>
  <section class="verify" data-testid="answer-review">
    <header><h3>回答核实</h3><UiButton size="sm" variant="ghost" :disabled="loading" @click="refresh"><RefreshCw :size="15" />刷新</UiButton></header>
    <p v-if="notice" role="status" class="notice">{{ notice }}</p>
    <p v-if="failed" role="alert">暂时取不到反馈，请点击刷新。</p>
    <p v-else-if="loading" role="status">正在核对资料版本…</p>
    <p v-else-if="!list.length">暂无反馈。员工在回答下方点击“反馈回答有误”后，可在这里核对原文并发布修正。</p>
    <template v-else>
      <nav aria-label="按核实状态查看">
        <UiButton v-for="(label, key) in labels" :key="key" size="sm" variant="ghost"
          :aria-pressed="tab === key" @click="tab = key">{{ label }} {{ key === 'all' ? list.length : list.filter(x => x.state === key).length }}</UiButton>
      </nav>
      <RecordFinder v-slot="{ rows }" :items="filtered" :describe="describe" label="查找反馈" placeholder="搜索问题、资料名称或状态" :page-size="6" chronological>
        <p v-if="!filtered.length">这个分类暂时没有记录。</p>
        <div v-for="row in rows" :key="row.id" class="entry">
          <div><strong>{{ row.question }}</strong><small>{{ row.filename }} · 引用第 {{ row.original_version }} 版 · 现行第 {{ row.current_version }} 版</small>
            <small v-if="row.count > 1" class="group-count">同一问题有 {{ row.count }} 条反馈{{ row.state === 'published' ? '，已一起核实' : '，可一起核实' }}</small>
          </div>
          <span :class="row.state">{{ labels[row.state] }}</span>
          <UiButton variant="secondary" size="sm" @click="inspect(row.id)">{{ row.state === 'published' ? '查看核实结果' : '核实回答' }}</UiButton>
        </div>
      </RecordFinder>
    </template>
    <UiDialog v-model="open" layout="review-answer" title="核实回答" :busy="saving" :close-on-backdrop="false">
      <div v-if="detail" class="review" data-testid="review-form">
        <div class="fact"><b>原问题</b><span>{{ detail.question }}</span></div>
        <template v-if="detail.reports.length > 1">
          <strong>同一问题的 {{ detail.reports.length }} 条反馈</strong>
          <p>请逐条核对。发布后，每位同事只能看到自己的反馈进度和核实后的回答。</p>
          <section v-for="(item,i) in detail.reports" :key="item.id" class="report-pair">
            <div class="fact"><b>反馈 {{ i + 1 }}</b><span>{{ item.reason }}</span></div>
            <details><summary>查看对应的原回答</summary><p>{{ item.original_answer }}</p></details>
          </section>
        </template>
        <template v-else>
          <div class="fact"><b>原回答</b><span>{{ detail.original_answer }}</span></div>
          <div class="fact"><b>反馈说明</b><span>{{ detail.reason }}</span></div>
        </template>
        <details v-for="source in sources" :key="source.version" open>
          <summary><FileText :size="16" />{{ source.label }} · 第 {{ source.version }} 版 · {{ detail.filename }}</summary>
          <p>{{ detail.previews[source.version].text || '暂时无法预览正文' }}</p>
          <small v-if="detail.previews[source.version].truncated">这里只展示部分原文，请到资料中心查阅全文。</small>
        </details>
        <p v-if="detail.state === 'stale'" class="warning">上次按第 {{ detail.version }} 版发布的回答已经停用，请重新核对。<br>{{ detail.answer }}</p>
        <label>核实后的回答<textarea v-model="answer" :disabled="saving" rows="3" maxlength="1000" placeholder="写出明确结论和适用条件，请勿包含个人信息。" @input="checked = false" /></label>
        <label>同义问法 <small>选填，每行一个，最多 10 个</small>
          <textarea v-model="aliases" :disabled="saving" rows="2" maxlength="1000" placeholder="只填与原问题意思相同的其他问法" @input="checked = false" />
        </label>
        <label class="confirm"><input v-model="checked" type="checkbox" :disabled="saving || !readable || changed">已核对现行第 {{ detail.current_version }} 版，回答可供有权查阅该资料的同事使用</label>
        <p v-if="!readable" class="warning">无法核对现行原文，暂不能发布。</p>
      </div>
      <p v-else-if="!error" role="status">正在读取原回答和资料…</p>
      <template #footer>
        <span v-if="error" role="alert">{{ error }}</span>
        <UiButton :disabled="saving" @click="open = false">取消</UiButton>
        <UiButton v-if="changed" variant="primary" @click="inspect(detail.id)">重新核对</UiButton>
        <UiButton v-else-if="detail" variant="primary" :loading="saving" :disabled="!answer.trim() || !checked || !readable || saving" @click="publish">确认发布</UiButton>
      </template>
    </UiDialog>
  </section>
</template>
<style scoped>
.verify { background:white; border:1px solid #dbe5f3; padding:20px; border-radius:14px; margin:16px 0; color:#152844; }
header,nav,.entry,.confirm { display:flex; gap:10px; align-items:center; }
header { justify-content:space-between; }
h3,p { margin:0; }
.verify p, small { color:#506587; font-size:13px; line-height:1.65; }
.verify p { margin-top:10px; }
nav { flex-wrap:wrap; margin:12px 0; gap:4px; }
nav [aria-pressed=true] { background:#e9f1ff; color:#1754d1; }
.entry { border-top:1px solid #e1e9f5; padding:14px 0; font-size:14px; }
.entry div { flex:1; min-width:0; overflow-wrap:anywhere; }
.entry small { display:block; margin-top:4px; }
.entry .group-count { color:var(--accent); font-weight:600; }
.report-pair { border:1px solid var(--line-strong); border-radius:10px; overflow:hidden; }
.report-pair details { background:var(--surface-1); }
.report-pair summary { min-height:24px; }
.entry span { border-radius:6px; padding:4px 8px; font-size:13px; background:#fff4dd; color:#85530b; }
.entry .published,.verify .notice { color:#077249; background:#ecfaf2; }
.verify .notice { padding:10px; border-radius:8px; }
.review { display:grid; gap:9px; color:#172740; font-size:14px; line-height:1.55; overflow-wrap:anywhere; }
.fact,details { padding:10px 12px; border-radius:8px; background:#f3f6fb; }
.fact { display:grid; grid-template-columns:74px 1fr; gap:8px; }
.fact span,details p { white-space:pre-wrap; max-height:155px; overflow:auto; }
details { background:#ebf3ff; }
details p { margin:8px 0 0; }
summary { cursor:pointer; font-weight:600; color:#184989; }
summary svg { vertical-align:middle; margin-right:5px; }
label { font-weight:600; }
label small,.confirm { font-weight:400; }
textarea { display:block; margin-top:5px; width:100%; box-sizing:border-box; border:1px solid #bccbe1; padding:9px; resize:vertical; border-radius:8px; font:inherit; font-weight:400; color:inherit; background:white; }
.confirm input { width:18px; height:18px; flex-shrink:0; accent-color:#2159ee; }
[role=alert],.warning { color:#9d3418; font-size:14px; }
[role=alert] { flex:1 0 100%; }
:global(.ui-dialog[data-layout=review-answer] .ui-dialog__panel) { max-width:680px; padding:22px; }
:global(.ui-dialog[data-layout=review-answer] .ui-dialog__foot) { flex-wrap:wrap; }
@media(max-width:620px) {
  .verify { padding:13px; }
  .entry { flex-wrap:wrap; justify-content:space-between; }
  .entry div { flex-basis:100%; }
  .fact { grid-template-columns:1fr; gap:2px; }
  .review textarea { font-size:16px; }
  :global(.ui-dialog[data-layout=review-answer]) { padding:0; }
  :global(.ui-dialog[data-layout=review-answer] .ui-dialog__panel) { height:100dvh; border-radius:0; padding:16px 14px max(14px,env(safe-area-inset-bottom)); }
  :global(.ui-dialog[data-layout=review-answer] .ui-dialog__foot .ui-button) { flex:1; }
}
</style>
