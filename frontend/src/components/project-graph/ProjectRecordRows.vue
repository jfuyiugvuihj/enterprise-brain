<script setup>
import HistorySearch from '../ui/HistorySearch.vue'
import { ref, watch } from 'vue'
import { ChevronDown, ChevronUp } from 'lucide-vue-next'
import { http } from '../../lib/http'
import { usePageReturn } from '../../composables/usePageReturn'
import { useVisibleAccessReview } from '../../composables/useVisibleAccessReview'
import { UiButton } from '../ui'

const props = defineProps({
  project: { type:String, required:true },
  filename: { type:String, required:true },
  version: { type:String, required:true },
})
const expanded = ref(false)
const query = ref('')
const applied = ref('')
const chosen = ref(null)
function search(word, match = null) {
  query.value = applied.value = word
  chosen.value = match
  offset.value = 0
  if (!result.value || error.value) attempt.value++
}
watch(() => [props.filename, props.project, props.version], () => search(''))
async function read(project, filename, version, start, q, signal) {
  const { data } = await http.get('/data-files/'+encodeURIComponent(filename)+'/project-rows', {
    params:{ version_id:version, project, offset:start, q }, signal,
  })
  if (data.version_id !== version || data.project !== project || data.filename !== filename) throw Error('Changed')
  return data
}
async function suggest(q, signal) {
  const data = await read(props.project, props.filename, props.version, 0, q, signal)
  return data.rows.map((row, index) => {
    const cells = Object.entries(row).filter(([, v]) => v != null && String(v) !== props.project)
    const match = cells.find(([, v]) => String(v).toLowerCase().includes(q.toLowerCase().split(/\s+/)[0])) || cells[0]
    return { id: index, label: match ? match.join(' · ') : props.project, row,
      detail: cells.filter(c => c !== match).slice(0, 3).map(c => c.join(' ')).join(' · ') }
  })
}
const offset = ref(0)
const result = ref(null)
const error = ref('')
const checking = ref(false)
const attempt = ref(0)
const heading = ref(null)

function refresh() {
  if (expanded.value && !checking.value && result.value) attempt.value++
}
useVisibleAccessReview(() => expanded.value, refresh)
usePageReturn(refresh)

function changePage(next) {
  offset.value = next
  heading.value?.scrollIntoView({ block:'nearest' })
}
watch([expanded, offset, () => props.project, () => props.filename, () => props.version, attempt, applied],
  async ([open, start, project, filename, version], old, cleanup) => {
    if (!open || old[6] !== applied.value || old[1] !== start || old[2] !== project || old[3] !== filename || old[4] !== version) result.value = null
    error.value = ''
    if (!open) {
      offset.value = 0
      return
    }
    const controller = new AbortController()
    cleanup(() => controller.abort())
    checking.value = true
    try {
      const data = await read(project, filename, version, start, applied.value, controller.signal)
      if (controller.signal.aborted) return
      if (chosen.value && JSON.stringify(chosen.value.row) !== JSON.stringify(data.rows[chosen.value.id])) chosen.value = null
      if (start > 0 && !data.rows.length) {
        offset.value = 0
        return
      }
      result.value = data
    } catch (err) {
      if (controller.signal.aborted) return
      result.value = null
      error.value = [403,404].includes(err.response?.status) ? '这份资料已移除或当前无法查看。' : '暂时无法读取，请重试。'
    } finally {
      if (!controller.signal.aborted) checking.value = false
    }
  })
</script>

<template>
  <UiButton custom-layout type="button" ref="heading" class="toggle" :aria-expanded="expanded" @click="expanded = !expanded">
    {{ expanded ? '收起明细' : '查看项目明细' }}
    <component :is="expanded ? ChevronUp : ChevronDown" :size="16" />
  </UiButton>
  <div v-if="expanded" class="source">
    <HistorySearch v-model="query" label="搜索项目明细" placeholder="输入日期、金额或内容"
      :context="JSON.stringify([project, filename, version, attempt])" :suggest="suggest" :applied="applied"
      @search="search($event)" @select="search(query.trim(), $event)" />
    <div v-if="error" role="alert">{{ error }} <UiButton label="重试" variant="ghost" @click="attempt++" /></div>
    <p v-else-if="!result" role="status">正在读取项目明细…</p>
    <p v-else-if="!result.rows.length">{{ applied ? '没有匹配的明细，请换个关键词或清空。' : '这份表中没有你可以查看的对应记录。' }}</p>
    <template v-else>
      <strong>{{ project }} · {{ applied ? '“' + applied + '” 匹配 ' : '共 ' }}{{ result.total }} 条记录</strong>
      <UiButton v-if="chosen && result.total > 1" variant="ghost" label="查看全部匹配" @click="chosen = null" />
      <dl v-for="(row,index) in (chosen ? [result.rows[chosen.id]] : result.rows)" :key="offset + index">
        <template v-for="(value,key) in row" :key="key">
          <dt>{{ key }}</dt><dd>{{ value ?? '未填写' }}</dd>
        </template>
      </dl>
      <nav v-if="!chosen && (offset || result.next_offset != null)" aria-label="项目明细翻页">
        <UiButton label="上一页" :disabled="!offset" variant="secondary" @click="changePage(offset-10)" />
        <span>第 {{ 1 + offset / 10 }} 页</span>
        <UiButton label="下一页" :disabled="result.next_offset == null" variant="secondary" @click="changePage(result.next_offset)" />
      </nav>
    </template>
  </div>
</template>

<style scoped>
.toggle { display:inline-flex; align-items:center; gap:4px; background:none; color:var(--accent); border:0; font:inherit; font-weight:600; padding:0; cursor:pointer; min-height:44px }
.source { background:var(--surface-2,#f4f7fd); border-radius:10px; font-size:14px; line-height:1.6; padding:12px }
.source dl { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,2fr); gap:7px 10px; margin:12px 0 0; border-top:1px solid var(--border-1); padding-top:12px }
.source dt { color:var(--muted) }
.source dd { overflow-wrap:anywhere; margin:0; white-space:pre-wrap }
.source nav { display:flex; align-items:center; flex-wrap:wrap; justify-content:space-between; gap:6px; padding-top:12px }
</style>
