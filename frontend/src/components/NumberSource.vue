<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { ArrowLeft, CalendarDays, Download, FileSpreadsheet, ListFilter, Table2, X } from 'lucide-vue-next'
import { http } from '../lib/http'
import { UiButton } from './ui'
import UiSearchSuggestions from './ui/UiSearchSuggestions.vue'

const props = defineProps({ target: { type: Object, required: true } })
const emit = defineEmits(['close'])
const dialog = ref(null)
const scroller = ref(null)
const grid = ref(null)
const sources = shallowRef([])
const tab = ref(props.target.pair?.index === 1 ? 1 : 0)
const source = computed(() => sources.value[tab.value])
const error = ref('')
const busy = ref(false)
const notice = ref('')
const mode = ref('detail')
const query = ref('')
const exact = ref(null)
const page = ref(1)
const pageSize = 50
const selectedLine = ref(null)
let saved
let controller
const full = computed(() => mode.value === 'sheet')
const ratio = computed(() => props.target.kind === 'share')
const columns = computed(() => {
  const s = source.value
  if (!s) return []
  const names = full.value ? [...new Set([...s.compact, ...s.columns])] : s.compact
  return names.map(name => ({ name, index: s.columns.indexOf(name) }))
})
function displayTotal(value) {
  if (!props.target.pair) return value
  return String(value).replace(/\B(?=(\d{3})+\.)/g, ',')
}
function display(value, name) {
  if (value == null) return '未填写'
  if (name === source.value.field && /金额|费用|价格|成本|单价/.test(name) && /^-?\d+(?:\.\d)?$/.test(value))
    return value + (value.includes('.') ? '0' : '.00')
  return value
}
const candidates = computed(() => (source.value?.rows || []).filter(row =>
  full.value || (mode.value === 'base' ? row.base : row.matched)))
const matches = computed(() => {
  const words = query.value.toLowerCase().trim().replaceAll(',', '').split(/\s+/)
  if (!words[0]) return candidates.value
  return candidates.value.filter(row => {
    const raw = [row.line, ...row.values.map((v, i) => display(v, source.value.columns[i]))].join(' ').replaceAll(',', '').toLowerCase()
    return words.every(word => raw.includes(word))
  })
})
const suggestions = computed(() => matches.value.slice(0, 4).map(row => ({
  id: row.line, category: source.value.restricted ? '序号 ' + row.line : '第 ' + row.line + ' 行',
  label: source.value.compact.map(name => display(row.values[source.value.columns.indexOf(name)], name)).join(' · '),
})))
const filtered = computed(() => exact.value === null ? matches.value : matches.value.filter(r => r.line === exact.value))
const pages = computed(() => Math.max(1, Math.ceil(filtered.value.length / pageSize)))
const rows = computed(() => filtered.value.slice((page.value - 1) * pageSize, page.value * pageSize))
function resetSearch(text = '') {
  query.value = text
  exact.value = null
  page.value = 1
}
function selectTab(index) {
  if (index === tab.value) return
  tab.value = index
  mode.value = 'detail'
  saved = null
  selectedLine.value = null
  resetSearch()
  if (grid.value) grid.value.scrollTo(0, 0)
}
watch([page, query, exact], () => { if (grid.value) grid.value.scrollTop = 0 })
function selectRow(item) {
  exact.value = item.id
  page.value = 1
}
function changeMode(next) {
  const back = full.value
  if (!back && next === 'sheet') {
    selectedLine.value = exact.value ?? (filtered.value.length === 1 ? filtered.value[0].line : null)
    saved = { mode: mode.value, query: query.value, exact: exact.value, page: page.value,
      body: scroller.value.scrollTop, table: grid.value?.scrollTop || 0, left: grid.value?.scrollLeft || 0 }
  }
  mode.value = next
  resetSearch()
  if (back && saved) {
    mode.value = saved.mode
    query.value = saved.query
    exact.value = saved.exact
    page.value = saved.page
  } else if (next === 'sheet') {
    const first = candidates.value.findIndex(row => selectedLine.value != null ? row.line === selectedLine.value : row.matched)
    page.value = Math.floor(Math.max(0, first) / pageSize) + 1
  }
  nextTick(() => {
    if (!scroller.value) return
    scroller.value.scrollTop = back && saved ? saved.body : 0
    if (!grid.value) return
    if (back && saved) {
      grid.value.scrollTop = saved.table
      grid.value.scrollLeft = saved.left
      return
    }
    grid.value.scrollLeft = 0
    const focus = grid.value.querySelector('tr.located') || grid.value.querySelector('tr.included')
    if (focus && full.value) {
      const box = grid.value.getBoundingClientRect()
      const row = focus.getBoundingClientRect()
      grid.value.scrollTop += row.top - box.top - (box.height - row.height) / 2
    }
  })
}
function back() {
  if (full.value) changeMode('detail')
  else emit('close')
}

