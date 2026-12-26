<script setup>
import { computed, onMounted, ref } from 'vue'
import { Star } from 'lucide-vue-next'
import { UiButton, UiDialog, UiSelect } from './ui'
import { http } from '../lib/http'
import { ANALYSIS_TEMPLATES } from '../lib/analysis-templates'
import { useWorkspaceAccess } from '../composables/useWorkspaceAccess'

const access = useWorkspaceAccess()
const path = '/work-preferences'
const saved = ref(null)
const form = ref({})
const busy = ref('')
const confirm = ref(false)
const locked = computed(() => Boolean(busy.value || error.value))
const error = ref('')
const message = ref('')
const hidden = ref(false)
const choices = ref([])
const selected = computed(() => form.value.analysis || form.value.project || form.value.report)
const dirty = computed(() => JSON.stringify(saved.value) !== JSON.stringify(form.value))
const options = entries => Object.entries(entries).map(([value, label]) => ({ value, label }))
const fields = [
  ['analysis', '常用分析', ''],
  ['project', '常用项目', '没有可选项目，请先在关系探索里核对项目编号。'],
  ['report', '常用报告', '请先到成果中心保存报告模板。'],
]
function apply(value) {
  form.value = { ...value }
  saved.value = value
  error.value = ''
}
async function load() {
  busy.value = 'read'
  message.value = ''
  try {
    const { data } = await http.get(path, { params: { edit: true } })
    const { revision, enabled, analysis, project, report } = data
    choices.value = [ANALYSIS_TEMPLATES.map(({ id, label }) => ({ value: id, label })),
      options(data.projects), options(data.reports)]
    apply({ revision, enabled, analysis, project, report })
    hidden.value = data.hidden
  } catch { error.value = '暂时读不到常用工作，请稍后重新读取。' }
  finally { busy.value = '' }
}
async function save(remove = false) {
  if (locked.value) return
  busy.value = remove ? 'remove' : 'save'
  error.value = message.value = ''
  try {
    const { revision } = form.value
    if (remove) {
      await http.delete(path, { params: { revision } })
      apply({ revision: null, enabled: false, analysis: '', project: '', report: '' })
      message.value = '已删除快捷入口。原项目和报告模板仍保留。'
    } else {
      const { data } = await http.put(path, form.value)
      apply({ ...form.value, revision: data.revision })
      message.value = form.value.enabled ? '已保存，打开新对话即可使用。' : '已停用，选择仍保留。'
    }
    hidden.value = false
  } catch (e) {
    error.value = e.response?.status === 409 ? '设置或访问权限已变化。请先记下本次选择，重新读取会显示最新设置。'
      : '没能确认保存结果。已保留你的输入，请重新读取核对。'
  } finally { busy.value = ''; confirm.value = false }
}
function change(key, value) {
  if (!form.value.revision && !selected.value && value && key !== 'enabled') form.value.enabled = true
  form.value[key] = value
  message.value = ''
}
onMounted(load)
</script>

<template>
  <section v-if="access.canAnalyze || saved?.revision" class="work" aria-label="常用工作">
    <div class="work-card">
      <header>
        <h3><Star :size="21" fill="currentColor" />常用工作</h3>
        <UiButton v-if="saved && access.canAnalyze" variant="ghost" role="switch" aria-label="在新对话显示常用工作"
          :aria-checked="form.enabled" :disabled="locked" @click="change('enabled', !form.enabled)">
          {{ form.enabled ? '开启' : '停用' }}<i />
        </UiButton>
      </header>
      <p v-if="busy === 'read'" role="status">正在读取常用工作…</p>
      <p v-else-if="hidden">原设置里有些内容已不可用。{{ access.canAnalyze ? '重新保存将只保留下方选择。' : '你仍可以删除已保存的设置。' }}</p>
      <p v-else>在新对话里显示快捷入口，只有你能看到。{{ saved?.revision && !saved.enabled ? '已停用，开启并保存后恢复显示。' : '' }}</p>
      <div v-if="saved && access.canAnalyze" class="choices">
        <UiSelect v-for="([key, label, empty], i) in fields" :key="key" :label="label" :data-testid="'work-'+key"
          :options="choices[i].length ? [{ value: '', label: '不设置' }, ...choices[i]] : []"
          :model-value="form[key]" :placeholder="choices[i].length ? '请选择' : '暂无可选项'" :empty-text="empty"
          :disabled="locked" searchable @update:model-value="change(key, $event)" />
      </div>
    </div>
    <div class="actions">
      <UiButton v-if="saved && access.canAnalyze" variant="primary" :disabled="locked || !dirty || !selected"
        :loading="busy === 'save'" @click="save()">{{ busy === 'save' ? '保存中…' : '保存设置' }}</UiButton>
      <UiButton v-if="saved || error" :disabled="!!busy" @click="load">{{ error ? '重新读取' : '恢复已保存的选择' }}</UiButton>
      <UiButton v-if="saved?.revision" class="remove" variant="ghost" :disabled="locked" @click="confirm = true">删除设置</UiButton>
    </div>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-else-if="message || dirty && saved" role="status">{{ message || (selected ? '有修改尚未保存。' : '请选择至少一项，或删除已保存的设置。') }}</p>
    <UiDialog v-model="confirm" title="删除常用工作设置？" size="sm" :busy="!!busy">
      只移除新对话里的快捷入口。项目、报告模板和每周生成安排不受影响。
      <template #footer>
        <UiButton :disabled="!!busy" @click="confirm = false">取消</UiButton>
        <UiButton variant="danger" :loading="!!busy" @click="save(true)">确认删除</UiButton>
      </template>
    </UiDialog>
  </section>
</template>

<style scoped>
.work { margin-top: 8px; container-type: inline-size; }
.work-card { padding: 18px 22px 22px; background: white; border: 1px solid #dce6f6; border-radius: 16px; box-shadow: 0 3px 12px #224db00a; }
header, h3, .actions, .work :deep([role=switch] .ui-button__label) { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
header { justify-content: space-between; }
h3 { margin: 0; font-size: 18px; }
h3 svg { color: var(--accent); }
p { color: var(--text-2); font-size: 14px; margin: 6px 0 0; line-height: 1.6; }
.choices { margin-top: 20px; display: grid; grid-template-columns: repeat(3,minmax(0,1fr)); gap: 18px; }
.actions { margin-top: 16px; }
.remove:not(:disabled), .error { color: #ba303a; }
.remove { margin-left: auto; }
i { background: #8491a6; width: 40px; border-radius: 20px; padding: 3px; display: flex; }
i::before { content:''; width: 16px; height: 16px; background: white; border-radius: 50%; }
[role=switch]:disabled i { opacity: .45; }
[aria-checked=true] i { background: var(--accent); justify-content: flex-end; }
@container (max-width: 730px) {
  .choices, .actions { display: grid; grid-template-columns: minmax(0,1fr); gap: 12px; }
  .remove { margin: 0; }
  .work-card { padding: 12px 16px 18px; }
}
</style>
