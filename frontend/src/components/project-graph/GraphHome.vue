<script setup>
import { UiButton } from '../ui'
import { computed, onUnmounted, ref, watch } from 'vue'
import { ChartColumn, ChevronRight, Clock3, CloudAlert, LoaderCircle, FileText, Layers, Star, Table2, Users } from 'lucide-vue-next'
import { http } from '../../lib/http'
import { usePageReturn } from '../../composables/usePageReturn'
import { useVisibleAccessReview } from '../../composables/useVisibleAccessReview'
import { projectGraphKinds, projectGraphVersionLabel } from '../../lib/project-graph'
import RecordFinder from '../ui/RecordFinder.vue'
import HistorySearch from '../ui/HistorySearch.vue'
import HistoryPages from '../ui/HistoryPages.vue'
import { UiEmptyState, UiErrorState } from '../ui'

const props = defineProps({ recent: Array, stars: Array, saved: Function })
const tab = defineModel({ type: String })
const shortcutFilter = defineModel('shortcutFilter', { default: () => ({}) })
const filter = defineModel('filter', { default: () => ({}) })
const query = ref(filter.value.q || '')
const total = ref(0)
const next = ref(null)
const size = 10
const applied = computed(() => filter.value.q || '')
const offset = computed(() => filter.value.offset || 0)
function apply(patch) {
  filter.value = { ...filter.value, offset: 0, ...patch }
  if ('q' in patch) query.value = patch.q
}
function describe(node) {
  return { id: node.key, label: node.label, category: kinds[node.kind],
    detail: [projectGraphVersionLabel(node), date(node.at)].filter(Boolean).join(' · '),
    keywords: new Date(node.at).toLocaleDateString('sv-SE') }
}
async function changes(q, start, signal, limit = size) {
  const { data } = await http.get('/project-graph/changes', {
    params: { mine: tab.value === 'mine', kind: filter.value.kind || '', oldest: !!filter.value.oldest,
      q, offset: start, limit, utc_offset: -new Date().getTimezoneOffset() }, signal })
  return data
}
async function suggest(q, signal) {
  const data = await changes(q, 0, signal, 6)
  return data.nodes.map(node => ({ ...describe({ ...node, at: node.recorded }), node }))
}
defineEmits(['choose', 'toggle'])
const tabs = {
  recent: ['最近查看', '还没有查看记录', '在上方输入名称或编号，打开后可在这台设备上继续查看。'],
  stars: ['我的关注', '暂无关注', '点亮星标后，可以在这台设备上直接打开关注的对象。'],
  mine: ['与我相关', '还没有自己的资料或报告', '我负责的资料、数据表和报告。'],
  changes: ['最近变化', '暂无更新', '可查看的资料和数据表最新版本、新生成的报告。'],
}
const kinds = { ...projectGraphKinds, dataset: '数据表', document: '原文件' }
const icons = { project: Layers, customer: Users, report: ChartColumn, dataset: Table2 }
const rows = ref([])
const error = ref(false)
const busy = ref(false)
const refs = computed(() => tab.value === 'recent' ? props.recent : tab.value === 'stars' ? props.stars : null)
let request
async function refresh(quiet = false) {
  request?.abort()
  const { signal } = request = new AbortController()
  if (!quiet) rows.value = []
  error.value = false
  busy.value = true
  try {
    const items = refs.value
    if (items && !items.length) { rows.value = []; return }
    const data = items
      ? (await http.post('/project-graph/saved', { items: items.map(({ kind, bookmark }) => ({ kind, bookmark })) }, { signal })).data
      : await changes(applied.value, offset.value, signal)
    if (signal.aborted) return
    if (!items && offset.value && !data.nodes.length) { apply({ offset: 0 }); return }
    next.value = data.next_offset
    total.value = data.total
    rows.value = data.nodes.map(n => ({ ...n, at: items?.find(r => r.bookmark === n.bookmark)?.at || n.recorded }))
  } catch {
    if (!signal.aborted) { rows.value = []; error.value = true }
  } finally {
    if (!signal.aborted) busy.value = false
  }
}
const date = at => new Date(at).toLocaleString('zh-CN', { dateStyle: 'medium', timeStyle: 'short' })
watch(tab, () => { shortcutFilter.value = {}; filter.value = {}; query.value = '' })
watch([tab, refs, filter], () => refresh(), { immediate: true, deep: true })
usePageReturn(() => refresh())
useVisibleAccessReview(() => !busy.value && rows.value.length > 0, () => refresh(true))
onUnmounted(() => request?.abort())
</script>

