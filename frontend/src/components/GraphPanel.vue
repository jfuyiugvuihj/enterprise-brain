<script setup>
import { useWorkspaceAccess } from '../composables/useWorkspaceAccess'
const access = useWorkspaceAccess()
import { computed, nextTick, onMounted, ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { api } from '../lib/api'
import { errorDetail, isPermissionDenied } from '../lib/http'
import { UiButton, UiEmptyState, UiErrorState } from './ui'
import UiSearchSuggestions from './ui/UiSearchSuggestions.vue'
import { sortSuggestions } from '../composables/useSearchSuggestions'
import { usePageReturn } from '../composables/usePageReturn'

// 表单不再预填示例关系：写死的「差旅费 / 属于 / 费用科目 / 差旅费报销制度.pdf」
// 会和真数据混在同一屏里，老板分不出哪条是库里来的。
function emptyForm() {
  return { source_entity: '', relation: '', target: '', source: '' }
}

const form = ref(emptyForm())
const sources = ref([])
const sourceStatus = ref('')
const sourceField = ref(null)
let sourceRequest = 0
async function loadSources() {
  const current = ++sourceRequest
  sources.value = []
  sourceStatus.value = '正在查找可用文档…'
  try {
    const { data } = await api.get('/documents/catalog')
    if (current !== sourceRequest) return
    sources.value = data.documents.map(row => typeof row === 'string' ? row : row.filename).filter(Boolean)
    sourceStatus.value = ''
  } catch {
    if (current === sourceRequest) sourceStatus.value = '暂时查不到文档，可填写完整文件名或重新点此处。'
  }
}
usePageReturn(() => {
  if (sourceField.value?.contains(document.activeElement)) loadSources()
  else {
    sourceRequest++
    sources.value = []
  }
})
const sourceChoices = computed(() => {
  const q = form.value.source.trim().toLowerCase()
  return q ? sortSuggestions(sources.value.filter(name => name.toLowerCase().includes(q))
    .map(label => ({ label, category: '文档' })), q) : []
})
const router = useRouter()
const justSaved = ref('')
const reviewPanel = ref(null)
const search = ref('')
const selectedRelation = ref('')
function filterRelations(value, id = '') {
  selectedRelation.value = id
  search.value = value
}
const relationLabel = row => [row.source_entity, row.relation, row.target].join(' → ')
const visibleRelations = computed(() => {
  if (selectedRelation.value) return relations.value.filter(row => row.relation_id === selectedRelation.value)
  const q = search.value.trim().toLowerCase()
  if (!q) return relations.value
  return relations.value.filter(row => [relationLabel(row), row.source, row.relation_id]
    .some(field => String(field || '').toLowerCase().includes(q)))
})
const choices = computed(() => !search.value.trim() || loading.value ? [] :
  sortSuggestions(visibleRelations.value.map(row => ({
    label: relationLabel(row), id: row.relation_id, detail: row.source,
    category: relationStatuses[row.status] || reviewStatuses[row.verification_state] || '待复核',
  })), search.value))
function returnToExplorer() {
  const back = router?.options?.history?.state?.back
  if (back && router.resolve(back).name === 'project-graph') router.back()
  else router.push({ name: 'project-graph' })
}
const relations = ref([])
const loading = ref(false)
const saving = ref(false)
const error = ref('')
const loadError = ref('')
// 无权限与「服务坏了 / 空列表」是三种不同的脸（R1c）：判据只认稳定码 permission_denied。
const loadDenied = ref(false)
const saveDenied = ref(false)
const reviewId = ref('')
const reviewInput = ref(null)
const review = ref(null)
const reviewDocument = ref('')
const reviewSection = ref('')
const reviewNote = ref('')
const reviewBusy = ref(false)
const reviewError = ref('')
const definition = ref(newDefinition())
const definitionNotice = ref('')

function newDefinition() {
  return { metric_id: '', metric_name: '', definition_version: '', formula: '',
    unit: '', dataset: '', period_type: 'day', sharing: 'personal', filterField: '', filterValue: '', examples: '' }
}

const relationStatuses = {
  candidate: '待复核', confirmed: '已确认', promoted: '规则已发布', rejected: '已驳回', disabled: '已停用',
}

const definitionErrors = {
  shared_metric_admin_required: '请由系统管理员发布或停用共享计算规则。',
  relation_requires_versioned_source: '请先使用已登记的文件复核这条关系。',
  relation_definition_already_published: '该关系已发布计算规则。如需发布新版，请重新提交关系并复核。',
  relation_definition_disabled: '该关系已停用。新版本需要重新登记并复核。',
  relation_not_verified: '请先由另一位同事核实来源。',
  unsupported_metric_formula: '请使用求和、均值、计数或两列求和相除，并核对单位。',
  metric_definition_conflict: '同一指标和版本已使用。请核对版本后再发布。',
}

const reviewStatuses = {
  unverified: '待复核',
  verified: '已核实',
  rejected: '已驳回',
}

function verificationPath(relationId) {
  return `/knowledge-graph/relations/${encodeURIComponent(relationId)}/verification`
}

function clearReview() {
  review.value = null
  reviewError.value = ''
  reviewDocument.value = ''
  reviewSection.value = ''
  reviewNote.value = ''
  definition.value = newDefinition()
  definitionNotice.value = ''
}

function candidateLocation(data) {
  const labels = { page: '页', line: '行', paragraph: '段' }
  const [unit, value] = Object.entries(data.source_locator || {})[0] || []
  return labels[unit] && value ? '第 ' + value + ' ' + labels[unit] : ''
}

function showReview(data) {
  review.value = data
  reviewDocument.value = data.source_document_version ? data.source_entity : data.verified_document
  reviewSection.value = data.source_document_version ? candidateLocation(data) : data.verified_section
  reviewNote.value = data.verification_note
}

function rememberReview() {
  if (review.value?.relation_id) {
    window.history.replaceState({ ...window.history.state, reviewRelation: review.value.relation_id }, '')
  }
}

async function openReview() {
  if (!reviewId.value.trim() || reviewBusy.value) return
  clearReview()
  reviewBusy.value = true
  try {
    const { data } = await api.get(verificationPath(reviewId.value.trim()))
    showReview(data)
  } catch (err) {
    reviewError.value = errorDetail(err, '无法打开这条关系')
  } finally {
    reviewBusy.value = false
    await nextTick()
    reviewPanel.value?.focus({ preventScroll: true })
    reviewPanel.value?.scrollIntoView({ block: 'start' })
  }
}

function reviewListedRelation(relationId) {
  reviewId.value = relationId
  reviewInput.value?.focus()
  return openReview()
}

async function changeDefinition(retire = false) {
  if (!review.value || reviewBusy.value) return
  const { filterField, filterValue, examples, ...fields } = definition.value
  const exampleQuestions = examples.split(/\r?\n/).map(question => question.trim()).filter(Boolean)
  if (!retire && exampleQuestions.length > 12) {
    reviewError.value = '最多填写 12 条示例问法。'
    return
  }
  if (!retire && Boolean(filterField.trim()) !== Boolean(filterValue.trim())) {
    reviewError.value = '等值条件需要同时填写列名和值。'
    return
  }
  reviewBusy.value = true
  reviewError.value = ''
  definitionNotice.value = ''
  try {
    const path = `/knowledge-graph/relations/${encodeURIComponent(review.value.relation_id)}/definition`
    const filters = filterField.trim() ? { [filterField.trim()]: filterValue.trim() } : {}
    const { data } = await api.post(retire ? path + '/retire' : path,
      retire ? undefined : { ...fields, filters, example_questions: exampleQuestions })
    showReview(data)
    definitionNotice.value = retire ? '计算规则已停用。'
      : fields.sharing === 'authorized' ? '共享计算规则已发布。' : '计算规则已发布。'
    await loadRelations()
  } catch (err) {
    reviewError.value = definitionErrors[err?.response?.data?.detail] || errorDetail(err, '计算规则操作未完成')
  } finally {
    reviewBusy.value = false
  }
}

async function saveReview(outcome) {
  if (!review.value || reviewBusy.value) return
  reviewBusy.value = true
  reviewError.value = ''
  try {
    const { data } = await api.post(verificationPath(review.value.relation_id), {
      outcome,
      document: reviewDocument.value,
      section: reviewSection.value,
      note: reviewNote.value,
    })
    showReview(data)
    await loadRelations()
  } catch (err) {
    reviewError.value = errorDetail(err, '复核结果保存失败')
  } finally {
    reviewBusy.value = false
  }
}

// 关系列表的唯一来源是 GET /api/v1/knowledge-graph/relations；后端按 Principal
// 收窄部门与密级（app/api/v1/intelligence.py:133）。取不到就摆失败态，
// 绝不回落到任何常量——失败态与空态必须是两件事。
async function loadRelations() {
  loading.value = true
  loadError.value = ''
  loadDenied.value = false
  try {
    const response = await api.get('/knowledge-graph/relations')
    const list = response.data?.relations
    if (!Array.isArray(list)) {
      loadError.value = '关系列表返回的数据结构不对，未能加载。'
      relations.value = []
      return
    }
    relations.value = list
  } catch (err) {
    // 失败就是失败，绝不在这里回落到任何常量（V7-1 的不变量）。
    loadDenied.value = isPermissionDenied(err)
    loadError.value = loadDenied.value
      ? '当前账号没有查看知识图谱的权限，请联系管理员开通。'
      : errorDetail(err, '关系列表加载失败')
    relations.value = []
  } finally {
    loading.value = false
  }
}

async function saveRelation() {
  if (saving.value) return
  justSaved.value = ''
  saving.value = true
  error.value = ''
  saveDenied.value = false
  try {
    const { data } = await api.post('/knowledge-graph/relations', form.value)
    justSaved.value = data?.relation_id || ''
    filterRelations('')
    form.value = emptyForm()
    await loadRelations()
  } catch (err) {
    saveDenied.value = isPermissionDenied(err)
    error.value = saveDenied.value
      ? '当前账号没有登记关系的权限，请联系管理员开通。'
      : errorDetail(err, '关系保存失败')
  } finally {
    saving.value = false
  }
}

onMounted(async () => {
  await loadRelations()
  const remembered = router?.options?.history?.state?.reviewRelation
  if (access.value.canReviewRelations && typeof remembered === 'string' && /^[a-zA-Z0-9_-]+$/.test(remembered)) {
    reviewId.value = remembered
    await openReview()
  }
})
</script>

<template>
  <div class="panel-shell" data-testid="graph-panel">
    <header class="relation-header">
      <div>
        <h3>资料关系维护</h3>
        <p>登记两份资料之间的联系。由有权限的同事核对原文后，再用于分析。</p>
      </div>
      <UiButton variant="secondary" label="返回关系探索" @click="returnToExplorer" />
    </header>

    <div class="panel-grid">
      <section v-if="access.canUpload" class="panel-card add-relation">
        <div class="section-head"><h4>新增关系</h4></div>
        <div class="form-grid">
          <label><span>起点名称</span><input v-model="form.source_entity" placeholder="如 项目验收指引" /></label>
          <label><span>关系</span><input v-model="form.relation" placeholder="如 引用、适用于" /></label>
          <label><span>关联名称</span><input v-model="form.target" placeholder="如 验收记录表" /></label>
          <div ref="sourceField" class="source-field">
            <span>来源文档</span>
            <UiSearchSuggestions v-model="form.source" label="来源文档" placeholder="输入文件名的一部分"
              :items="sourceChoices" :status="sourceStatus" @open="loadSources"
              @select="form.source = $event.label" />
          </div>
        </div>
        <p v-if="justSaved" class="saved-note" role="status">关系已保存。可从列表展开编号交给同事复核。</p>
        <div class="actions">
          <UiButton class="primary-btn" variant="primary" :loading="saving" :label="saving ? '保存中' : '保存关系'" data-testid="save-relation" @click="saveRelation" />
        </div>
        <!-- 写路径的失败也只经 UiErrorState 出口：这个面板不再留第二套错误呈现。 -->
        <UiErrorState
          v-if="error"
          :title="saveDenied ? '没有权限登记关系' : '这条关系没能保存'"
          :description="error"
          :retryable="!saveDenied"
          retry-text="再试一次"
          :busy="saving"
          dense
          @retry="saveRelation"
        />
      </section>

      <section class="panel-card relation-catalog">
        <div class="section-head">
          <h4>关系列表</h4>
          <UiButton class="ghost-btn" type="button" variant="ghost" :loading="loading" :label="loading ? '加载中' : '刷新'" data-testid="reload-relations" @click="loadRelations" />
        </div>
        <UiSearchSuggestions v-if="relations.length" class="search-relations" :model-value="search"
          placeholder="搜索名称、来源文档或关系编号" label="查找资料关系"
          :items="choices" :status="loading ? '正在更新关系列表…' : ''"
          @update:model-value="filterRelations($event)" @select="filterRelations($event.label, $event.id)" />
        <UiErrorState
          v-if="loadError"
          :title="loadDenied ? '没有权限查看关系列表' : '关系列表没加载出来'"
          :description="loadError"
          :retryable="!loadDenied"
          retry-text="重新加载"
          :busy="loading"
          @retry="loadRelations"
        />
        <UiEmptyState
          v-else-if="!relations.length"
          title="知识库里还没有已登记的关系"
          :description="access.canUpload ? '可以在「新增关系」里登记一条。' : '登记后的关系会显示在这里。'"
        />
        <UiEmptyState v-else-if="!visibleRelations.length" title="没有匹配的资料关系" description="请换个名称，或清空搜索查看全部。" />
        <div v-else class="relation-list">
          <article v-for="item in visibleRelations" :key="item.relation_id" class="relation-item">
            <div class="relation-main">
              <strong>{{ item.source_entity }}</strong>
              <span>{{ item.relation }}</span>
              <strong>{{ item.target }}</strong>
            </div>
            <div class="relation-meta">
              <span>依据 · {{ item.source }}</span>
              <span :class="['state', item.status]">{{ relationStatuses[item.status] || reviewStatuses[item.verification_state] || '待复核' }}</span>
            </div>
            <div class="relation-meta">
              <details class="relation-id">
                <summary>查看关系编号</summary>
                <code>{{ item.relation_id }}</code>
              </details>
              <UiButton v-if="access.canReviewRelations" variant="ghost" size="sm" label="复核" :disabled="reviewBusy" @click="reviewListedRelation(item.relation_id)" />
            </div>
          </article>
        </div>
      </section>

      <section v-if="access.canReviewRelations" ref="reviewPanel" tabindex="-1" class="panel-card review-panel">
        <div class="section-head"><h4>人工复核</h4></div>
        <form class="form-grid" @submit.prevent="openReview">
          <label>
            <span>关系编号</span>
            <input ref="reviewInput" v-model="reviewId" :disabled="reviewBusy" required @input="clearReview" />
          </label>
          <UiButton type="submit" variant="secondary" label="打开关系" :loading="reviewBusy" />
        </form>
        <UiErrorState v-if="reviewError" title="复核操作失败" :description="reviewError" dense />
        <div v-if="review" class="review-record">
          <p>{{ review.source_entity }} · {{ review.relation }} · {{ review.target }}</p>
          <p>来源 {{ review.source }}</p>
          <blockquote v-if="review.source_quote">{{ review.source_quote }}</blockquote>
          <RouterLink
            v-if="review.source_document_version && !review.verified_document_version"
            @click="rememberReview"
            :to="{ name: 'docs', query: { document: review.source_entity, version: String(review.source_document_version), page: review.source_locator?.page, section: candidateLocation(review) } }"
          >查看候选关系原文</RouterLink>
          <p role="status">{{ relationStatuses[review.status] || reviewStatuses[review.verification_state] }}</p>
          <RouterLink
            v-if="review.verified_document_version"
            @click="rememberReview"
            :to="{ name: 'docs', query: { document: review.verified_document, version: String(review.verified_document_version), page: review.source_locator?.page, section: review.verified_section } }"
          >查看核实原文 · 版本 {{ review.verified_document_version }} · {{ review.verified_section }}</RouterLink>
          <p v-if="definitionNotice" role="status">{{ definitionNotice }}</p>
          <div v-if="!review.promoted_definition_id" class="form-grid">
            <label><span>核实文档</span><input v-model="reviewDocument" :disabled="reviewBusy" :readonly="Boolean(review.source_document_version)" /></label>
            <label><span>文档章节或页码</span><input v-model="reviewSection" :disabled="reviewBusy" :readonly="Boolean(review.source_document_version)" /></label>
            <label><span>复核备注</span><textarea v-model="reviewNote" :disabled="reviewBusy" /></label>
          </div>
          <div class="actions">
            <UiButton v-if="!review.promoted_definition_id" variant="primary" label="核实" :disabled="reviewBusy || !reviewDocument.trim() || !reviewSection.trim()" @click="saveReview('verified')" />
            <UiButton v-if="!review.promoted_definition_id" variant="secondary" label="驳回" :disabled="reviewBusy" @click="saveReview('rejected')" />
          </div>
          <form
            v-if="!review.source_document_version && review.verification_state === 'verified' && review.verified_document_version && !review.promoted_definition_id"
            class="form-grid"
            data-testid="graph-publish-definition"
            @submit.prevent="changeDefinition()"
          >
            <h5>发布计算规则</h5>
            <label><span>指标编号</span><input v-model.trim="definition.metric_id" required maxlength="100" /></label>
            <label><span>指标名称</span><input v-model.trim="definition.metric_name" maxlength="200" /></label>
            <label><span>规则版本</span><input v-model.trim="definition.definition_version" required maxlength="100" /></label>
            <label><span>公式</span><input v-model.trim="definition.formula" placeholder="SUM(金额)" required maxlength="500" /></label>
            <label><span>单位</span><input v-model.trim="definition.unit" required maxlength="30" /></label>
            <label><span>数据文件名</span><input v-model.trim="definition.dataset" required maxlength="250" /></label>
            <label>
              <span>周期</span>
              <select v-model="definition.period_type">
                <option value="day">日</option>
                <option value="month">月</option>
                <option value="quarter">季</option>
                <option value="year">年</option>
                <option value="event">事件</option>
              </select>
            </label>
            <label><span>筛选列名（可选）</span><input v-model.trim="definition.filterField" /></label>
            <label><span>筛选列值（可选）</span><input v-model.trim="definition.filterValue" /></label>
            <label class="metric-sharing-field">
              <span>共享范围</span>
              <select v-model="definition.sharing">
                <option value="personal">仅关系所属账号</option>
                <option v-if="access.admin" value="authorized">有权访问关联资料的员工</option>
              </select>
            </label>
            <div class="metric-example-field">
              <label for="metric-example-questions">已核对的示例问法（可选）</label>
              <textarea id="metric-example-questions" v-model="definition.examples" rows="3" maxlength="1932"
                placeholder="{月份}已支付的报销总额是多少？" aria-describedby="metric-example-help" />
              <small id="metric-example-help">每行一条，用 {月份} 表示提问时填写的年月。每条问法都应对应上面的公式和条件。</small>
            </div>
            <UiButton type="submit" label="发布计算规则" :loading="reviewBusy" />
          </form>
          <UiButton v-if="review.status === 'promoted'" variant="secondary" label="停用计算规则" :disabled="reviewBusy" @click="changeDefinition(true)" />

        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.relation-header {
  display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 12px;
  padding: 6px 0 16px;
}
.relation-header h3 { margin: 0 0 6px; font-size: 20px; color: var(--text); }
.relation-header p, .saved-note { margin: 0; color: var(--muted); font-size: 14px; line-height: 1.65; }
.saved-note { margin-top: 12px; color: var(--primary); }
.panel-grid {
  display: grid;
  grid-template-columns: minmax(0, 2fr) minmax(0, 3fr);
  align-items: start;
  gap: 16px;
}
.panel-grid > * { min-width: 0; }
.relation-catalog { grid-column: 2; grid-row: 1 / span 2; }
.review-panel { scroll-margin-block: 20px 96px; }
.review-panel:focus { outline: 2px solid var(--border-1); outline-offset: 2px; }
.review-record, blockquote { overflow-wrap: anywhere; }
blockquote { margin: 12px 0; padding: 12px; background: var(--surface-2); border-radius: 8px; }
.review-record a { color: var(--accent); }
.search-relations { width: 100%; margin-bottom: 12px; }
.panel-grid input, .panel-grid select, .panel-grid textarea { width: 100%; min-width: 0; font: inherit; }

.form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}

