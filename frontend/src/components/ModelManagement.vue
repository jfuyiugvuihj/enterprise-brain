<script setup>
import { computed, nextTick, onActivated, ref, watch } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'
import { ArrowLeft, Box, FilePlus2, Search } from 'lucide-vue-next'
import { http } from '../lib/http'
import ModelImport from './ModelImport.vue'
import { UiButton } from './ui'

defineEmits(['goto'])
const roles = { default: '默认模型', fast: '日常问答', deep: '深入分析' }
const catalog = ref(null), edit = ref(null), pending = ref(false), saving = ref(false)
const importing = ref(false), importButton = ref(null), field = ref(null)
const search = ref(''), filter = ref('all'), page = ref(1), pageSize = 6
const error = ref(''), notice = ref(''), reload = ref(false), saved = ref(false)
const feedback = ref(null), readError = ref('')
const dirty = computed(() => edit.value && JSON.stringify(edit.value) !== JSON.stringify(catalog.value.policy))
const filtered = computed(() => (catalog.value?.models || []).filter(({ name }) =>
  name.toLowerCase().includes(search.value.trim().toLowerCase()) &&
  (filter.value === 'all' || edit.value.enabled.includes(name) === (filter.value === 'on'))))
const pages = computed(() => Math.max(1, Math.ceil(filtered.value.length / pageSize)))
const rows = computed(() => filtered.value.slice((page.value - 1) * pageSize, page.value * pageSize))
watch([search, filter], () => { page.value = 1 })
watch(pages, n => { page.value = Math.min(page.value, n) })
watch(edit, () => {
  if (!reload.value) error.value = ''
  if (dirty.value) saved.value = false
}, { deep: true })

function purpose(name) {
  return Object.keys(roles).filter(key => edit.value[key] === name).map(key => roles[key]).join(' · ') || '可手动选择'
}
const problem = computed(() => {
  const policy = edit.value
  if (!policy) return ''
  if (!Number.isInteger(policy.max_gb) || policy.max_gb < 1 || policy.max_gb > 512) return '大小上限请输入 1 到 512 的整数。'
  const large = catalog.value.models.find(row => policy.enabled.includes(row.name) && row.size_bytes > policy.max_gb * 1e9)
  if (large) return large.name + ' 超过上限，请取消勾选或提高上限。'
  if (!policy.enabled.length) return '请至少启用一个模型。'
  if (Object.keys(roles).some(key => !policy.enabled.includes(policy[key]))) return '请为每种用途选择已启用的模型。'
  return ''
})
function reset() {
  const policy = catalog.value.policy
  edit.value = { ...policy, enabled: [...policy.enabled] }
  saved.value = false
  error.value = notice.value = ''
  reload.value = false
}
async function load() {
  if (pending.value || saving.value) return
  pending.value = true
  readError.value = ''
  try {
    const { data } = await http.get('/models')
    catalog.value = data.admin ? data : null
    if (!data.admin) {
      edit.value = null
      readError.value = '仅管理员可以管理模型。'
      return
    }
    reset()
  } catch {
    readError.value = '暂时无法读取本地模型，请检查服务后重试。'
  } finally { pending.value = false }
}
onActivated(() => { if (!dirty.value) load() })
onBeforeRouteLeave(() => !importing.value && !saving.value)
async function save() {
  if (saving.value || problem.value || reload.value || !dirty.value) return
  saving.value = true
  error.value = notice.value = ''
  try {
    catalog.value = (await http.put('/models', edit.value)).data
    reset()
    saved.value = true
  } catch (e) {
    const detail = e.response?.data?.detail
    reload.value = e.response?.status !== 400
    error.value = typeof detail === 'string' && /[一-龥]/.test(detail) ? detail : '保存结果未确认，请重新读取设置。'
  } finally {
    saving.value = false
    await nextTick()
    feedback.value?.scrollIntoView({ block: 'nearest' })
  }
}
function returnFromImport(result) {
  importing.value = false
  nextTick(() => (result ? field : importButton).value?.focus())
  if (!result) return
  saved.value = false
  const { name, size_bytes, policy, previous_revision } = result
  if (previous_revision === edit.value.revision && !edit.value.revision && policy?.revision) {
    edit.value.revision = policy.revision
    catalog.value.policy = policy
  }
  catalog.value.models.unshift({ name, size_bytes })
  search.value = error.value = ''
  filter.value = 'all'
  page.value = 1
  notice.value = result.sha256 ? name + ' 已导入，勾选并保存设置后员工才能使用。' :
    '已找到同名模型 ' + name + '，请确认来源后再启用。'
}
</script>

