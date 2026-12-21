<script setup>
import { computed, nextTick, ref } from 'vue'
import { ChevronDown, FilePlus2, Settings2 } from 'lucide-vue-next'
import { http } from '../lib/http'
import ModelImport from './ModelImport.vue'
import { UiButton, UiDialog } from './ui'

const props = defineProps({ modelValue: String, disabled: Boolean })
const emit = defineEmits(['update:modelValue', 'change'])
const open = ref(false), editing = ref(false), pending = ref(false), saving = ref(false)
const catalog = ref(null), edit = ref(null), search = ref(''), draft = ref(''), field = ref(null)
const error = ref(''), notice = ref(''), reload = ref(false), limit = ref(6)
const importing = ref(false), importButton = ref(null)
function returnFromImport(result) {
  importing.value = false
  // UiDialog initially focuses its close control when the parent reopens.
  nextTick(() => nextTick(() => (result ? field : importButton).value?.focus()))
  if (!result) {
    return
  }
  const { name, size_bytes, policy, previous_revision } = result
  if (previous_revision === edit.value.revision && !edit.value.revision && policy?.revision) {
    // The first import can freeze an implicit default. Keep unsaved edits.
    edit.value.revision = policy.revision
    catalog.value.policy = policy
  }
  catalog.value.models.unshift({ name, size_bytes })
  search.value = error.value = ''
  notice.value = result.sha256 ? name + ' 已导入，勾选并保存设置后员工才能使用。' :
    '已找到同名模型 ' + name + '，请确认来源后再启用。'
}
const roles = { default: '默认模型', fast: '日常问答', deep: '深入分析' }
const label = computed(() => props.modelValue === 'auto' ? '智能选择' : props.modelValue || '默认模型')
const valid = computed(() => {
  const policy = catalog.value?.policy
  if (!policy) return false
  if (!draft.value) return Boolean(policy.default)
  if (draft.value === 'auto') return Boolean(policy.fast && policy.deep)
  return policy.enabled.includes(draft.value)
})
const filtered = computed(() => (catalog.value?.models || []).filter(row =>
  (editing.value || catalog.value.policy.enabled.includes(row.name)) &&
  row.name.toLowerCase().includes(search.value.trim().toLowerCase())))
const problem = computed(() => {
  const policy = edit.value
  if (!editing.value || !policy) return ''
  if (!Number.isInteger(policy.max_gb) || policy.max_gb < 1 || policy.max_gb > 512) return '大小上限请输入 1 到 512 的整数。'
  const large = catalog.value.models.find(row => policy.enabled.includes(row.name) && row.size_bytes > policy.max_gb * 1e9)
  if (large) return large.name + ' 超过上限，请取消勾选或提高上限。'
  if (!policy.enabled.length) return '请至少启用一个模型。'
  if (Object.keys(roles).some(key => !policy.enabled.includes(policy[key]))) return '请为每种用途选择已启用的模型。'
  return ''
})
function purpose(name) {
  return Object.keys(roles).filter(key => catalog.value.policy[key] === name).map(key => roles[key]).join(' · ')
}
function resetView(manage = false) {
  editing.value = manage
  search.value = notice.value = error.value = ''
  reload.value = false
  limit.value = 6
  if (manage) edit.value = { ...catalog.value.policy, enabled: [...catalog.value.policy.enabled] }
  nextTick(() => field.value?.focus())
}
async function load() {
  if (pending.value) return
  draft.value = props.modelValue || ''
  catalog.value = null
  resetView()
  pending.value = open.value = true
  try {
    catalog.value = (await http.get('/models')).data
    await nextTick()
    field.value?.focus()
  } catch {
    error.value = '暂时无法读取本地模型，请检查服务后重试。'
  } finally { pending.value = false }
}
function close() {
  if (!saving.value) open.value = false
}
async function apply() {
  if (saving.value || props.disabled) return
  if (!editing.value) {
    if (!valid.value) return
    emit('update:modelValue', draft.value)
    emit('change')
    close()
    return
  }
  if (problem.value || reload.value) return
  saving.value = true
  error.value = ''
  try {
    catalog.value = (await http.put('/models', edit.value)).data
    resetView()
    notice.value = '设置已保存，将用于后续提问。'
  } catch (e) {
    const detail = e.response?.data?.detail
    reload.value = e.response?.status !== 400
    error.value = typeof detail === 'string' && /[一-龥]/.test(detail) ? detail : '保存结果未确认，请重新读取设置。'
  } finally { saving.value = false }
}
</script>

