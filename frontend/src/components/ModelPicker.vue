<script setup>
import { computed, nextTick, ref } from 'vue'
import { ChevronDown, Settings2 } from 'lucide-vue-next'
import { http } from '../lib/http'
import { useRouter } from 'vue-router'
import { UiButton, UiDialog } from './ui'

const props = defineProps({ modelValue: String, disabled: Boolean })
const emit = defineEmits(['update:modelValue', 'change'])
const router = useRouter()
const open = ref(false), pending = ref(false), error = ref(''), limit = ref(6)
const catalog = ref(null), search = ref(''), draft = ref(''), field = ref(null)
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
  catalog.value.policy.enabled.includes(row.name) &&
  row.name.toLowerCase().includes(search.value.trim().toLowerCase())))
function purpose(name) {
  return Object.keys(roles).filter(key => catalog.value.policy[key] === name).map(key => roles[key]).join(' · ')
}
async function load() {
  if (pending.value) return
  draft.value = props.modelValue || ''
  catalog.value = null
  search.value = error.value = ''
  limit.value = 6
  pending.value = open.value = true
  try {
    catalog.value = (await http.get('/models')).data
    await nextTick()
    field.value?.focus()
  } catch {
    error.value = '暂时无法读取本地模型，请检查服务后重试。'
  } finally { pending.value = false }
}
function manage() {
  open.value = false
  router.push({ name: 'model-management' })
}
function apply() {
  if (props.disabled || !valid.value) return
  emit('update:modelValue', draft.value)
  emit('change')
  open.value = false
}
</script>

<template>
  <UiButton variant="secondary" size="sm" class="model-trigger" data-testid="model-picker"
            :disabled="disabled || pending" :aria-label="'选择模型，当前' + label" :title="label" @click="load">
    <span><template v-if="label.includes(':')">{{ label.slice(0, label.indexOf(':') + 1) }}<wbr>{{ label.slice(label.indexOf(':') + 1) }}</template><template v-else>{{ label }}</template></span><ChevronDown :size="15" aria-hidden="true" />
  </UiButton>
  <UiDialog v-model="open" layout="chat-model" title="选择模型">
    <div v-if="pending" role="status">正在读取本地模型…</div>
    <div v-if="catalog" class="model-form">
      <p>仅应用于当前对话，可随时切换。</p>
      <input ref="field" type="search" v-model="search" @input="limit = 6" placeholder="搜索本机模型名称" aria-label="搜索模型" />
      <div class="model-list">
        <template v-if="!search.trim()">
          <label v-if="catalog.policy.default" :class="{chosen: !draft}">
            <input type="radio" name="chat-choice" v-model="draft" value="" />
            <span>跟随默认<small>{{ catalog.policy.default }}</small></span>
          </label>
          <label v-if="catalog.policy.fast && catalog.policy.deep" :class="{chosen: draft === 'auto'}">
            <input type="radio" name="chat-choice" v-model="draft" value="auto" />
            <span>智能选择<small>日常问答用 {{ catalog.policy.fast }}，深入分析用 {{ catalog.policy.deep }}</small></span>
          </label>
        </template>
        <label v-for="row in filtered.slice(0, limit)" :key="row.name" :class="{chosen: draft === row.name}">
          <input type="radio" name="chat-choice" v-model="draft" :value="row.name" />
          <span>{{ row.name }}<small>{{ purpose(row.name) }}</small></span>
          <small>{{ (row.size_bytes / 1e9).toFixed(2) }} GB</small>
        </label>
        <p v-if="!filtered.length" role="status">{{ search.trim() ? '没有匹配的模型，请更换搜索词。' : '暂无可用模型，请联系管理员检查本机安装与设置。' }}</p>
        <UiButton v-if="filtered.length > limit" variant="ghost" size="sm" @click="limit += 6">显示更多模型</UiButton>
      </div>
      <p v-if="!valid && catalog.policy.enabled.length" class="issue" role="alert">原选择已不可用，请重新选择。</p>
      <UiButton v-if="catalog.admin" variant="ghost" size="sm" data-testid="manage-models" @click="manage">
        <Settings2 :size="17" aria-hidden="true" /> 管理模型
      </UiButton>
    </div>
    <template #footer>
      <div v-if="error" role="alert" class="issue">{{ error }}</div>
      <UiButton @click="open = false">取消</UiButton>
      <UiButton v-if="error" variant="primary" @click="load">重新读取</UiButton>
      <UiButton v-else variant="primary" :disabled="pending || disabled || !valid" @click="apply">确定</UiButton>
    </template>
  </UiDialog>
</template>

<style scoped>
.model-trigger { flex: none; margin-right: auto; color: var(--accent); }
.model-trigger span { display: inline-block; max-width: min(16vw, 210px); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; vertical-align: middle; }
.model-form { display: grid; padding: 4px; gap: 10px; grid-template-columns: minmax(0, 1fr); }
.model-form p, .issue { margin: 0; }
.model-form small, .model-form p { display: block; color: var(--text-2); font-weight: 400; font-size: 13px; }
.model-form input[type=search] {
  background: var(--surface-2); color: var(--text-1); font: inherit; height: 40px; border: 1px solid var(--border-2);
  padding: 0 10px; border-radius: 8px; flex: 1; min-width: 0; width: 100%;
}
.model-list label { display: flex; align-items: center; gap: 12px; font-weight: 600; }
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