<template>
  <section class="models" aria-labelledby="models-title">
    <header>
      <div class="heading">
        <h1 id="models-title">模型管理</h1>
        <p>管理本机对话模型，保存后对全员生效。</p>
      </div>
      <UiButton variant="ghost" :disabled="saving" @click="$emit('goto', 'chat')">
        <template #icon><ArrowLeft :size="16" /></template>返回智能助手
      </UiButton>
      <UiButton v-if="catalog && !readError" ref="importButton" variant="primary" :disabled="pending || saving || reload" @click="importing = true">
        <template #icon><FilePlus2 :size="17" /></template>导入模型文件
      </UiButton>
    </header>
    <p v-if="pending" class="card" role="status">正在读取本地模型…</p>
    <div v-else-if="readError" class="card issue read-error" role="alert">
      <span>{{ readError }}</span><UiButton @click="load">重新读取</UiButton>
    </div>
    <div v-else-if="catalog" class="columns">
      <section class="card inventory">
        <div class="tools">
          <h2>本机模型 <small>已启用 {{ edit.enabled.length }} / {{ catalog.models.length }}</small></h2>
          <label class="search">
            <Search :size="16" aria-hidden="true" />
            <input ref="field" type="search" v-model="search" placeholder="搜索模型名称" aria-label="搜索模型" />
          </label>
          <select v-model="filter" aria-label="筛选启用状态">
            <option value="all">全部状态</option><option value="on">已启用</option><option value="off">未启用</option>
          </select>
        </div>
        <p v-if="notice" role="status" class="notice">{{ notice }}</p>
        <label v-for="row in rows" :key="row.name" class="model">
          <input type="checkbox" v-model="edit.enabled" :value="row.name" :aria-label="'启用 ' + row.name" :disabled="saving || reload" />
          <Box :size="19" aria-hidden="true" />
          <span>{{ row.name }}<small>{{ edit.enabled.includes(row.name) ? purpose(row.name) : '未启用' }}</small></span>
          <small>{{ (row.size_bytes / 1e9).toFixed(2) }} GB</small>
        </label>
        <p v-if="!rows.length" class="empty" role="status">{{ catalog.models.length ? '没有匹配的模型，请更换搜索词或筛选条件。' : '暂无对话模型，请导入本地 GGUF 文件。' }}</p>
        <footer v-if="pages > 1">
          <UiButton size="sm" :disabled="page === 1" @click="page--">上一页</UiButton>
          <span>{{ page }} / {{ pages }}</span>
          <UiButton size="sm" :disabled="page === pages" @click="page++">下一页</UiButton>
        </footer>
      </section>
      <section class="card settings">
        <h2>模型设置 <small v-if="dirty">有未保存更改</small></h2>
        <label v-for="(title, key) in roles" :key="key">{{ title }}
          <select v-model="edit[key]" :aria-label="title" :disabled="saving || reload">
            <option disabled value="">请选择</option>
            <option v-for="name in edit.enabled" :key="name" :value="name">{{ name }}</option>
          </select>
        </label>
        <label>单模型上限
          <span class="limit"><input v-model.number="edit.max_gb" aria-label="单模型上限" type="number" min="1" max="512" :disabled="saving || reload" /> GB</span>
        </label>
        <p>按模型文件大小限制启用范围。实际显存占用还受上下文长度影响。</p>
        <div ref="feedback" class="actions">
          <p v-if="error || problem" role="alert" class="issue">{{ error || problem }}</p>
          <p v-else-if="saved" role="status" class="notice">设置已保存，将用于后续提问。</p>
          <footer>
            <UiButton v-if="reload" variant="primary" @click="load">重新读取</UiButton>
            <template v-else>
              <UiButton :disabled="saving || !dirty" @click="reset">撤销更改</UiButton>
              <UiButton variant="primary" :loading="saving" :disabled="!!problem || !dirty" @click="save">保存设置</UiButton>
            </template>
          </footer>
        </div>
      </section>
    </div>
    <ModelImport v-if="importing" :catalog="catalog" @back="returnFromImport" />
  </section>