<template>
  <UiButton variant="secondary" size="sm" class="model-trigger" data-testid="model-picker"
            :disabled="disabled || pending" :aria-label="'选择模型，当前' + label" :title="label" @click="load">
    <span><template v-if="label.includes(':')">{{ label.slice(0, label.indexOf(':') + 1) }}<wbr>{{ label.slice(label.indexOf(':') + 1) }}</template><template v-else>{{ label }}</template></span><ChevronDown :size="15" aria-hidden="true" />
  </UiButton>
  <ModelImport v-if="importing" :catalog="catalog" @back="returnFromImport" />
  <UiDialog :model-value="open && !importing" @update:model-value="close" layout="chat-model" :close-on-backdrop="!editing"
            :title="editing ? '模型管理' : '选择模型'">
    <div v-if="pending" role="status">正在读取本地模型…</div>
    <div v-if="catalog" class="model-form">
      <p>{{ editing ? '勾选可供员工使用的本地模型。保存后对全员生效。' : '仅应用于当前对话，可随时切换。' }}</p>
      <div class="model-tools">
        <input ref="field" type="search" v-model="search" @input="limit = 6" placeholder="搜索本机模型名称" aria-label="搜索模型" />
        <UiButton v-if="editing && catalog.admin" ref="importButton" :disabled="saving || reload" @click="importing = true">
          <template #icon><FilePlus2 :size="16" aria-hidden="true" /></template>导入模型文件
        </UiButton>
      </div>
      <p v-if="editing && notice" role="status" class="imported">{{ notice }}</p>
      <div class="model-list">
        <template v-if="!editing && !search.trim()">
          <label v-if="catalog.policy.default" :class="{chosen: !draft}">
            <input type="radio" name="chat-choice" v-model="draft" value="" />
            <span>跟随默认<small>{{ catalog.policy.default }}</small></span>
          </label>
          <label v-if="catalog.policy.fast && catalog.policy.deep" :class="{chosen: draft === 'auto'}">
            <input type="radio" name="chat-choice" v-model="draft" value="auto" />
            <span>智能选择<small>日常问答用 {{ catalog.policy.fast }}，深入分析用 {{ catalog.policy.deep }}</small></span>
          </label>
        </template>
        <label v-for="row in filtered.slice(0, limit)" :key="row.name" :class="{chosen: !editing && draft === row.name}">
          <input v-if="editing" type="checkbox" v-model="edit.enabled" :value="row.name" :disabled="saving" />
          <input v-else type="radio" name="chat-choice" v-model="draft" :value="row.name" />
          <span>{{ row.name }}<small v-if="!editing">{{ purpose(row.name) }}</small></span>
          <small>{{ (row.size_bytes / 1e9).toFixed(2) }} GB</small>
        </label>
        <p v-if="!filtered.length" role="status">{{ search.trim() ? '没有匹配的模型，请更换搜索词。' : editing ? '暂无对话模型，请导入本地 GGUF 文件。' : '暂无可用模型，请联系管理员检查本机安装与设置。' }}</p>
        <UiButton v-if="filtered.length > limit" variant="ghost" size="sm" @click="limit += 6">显示更多模型</UiButton>
      </div>
      <template v-if="editing">
        <label v-for="(title, key) in roles" :key="key" class="setting">{{ title }}
          <select v-model="edit[key]" :aria-label="title" :disabled="saving">
            <option disabled value="">请选择</option>
            <option v-for="name in edit.enabled" :key="name" :value="name">{{ name }}</option>
          </select>
        </label>
        <label class="setting">单模型上限<input v-model.number="edit.max_gb" aria-label="单模型上限" type="number" min="1" max="512" :disabled="saving" /> GB</label>
        <small>按模型文件大小限制启用范围。实际显存占用还受上下文长度影响。</small>
      </template>
      <p v-else-if="!valid && catalog.policy.enabled.length" class="issue" role="alert">原选择已不可用，请重新选择。</p>
      <UiButton v-if="catalog.admin && !editing" variant="ghost" size="sm" data-testid="manage-models" @click="resetView(true)">
        <Settings2 :size="17" aria-hidden="true" /> 管理模型
      </UiButton>
    </div>
    <p v-if="notice && !editing" role="status">{{ notice }}</p>
    <template #footer>
      <div v-if="problem || error" role="alert" class="issue">{{ error || problem }}</div>
      <UiButton variant="secondary" :disabled="saving" @click="editing ? resetView() : close()">{{ editing ? '返回选择' : '取消' }}</UiButton>
      <UiButton v-if="reload || (!catalog && error)" variant="primary" @click="load">重新读取</UiButton>
      <UiButton v-else variant="primary" :loading="saving" :disabled="pending || disabled || (editing ? !!problem : !valid)" @click="apply">
        {{ editing ? '保存设置' : '确定' }}
      </UiButton>
    </template>
  </UiDialog>
