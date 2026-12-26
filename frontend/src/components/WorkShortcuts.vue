<script setup>
import { computed, onActivated, onBeforeUnmount, onDeactivated, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ChartNoAxesColumnIncreasing, FileText, Folder } from 'lucide-vue-next'
import { UiButton } from './ui'
import ReportTemplates from './ReportTemplates.vue'
import { ANALYSIS_TEMPLATES } from '../lib/analysis-templates'
import { projectGraphLocation } from '../lib/project-graph'
import { http } from '../lib/http'

const props = defineProps({ session: String, busy: Boolean })
const emit = defineEmits(['analyze'])
const router = useRouter()
const prefs = ref({})
const report = ref()
const analysis = computed(() => ANALYSIS_TEMPLATES.find(t => t.id === prefs.value.analysis))
let controller
function release() {
  controller?.abort()
  controller = null
  prefs.value = {}
  window.removeEventListener('focus', refresh)
}
async function refresh() {
  if (report.value?.open) return
  controller?.abort()
  const current = controller = new AbortController()
  try {
    const { data } = await http.get('/work-preferences', { signal: current.signal })
    if (!current.signal.aborted && !report.value?.open) prefs.value = data
  } catch {
    if (!current.signal.aborted && !report.value?.open) prefs.value = {}
  }
}
function enter() {
  if (controller) return
  window.addEventListener('focus', refresh)
  refresh()
}
onMounted(enter)
onActivated(enter)
onDeactivated(release)
onBeforeUnmount(release)
watch(() => props.session, () => { if (controller) refresh() })
</script>

<template>
  <div v-if="analysis || prefs.project || prefs.report" class="work-shortcuts" aria-label="常用工作">
    <strong>常用</strong>
    <UiButton v-if="analysis" :disabled="busy" @click="emit('analyze', analysis)">
      <template #icon><ChartNoAxesColumnIncreasing :size="18" /></template>{{ analysis.label }}
    </UiButton>
    <UiButton v-if="prefs.project" :disabled="busy" @click="router.push(projectGraphLocation('project', prefs.project))">
      <template #icon><Folder :size="18" /></template>{{ prefs.projectLabel }}
    </UiButton>
    <UiButton v-if="prefs.report" :disabled="busy" @click="report.start()">
      <template #icon><FileText :size="18" /></template>{{ prefs.reportLabel }}
    </UiButton>
    <ReportTemplates v-if="prefs.report" ref="report" :shortcut="prefs.report" />
  </div>
</template>

<style scoped>
.work-shortcuts { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 22px; font-size: 15px; }
.work-shortcuts strong { margin-right: 6px; }
.work-shortcuts :deep(button.ui-button) { height: auto; max-width: 100%; padding: 8px 14px; background: white; border: 1px solid #d6e3fa; box-shadow: 0 2px 6px #224db00a; font-size: 14px; }
.work-shortcuts :deep(button.ui-button:hover) { background: #eef5ff; border-color: #89b2ff; }
.work-shortcuts :deep(.ui-button__label) { white-space: normal; overflow-wrap: anywhere; }
.work-shortcuts :deep(svg) { color: var(--accent); }
@container (max-width: 560px) {
  .work-shortcuts { gap: 7px; }
  .work-shortcuts strong { width: 100%; text-align: left; }
  .work-shortcuts :deep(button.ui-button) { min-height: 44px; padding: 6px 10px; }
}
</style>