</template>

<style scoped>
.models { max-width: 1320px; margin: auto; color: var(--text-1); font-size: 14px; overflow-wrap: anywhere; }
header, .tools, footer, .limit, .model { display: flex; align-items: center; gap: 12px; }
header, .tools { flex-wrap: wrap; }
header { margin-bottom: 22px; }
.heading, .tools h2 { margin-right: auto; }
h1, h2, p { margin: 0; }
h1 { font-size: 24px; margin-bottom: 6px; }
h2 { font-size: 17px; }
p, small, footer { font-size: 13px; line-height: 1.6; font-weight: 400; color: var(--text-2); }
h2 small { margin-left: 6px; }
.columns { display: grid; grid-template-columns: minmax(0, 1fr) minmax(290px, 31%); gap: 18px; align-items: start; }
.card { min-width: 0; background: var(--surface-1); border: 1px solid var(--line); border-radius: 14px; padding: 20px; }
.tools { margin-bottom: 16px; }
input:not([type=checkbox]), select { min-width: 0; max-width: 100%; border: 1px solid var(--line-strong); color: var(--text-1); background: var(--surface-1); border-radius: 8px; height: 40px; font: inherit; padding: 0 10px; }
.search { position: relative; flex: 1 1 150px; max-width: 230px; }
.search svg { position: absolute; left: 10px; top: 12px; color: var(--text-2); }
.search input[type=search] { width: 100%; padding-left: 32px; }
.model { min-height: 70px; padding: 8px 4px; border-top: 1px solid var(--line); cursor: pointer; }
.model:hover { background: var(--bg-panel-2); }
.model input { width: 18px; height: 18px; margin: 0; accent-color: var(--accent); }
.model svg { color: var(--accent); }
.model span { flex: 1; min-width: 0; font-weight: 600; }
.model small { display: block; margin-top: 2px; }
.model span small { text-wrap: balance; }
.empty { padding: 36px 0; text-align: center; }
.settings, .settings label { display: grid; grid-template-columns: minmax(0, 1fr); gap: 16px; }
.settings label { gap: 6px; font-weight: 500; }
.limit input { flex: 1; }
.issue { color: var(--red); }
.read-error { display: flex; align-items: center; flex-wrap: wrap; gap: 12px; }
.actions { scroll-margin-block: 14px; }
.actions .issue { margin-bottom: 10px; }
.notice { color: var(--green); padding: 10px 0; }
footer { padding-top: 16px; border-top: 1px solid var(--line); justify-content: flex-end; }
@media (max-width: 1080px) {
  .tools h2 { width: 100%; }
  .search { max-width: none; }
}
@media (max-width: 960px) {
  .columns { grid-template-columns: minmax(0, 1fr); }
  .heading { width: 100%; }
  .card { padding: 14px; }
  header, .tools, .model, footer { gap: 8px; }
  header { justify-content: space-between; margin-bottom: 14px; }
  .model svg { display: none; }
  .models .ui-button { min-height: 44px; padding-inline: 9px; }
  .search { flex-basis: 120px; }
  .settings footer { justify-content: space-between; }
}
</style>