async function load(download = false) {
  if (busy.value) return
  controller = new AbortController()
  const { signal } = controller
  const { id, ...params } = props.target
  busy.value = true
  notice.value = error.value = ''
  try {
    const config = { signal, responseType: download ? 'blob' : 'json' }
    const { data } = params.pair
      ? await http.post('/data-files/paired-number', { ...params.pair, download }, config)
      : await http.get('/calculations/' + encodeURIComponent(id) + '/source', { ...config, params: { ...params, download } })
    if (signal.aborted) return
    if (!download) {
      sources.value = data.tabs || [data]
      return
    }
    const url = URL.createObjectURL(data)
    const a = document.createElement('a')
    a.href = url
    a.download = source.value.title.replace(/[\\/:*?"<>|]/g, '') + '明细.xlsx'
    a.click()
    setTimeout(() => URL.revokeObjectURL(url), 60000)
    notice.value = params.pair ? '已下载两张表中参与计算的明细和计算依据。' : '已下载本项的全部明细，包含计算依据。'
  } catch (failure) {
    if (signal.aborted) return
    const code = failure.response?.status
    if ([401, 403, 404, 409].includes(code)) {
      sources.value = []
      error.value = code === 409 ? '无法核对当时的表格和计算结果，请返回对话重新分析。'
        : '这份资料已移除或你已没有查看权限，请联系资料负责人。'
    } else if (download) notice.value = '下载没有完成，请检查网络后重试。'
    else error.value = '暂时无法打开这份资料，请检查网络后重试。'
  } finally {
    if (!signal.aborted) busy.value = false
  }
}
onMounted(() => { dialog.value.showModal(); load() })
onBeforeUnmount(() => { controller?.abort(); dialog.value?.close() })
</script>

<template>
  <Teleport to="body">
    <dialog ref="dialog" class="number-source" :class="{ 'source-wide': full }" aria-labelledby="source-heading" data-testid="number-source"
      @keydown.stop @cancel.prevent="back" @click.self="($event.clientX < dialog.getBoundingClientRect().left) && emit('close')">
      <header>
        <UiButton variant="ghost" class="back" @click="back"><ArrowLeft :size="17"/>返回</UiButton>
        <h2 id="source-heading"><Table2 :size="22" />{{ full ? '查看源表' : '数字来源' }}</h2>
        <UiButton variant="ghost" class="close" aria-label="关闭数字来源" @click="emit('close')"><X :size="20"/></UiButton>
      </header>
      <section v-if="!source" class="empty">
        <p v-if="busy" role="status">正在核对文件版本和原始记录…</p>
        <template v-else><p role="alert">{{ error }}</p><UiButton @click="load()">重新查看</UiButton></template>
      </section>
      <template v-else>
        <main ref="scroller" :class="{ full }">
          <div v-if="!full" class="summary">
            <strong>{{ source.title }}</strong>
            <div><b>{{ displayTotal(source.value) }}</b> <span v-if="source.unit">{{ source.unit }}</span></div>
          </div>
          <p v-if="!full" class="method">{{ displayTotal(source.method) }}</p>
          <div v-if="sources.length > 1" class="table-tabs" role="group" aria-label="选择来源表">
            <button v-for="(item, i) in sources" :key="item.tab" type="button" :aria-pressed="tab === i"
              :disabled="busy" @click="selectTab(i)">{{ item.tab }} · {{ item.rows.filter(r => r.matched).length }} 条</button>
          </div>
          <section class="metadata">
            <div class="file"><FileSpreadsheet :size="18"/><strong>{{ source.filename }}</strong><span>{{ source.version }}</span></div>
            <div v-if="source.sheet !== '单表'"><Table2 :size="15"/>工作表　{{ source.sheet }}</div>
            <div v-if="!full"><CalendarDays :size="15"/>日期　{{ source.period }}</div>
            <div v-if="!full"><ListFilter :size="15"/>筛选　{{ source.filters }}{{ source.group ? ' · ' + source.group : '' }}</div>
          </section>
          <p v-if="full" class="note">浅蓝色标出“{{ source.title }} {{ displayTotal(source.value) }}”对应的记录。核对用的列排在前面，左右滑动可查看其他列。</p>
          <p v-if="source.restricted" class="note">仅显示你有权查看的记录，按可见顺序编号。</p>
          <div class="section-head">
            <h3>{{ full ? '源表记录' : mode === 'base' ? '全部分组' : '原始记录' }}</h3>
            <span>{{ filtered.length }} 条</span>
            <UiButton v-if="ratio && !full" size="sm" @click="changeMode(mode === 'base' ? 'detail' : 'base')">
              {{ mode === 'base' ? '只看本组' : '查看分母明细' }}
            </UiButton>
          </div>
          <UiSearchSuggestions :model-value="query" :items="suggestions" label="搜索原始记录"
            placeholder="搜索日期、编号或数值" empty-hint="" @update:model-value="resetSearch" @select="selectRow">
            <UiButton v-if="query" size="sm" label="清空" @click="resetSearch()" />
          </UiSearchSuggestions>
          <div v-if="rows.length" ref="grid" class="table-box" tabindex="0" role="region" aria-label="原始数据表">
            <table>
              <thead><tr><th>{{ source.restricted ? '序号' : '行号' }}</th>
                <th v-for="c in columns" :key="c.name" :class="{ amount: c.name === source.field }">{{ c.name }}</th>
              </tr></thead>
              <tbody><tr v-for="r in rows" :key="r.line" :class="{ included: r.matched, located: full && r.line === selectedLine }">
                <th scope="row">{{ r.line }}</th>
                <td v-for="c in columns" :key="c.name" :class="{ amount: c.name === source.field,
                  highlight: r.matched && c.name === source.field && r.values[c.index] != null }">
                  {{ display(r.values[c.index], c.name) }}
                </td>
              </tr></tbody>
            </table>
          </div>
          <p v-else class="empty" role="status">没有匹配的记录，请换个关键词或清空搜索。</p>
          <nav v-if="pages > 1" aria-label="记录分页">
            <UiButton size="sm" label="上一页" :disabled="page === 1" @click="page--"/>
            {{ page }} / {{ pages }}
            <UiButton size="sm" label="下一页" :disabled="page === pages" @click="page++"/>
          </nav>
        </main>
        <footer>
          <p v-if="notice" role="status">{{ notice }}</p>
          <UiButton :loading="busy" title="下载本项全部明细，不受搜索影响" @click="load(true)"><Download :size="16"/>下载明细</UiButton>
          <UiButton variant="primary" @click="full ? back() : changeMode('sheet')">{{ full ? '返回明细' : '查看源表' }}</UiButton>
        </footer>
      </template>
    </dialog>
  </Teleport>
</template>

<style scoped>
.number-source {
  --tint: color-mix(in srgb, var(--accent) 9%, var(--surface-1));
  --rule: 1px solid var(--line);
  box-sizing: border-box; margin: 0 0 0 auto; padding: 0; width: min(558px, 100vw);
  height: 100dvh; max-height: none; max-width: 100%; border: none;
  color: var(--ink); background: var(--surface-1); font-size: 14px; line-height: 1.5;
  box-shadow: -10px 0 44px rgb(14 35 66 / 10%); overflow: hidden;
}
.number-source[open] { display: flex; flex-direction: column; }
.number-source.source-wide { width: min(980px, 100vw); }
.number-source::backdrop { background: rgb(24 44 80 / 21%); }
.number-source :is(header, footer, main, nav, section, div) { min-width: 0; box-sizing: border-box; }
header { display: grid; grid-template-columns: 1fr auto 1fr; align-items: center; padding: 9px 14px; flex: none; border-bottom: var(--rule); }
.back { justify-self: start; padding: 0 8px; }
.close { justify-self: end; padding: 0 9px; }
h2, h3, p { margin: 0; }
h2, .method, .file strong, h3 { color: var(--ink); font-weight: 700; }
h2 { display: flex; gap: 8px; align-items: center; font-size: 19px; }
h2 svg, .summary b { color: var(--accent); }
main { flex: 1; min-height: 0; display: flex; flex-direction: column; padding: 20px 24px 12px; gap: 12px; overflow: auto; overscroll-behavior: contain; }
main > * { flex-shrink: 0; }
.summary { display: grid; padding: 14px 18px; border-radius: 12px; background: linear-gradient(112deg, var(--tint), var(--surface-2)); gap: 2px; }
.summary b { font-size: 30px; font-weight: 800; line-height: 1.3; font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
.summary span, .section-head span, .note, .metadata { font-size: 13px; color: var(--ink-soft); }
.table-tabs { display: grid; grid-template-columns: repeat(2, 1fr); border-radius: 10px; background: var(--surface-3); padding: 3px; }
.table-tabs button { border: none; font: inherit; color: var(--ink); background: transparent; min-height: 42px; cursor: pointer; border-radius: 8px; }
.table-tabs button[aria-pressed=true] { color: white; background: var(--accent); font-weight: 700; }
.method { overflow-wrap: anywhere; }
.metadata { border: var(--rule); border-radius: 10px; overflow-wrap: anywhere; overflow: hidden; padding-bottom: 6px; }
.metadata div { display: flex; gap: 8px; padding: 4px 12px; align-items: start; }
.metadata svg { flex: none; margin-top: 2px; }
.metadata .file { align-items: center; color: var(--ink); background: var(--surface-2); padding-block: 10px; margin-bottom: 5px; }
.file svg { color: var(--success, #15825a); }
.file span { margin-left: auto; padding: 2px 7px; flex: none; background: var(--tint); border-radius: 6px; font-weight: 600; color: var(--accent); }
.section-head, nav, footer { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.section-head { margin-top: 4px; }
.section-head .ui-button { margin-left: auto; }
h3 { font-size: 17px; }
nav { justify-content: center; color: var(--ink-soft); }
.table-box { flex: 1 0 185px; min-height: 185px; overflow: auto; border: var(--rule); border-radius: 9px; }
table { border-spacing: 0; width: 100%; font-size: 13px; font-variant-numeric: tabular-nums; }
th, td { padding: 8px; text-align: left; white-space: nowrap; border-bottom: var(--rule); }
th { font-weight: 600; }
thead th { position: sticky; top: 0; z-index: 1; background: var(--surface-3); }
tbody th { position: sticky; left: 0; color: var(--ink-soft); background: var(--surface-1); }
thead th:first-child { left: 0; z-index: 2; }
tr:last-child :is(td, th) { border-bottom: 0; }
.amount { text-align: right; }
.full tr.included > *, td.highlight { background: var(--tint); }
td.highlight { color: var(--accent); font-weight: 700; }
.full td.highlight { background: color-mix(in srgb, var(--accent) 16%, var(--surface-1)); }
.full tr.located > * { box-shadow: inset 0 2px var(--accent), inset 0 -2px var(--accent); }
.full tr.located th { color: white; background: var(--accent); }
.empty { padding: 20px; color: var(--ink-soft); display: grid; gap: 12px; justify-items: start; }
footer { border-top: var(--rule); padding: 12px 24px max(12px, env(safe-area-inset-bottom)); justify-content: end; }
footer p { flex: 0 0 100%; font-size: 13px; color: var(--ink-soft); }
footer .ui-button { min-width: 125px; }
@media (max-width: 600px) {
  header { padding: 5px 8px; }
  h2 { font-size: 17px; }
  .number-source { width: 100%; }
  main { padding: 12px; gap: 10px; }
  .summary { padding: 12px 14px; }
  .summary b { font-size: 26px; }
  .metadata div { padding-inline: 9px; }
  td, th { padding: 8px 5px; }
  footer { padding-inline: 12px; }
  footer .ui-button { flex: 1; min-width: 0; padding-inline: 4px; }
}
</style>