<template>
  <section class="graph-home" aria-label="关系首页">
    <div class="graph-tabs" role="group" aria-label="快捷查看">
      <UiButton custom-layout v-for="(info, key) in tabs" :key="key" :aria-pressed="tab === key" @click="tab = key">{{ info[0] }}</UiButton>
    </div>
    <div v-if="!refs" class="items controls">
      <HistorySearch v-model="query" label="查找变化记录" placeholder="名称、版本或日期"
        :context="[tab, filter.kind, filter.oldest].join('/')" :suggest="suggest" :pending="busy && !rows.length"
        :applied="applied" @search="apply({ q: $event })" @select="apply({ q: query.trim() }); $emit('choose', $event.node)" />
      <div class="filters">
        <select :value="filter.kind || ''" aria-label="变化类型" @change="apply({ kind: $event.target.value })">
          <option value="">全部类型</option><option value="document">原文件</option>
          <option value="dataset">数据表</option><option value="report">报告</option>
        </select>
        <HistoryPages label="变化记录翻页" :offset="offset" :size="size" :next="next" :oldest="filter.oldest"
          :busy="busy" @move="apply({ offset: $event })" @sort="apply({ oldest: $event })" />
        <span v-if="!error && !busy" role="status">{{ applied ? '“' + applied + '” · ' : '' }}共 {{ total }} 条</span>
        <UiButton custom-layout v-if="filter.kind || filter.oldest || applied" type="button" @click="filter = {}; query = ''">重置筛选</UiButton>
      </div>
    </div>
    <div v-if="busy && !rows.length" class="reading" role="status">
      <LoaderCircle :size="32" aria-hidden="true" />正在读取…
    </div>
    <UiErrorState v-else-if="error" dense title="暂时无法读取" @retry="refresh()">
      <template #icon><CloudAlert :size="30" /></template>
    </UiErrorState>
    <UiEmptyState v-else-if="!rows.length && (applied || filter.kind)" dense title="没有匹配的记录" description="换个关键词，或重置筛选查看全部。" />
    <UiEmptyState v-else-if="!rows.length" dense :title="tabs[tab][1]" :description="tabs[tab][2]">
      <template #icon><Star v-if="tab === 'stars'" :size="30" /><Clock3 v-else :size="30" /></template>
    </UiEmptyState>
    <div v-else class="items">
      <p v-if="!refs">{{ tabs[tab][2] }}</p>
      <p v-else>{{ tab === 'recent' ? '这台设备最多保留最近查看的 20 项' : '保存在这台设备上，最多可关注 50 项' }}</p>
      <RecordFinder :key="tab" v-model:state="shortcutFilter" v-slot="{ rows: found }" :items="rows" :describe="describe" :enabled="!!refs"
        chronological label="在当前列表查找" placeholder="名称、版本或日期">
      <div v-for="node in found" :key="node.key" class="row">
        <UiButton custom-layout class="open" @click="$emit('choose', node)">
          <span class="symbol" :class="node.kind"><component :is="icons[node.kind] || FileText" :size="22" /></span>
          <span><strong>{{ node.label }}</strong>
            <small>{{ [kinds[node.kind], projectGraphVersionLabel(node), date(node.at)].filter(Boolean).join(' · ') }}</small>
          </span>
          <ChevronRight class="arrow" :size="19" />
        </UiButton>
        <UiButton custom-layout class="star" :aria-label="(saved(node) ? '取消关注' : '关注') + node.label" :aria-pressed="saved(node)" @click="$emit('toggle', node)">
          <Star :size="21" :fill="saved(node) ? 'currentColor' : 'none'" />
        </UiButton>
      </div>
      </RecordFinder>
    </div>
  </section>
</template>

<style scoped>
.graph-home { border:1px solid var(--graph-border); background:var(--graph-surface); border-radius:14px; min-width:0 }
.items { padding:8px 24px; min-width:0; overflow-wrap:anywhere }
.filters { display:flex; gap:8px; flex-wrap:wrap; align-items:center; font-size:14px; color:var(--graph-muted) }
.filters select, .filters button { min-height:44px; padding:0 10px; border:1px solid var(--graph-border); border-radius:9px; background:var(--graph-surface); color:inherit; font:inherit }
.filters button { color:var(--graph-accent); cursor:pointer }
.controls { border-bottom:1px solid var(--graph-border) }
p, small { color:var(--graph-muted); font-size:13px }
.row { position:relative }
.row + .row { border-top:1px solid var(--graph-border) }
.row button { background:transparent; border:0; color:inherit; cursor:pointer; font:inherit; display:flex; align-items:center }
.row:hover { background:var(--graph-wash) }
.open { text-align:left; gap:16px; padding:14px 72px 14px 0; width:100%; min-height:82px; overflow-wrap:anywhere }
.symbol { background:#eaf1ff; color:#2258da; width:46px; height:46px; display:grid; place-items:center; flex:none; border-radius:11px }
.reading { min-height:180px; display:grid; justify-items:center; align-content:center; gap:14px; font-weight:650 }
.reading svg { color:var(--graph-accent); animation:spin 1s linear infinite }
@keyframes spin { to { transform:rotate(360deg) } }
@media(prefers-reduced-motion:reduce) { .reading svg { animation:none } }
.graph-home :deep(.ui-error-state), .graph-home :deep(.ui-empty-state) { display:flex; flex-direction:column; align-items:center; text-align:center; padding:38px 16px; border:0; gap:12px }
.graph-home :deep(.ui-error-state__mark), .graph-home :deep(.ui-empty-state__mark) { width:50px; height:50px; color:var(--graph-muted); background:var(--graph-wash) }
.graph-home :deep(.ui-error-state__title), .graph-home :deep(.ui-empty-state__title) { font-size:16px }
.document { background:#eaf1ff; color:#2258da }
.dataset { background:#e0f6f0; color:#078566 }
.report { background:#eeedff; color:#6252dd }
.customer { background:#fff4dd; color:#a96604 }
strong, small { display:block; line-height:1.5 }
strong { font-size:16px }
small { margin-top:3px }
.row .star,.arrow { position:absolute; right:0; color:var(--graph-muted) }
.row .star { top:calc(50% - 22px); right:23px; justify-content:center; width:44px; height:44px }
.row .star[aria-pressed=true] { color:#edaa00 }
@media(max-width:760px){
  .items { padding:4px 10px }
  .open { gap:9px; padding:12px 58px 12px 0; min-height:76px }
  .symbol { width:36px; height:36px }
  strong { font-size:15px }
  small { font-size:12px }
  .row .star { right:14px }
  .arrow { right:-4px }
}
</style>