</template>

<style scoped>
.model-trigger { flex: none; margin-right: auto; color: var(--accent); }
.model-trigger span { display: inline-block; max-width: min(16vw, 210px); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; vertical-align: middle; }
.model-form { display: grid; padding: 4px; gap: 10px; grid-template-columns: minmax(0, 1fr); }
.model-form p, .issue { margin: 0; }
.model-form small, .model-form p { display: block; color: var(--text-2); font-weight: 400; font-size: 13px; }
.model-tools { display: flex; gap: 8px; align-items: center; }
.model-form .imported { color: var(--green); overflow-wrap: anywhere; }
@media (max-width: 460px) {
  .model-tools { display: grid; grid-template-columns: minmax(0, 1fr); }
}
.model-form input[type=search], .setting select, .setting input {
  background: var(--surface-2); color: var(--text-1); font: inherit; height: 40px; border: 1px solid var(--border-2);
  padding: 0 10px; border-radius: 8px; flex: 1; min-width: 0; width: 100%;
}
.setting, .model-list label { display: flex; align-items: center; gap: 12px; font-weight: 600; }
.setting { justify-content: space-between; }
.model-list { max-height: 36dvh; overflow-y: auto; }
.model-list label { min-height: 48px; padding: 9px 12px; border-radius: 8px; cursor: pointer; }
.model-list input { accent-color: var(--accent); width: 18px; height: 18px; flex: none; }
.model-list span { flex: 1; overflow-wrap: anywhere; }
.model-list label:hover, .model-list .chosen { background: color-mix(in srgb, var(--accent) 9%, var(--surface-2)); }
.model-form > button { justify-self: start; }
.issue, .model-form .issue { flex-basis: 100%; overflow-wrap: anywhere; color: var(--danger, #ad3030); font-size: 14px; }
@media (max-width: 840px) {
  .model-trigger { padding-inline: 6px; min-height: 44px; }
  .model-trigger span { max-width: 88px; }
}
@media (max-width: 355px) {
  .model-trigger span { max-width: 66px; white-space: normal; overflow-wrap: break-word; line-height: 1.2;
    display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; }
  .model-trigger :deep(svg) { display: none; }
}
</style>
<style>
.ui-dialog[data-layout="chat-model"] .ui-dialog__foot { flex-wrap: wrap; }
.ui-dialog[data-layout="chat-model"] .ui-dialog__panel { gap: 16px; padding: 22px; max-height: 92dvh; }
@media (max-height: 440px) {
  .ui-dialog[data-layout="chat-model"] .ui-dialog__panel { gap: 8px; padding: 12px; }
  .ui-dialog[data-layout="chat-model"] .ui-dialog__body { flex: 1 1 auto; }
}
@media (max-width: 600px) {
  .ui-dialog[data-layout="chat-model"] { padding: 8px 8px max(12px, env(safe-area-inset-bottom)); align-items: flex-end; }
  .ui-dialog[data-layout="chat-model"] .ui-dialog__panel { gap: 12px; padding: 14px; }
  .ui-dialog[data-layout="chat-model"] .ui-button { min-height: 44px; }
  .ui-dialog[data-layout="chat-model"] .ui-dialog__foot .ui-button { flex: 1; padding-inline: 6px; }
}
</style>