label, .source-field {
  display: grid;
  min-width: 0;
  gap: 6px;
  color: var(--text);
  font-size: 14px;
}

.actions {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: 16px;
}

.relation-list {
  display: grid;
  gap: 10px;
  max-height: min(72vh, 810px);
  overflow: auto;
}

.relation-item {
  padding: 14px;
  border: 1px solid var(--border-1, #dce5ef);
  border-radius: 12px;
  min-width: 0;
}

.relation-main,
.relation-meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  overflow-wrap: anywhere;
  gap: 10px;
}

.metric-sharing-field { grid-column: 1 / -1; }

.metric-example-field {
  grid-column: 1 / -1;
  display: grid;
  min-width: 0;
  gap: 6px;
  color: var(--muted);
}

.review-record {
  margin-top: 16px;
}

.relation-id {
  min-width: 0;
  overflow-wrap: anywhere;
}
.relation-id summary { cursor: pointer; color: var(--accent); }
.relation-id code { display: block; margin-top: 8px; user-select: all; }

.relation-main {
  color: var(--text);
  font-size: 14px;
  line-height: 1.6;
}

.relation-main span {
  color: var(--accent);
  background: var(--surface-2);
  padding: 2px 6px;
  border-radius: 6px;
}

.relation-meta {
  justify-content: space-between;
  margin-top: 8px;
  color: var(--muted);
  line-height: 1.55;
  font-size: 13px;
}
.state { border-radius: 8px; padding: 3px 8px; background: var(--surface-2); }
.state.confirmed, .state.promoted { color: #117855; background: #eaf8f0; }
.state.candidate { color: #865606; background: #fff6dd; }
.state.rejected { color: #a03630; background: #fff2ef; }
.review-panel .form-grid { align-items: end; }
.review-panel .form-grid label:has(textarea), .review-panel .form-grid h5 { grid-column: 1/-1; }

@media (max-width: 1050px) {
  .panel-grid,
  .form-grid {
    grid-template-columns: minmax(0, 1fr);
  }
  .relation-catalog { grid-row: auto; grid-column: auto; }
  .relation-list { max-height: 54vh; }
  .relation-main { gap: 5px; }
  .relation-main strong { width: 100%; }
}
</style>
