<script setup>
import { nextTick, shallowRef, useTemplateRef, watch } from 'vue'
import { UiButton, UiEmptyState, UiErrorState, UiLoadingState } from '../ui'
import { useRouter } from 'vue-router'
import { Star } from 'lucide-vue-next'
import { useGraphShortcuts } from './useGraphShortcuts'
import GraphHome from './GraphHome.vue'
import GraphSummary from './GraphSummary.vue'
import ProjectGraphSearch from './ProjectGraphSearch.vue'
import ProjectGraphCanvas from './ProjectGraphCanvas.vue'
import ProjectGraphList from './ProjectGraphList.vue'
import ProjectGraphDetails from './ProjectGraphDetails.vue'
import GraphSourceLink from './GraphSourceLink.vue'
import { useProjectGraph } from '../../composables/useProjectGraph'
import { usePageReturn } from '../../composables/usePageReturn'
import { useWorkspaceAccess } from '../../composables/useWorkspaceAccess'
import { projectGraphKinds, projectGraphRelationLabel, projectGraphVersionLabel } from '../../lib/project-graph'

const access = useWorkspaceAccess()
const {
  query, kind, matches, searchOffset, searchBusy, searchFailed, submittedSearch, search, cancelSearch, direction, relation, view,
  origin, nodes, nodesByKey, edges, relations, rootPage, pages, graphBusy, graphEmpty,
  rootError, restoring, branch, selected, selectedNode, selectedEdge, layoutReset,
  pin, setDirection, setRelation, refreshOrigin, reset, expand, retryBranch, select, collapse, canCollapse,
} = useProjectGraph()

const router = useRouter()
const { recent, stars, notice, tab, saved, toggle } = useGraphShortcuts(origin)
const homeFilter = shallowRef({})
const shortcutFilter = shallowRef({})
const fromOverview = router?.currentRoute?.value?.query?.from === 'overview'
if (router?.currentRoute?.value?.query?.tab === 'stars') tab.value = 'stars'
const views = { overview:'概览', timeline:'时间线', impact:'影响', graph:'关系图', list:'清单' }
async function home() {
  cancelSearch()
  searchOpen.value = false
  pendingOrigin.value = ''
  await router.push({ name: 'project-graph' })
}
const directions = [
  ['both', '全部'],
  ['upstream', '看来源'],
  ['downstream', '看谁在用'],
]
const searchPanel = useTemplateRef('searchPanel')
const detailPanel = useTemplateRef('detailPanel')
const fullPanel = useTemplateRef('fullPanel')
const fullscreen = shallowRef(false)
function openFullscreen() {
  fullPanel.value?.showModal()
  fullscreen.value = true
}
function closeFullscreen() {
  fullscreen.value = false
  fullPanel.value?.close()
}
watch([origin, view], () => { if (fullscreen.value) closeFullscreen() })
const originHeading = useTemplateRef('originHeading')
const searchOpen = shallowRef(false)
const pendingOrigin = shallowRef('')
let focusOriginAfterLoad = false

function startSearch() {
  searchOpen.value = true
  return search()
}

function changeOrigin() {
  searchOpen.value = true
  if (!matches.value.length && submittedSearch.value && !searchBusy.value) search(false, true)
  searchPanel.value?.focusSearch()
}

usePageReturn(() => {
  // A document, table or rule may have been withdrawn in another tab.
  searchPanel.value?.closeSuggestions()
  if (submittedSearch.value) search(false, true)
  if (origin.value || graphBusy.value) refreshOrigin(true)
})

function openSuggestion(node) {
  choose(node)
  search()
}

async function restoreOrigin() {
  cancelSearch()
  searchOpen.value = false
  if (!origin.value) return home()
  await nextTick()
  originHeading.value?.focus()
}

async function choose(node) {
  if (origin.value?.key === node.key) return restoreOrigin()
  cancelSearch()
  pendingOrigin.value = node.label
  focusOriginAfterLoad = true
  searchOpen.value = false
  await pin(node)
}

watch(origin, async (node) => {
  if (!node) return
  pendingOrigin.value = ''
  if (!focusOriginAfterLoad || searchOpen.value) return
  focusOriginAfterLoad = false
  if (!origin.value) return home()
  await nextTick()
  originHeading.value?.focus()
}, { flush: 'post' })

async function showDetails(type, key) {
  select(type, key)
  if (fullscreen.value) closeFullscreen()
  await nextTick()
  if (window.matchMedia('(max-width: 760px)').matches) {
    detailPanel.value?.scrollIntoView({ block: 'nearest' })
  }
}
</script>

<template>
  <section class="project-graph">
    <UiButton v-if="fromOverview && !origin" size="sm" variant="ghost" @click="router.push({ name: 'overview' })">返回工作台</UiButton>
    <header class="graph-intro">
      <p>输入项目或客户编号查关联，也可以核对报告和计算规则的来源。</p>
      <RouterLink v-if="access.canUpload || access.canReviewRelations" :to="{ name: 'graph' }"
        class="relation-entry" data-testid="relation-maintenance">
        {{ access.canReviewRelations ? '登记与复核关系' : '登记资料关系' }} <span aria-hidden="true">›</span>
      </RouterLink>
    </header>
    <ProjectGraphSearch ref="searchPanel" v-model:query="query" v-model:kind="kind"
      :matches="matches" :busy="searchBusy" :failed="searchFailed" :submitted="submittedSearch"
      :has-more="searchOffset !== null" :pinned="origin?.key" :open="searchOpen" :can-return="!!origin"
      @search="startSearch" @retry="search(false, true)" @more="search(true)" @pin="choose" @pick="openSuggestion" @return="restoreOrigin" />

    <p v-if="notice" role="status">{{ notice }}</p>
    <template v-if="!searchOpen">
    <UiLoadingState v-if="restoring" label="正在重新核对你展开过的关系…" dense />
    <UiLoadingState v-else-if="graphBusy && !origin" :label="pendingOrigin ? '正在读取「' + pendingOrigin + '」的关系…' : '正在读取关系…'" dense />
    <div v-else-if="rootError" class="graph-error">
      <UiErrorState :title="rootError" dense @retry="refreshOrigin()" />
      <UiButton v-if="submittedSearch" variant="secondary" label="返回搜索结果" size="sm" @click="changeOrigin" />
      <UiButton variant="secondary" label="返回关系首页" size="sm" @click="home" />
    </div>
    <GraphHome v-else-if="!origin" v-model="tab" v-model:filter="homeFilter" v-model:shortcut-filter="shortcutFilter" :recent="recent" :stars="stars" :saved="saved" @choose="choose" @toggle="toggle" />
    <template v-else>
      <header class="origin-bar">
        <div aria-label="已固定起点">
          <span class="origin-caption">当前查看</span>
          <h2 ref="originHeading" tabindex="-1">{{ origin.label }}</h2>
          <span class="origin-type">{{ projectGraphKinds[origin.kind] }}<template v-if="origin.version"> · {{ projectGraphVersionLabel(origin) }}</template></span>
        </div>
        <div class="origin-actions">
          <UiButton custom-layout v-if="origin.bookmark" class="bookmark" :aria-pressed="saved(origin)" @click="toggle(origin)">
            <Star :size="17" :fill="saved(origin) ? 'currentColor' : 'none'" />{{ saved(origin) ? '已关注' : '关注' }}
          </UiButton>
          <UiButton variant="secondary" label="返回关系首页" size="sm" @click="home" />
          <GraphSourceLink :href="origin.href">打开原页</GraphSourceLink>
          <UiButton variant="secondary" :label="submittedSearch ? '返回搜索结果' : '更换查看对象'" size="sm" @click="changeOrigin" />
        </div>
      </header>

      <div class="graph-workspace" :class="{ 'show-list': view !== 'graph' }">
        <div class="graph-stage">
          <div class="graph-toolbar">
            <div class="toolbar-buttons" role="group" aria-label="探索方向">
              <UiButton v-for="[value, label] in directions" :key="value" :label="label" size="sm"
                :variant="direction === value ? 'primary' : 'secondary'" :aria-pressed="direction === value"
                @click="setDirection(value)" />
            </div>
          </div>
          <div class="graph-tabs" role="group" aria-label="显示方式">
            <UiButton custom-layout v-for="(label, key) in views" :key="key" :aria-pressed="view === key" @click="view = key">{{ label }}</UiButton>
          </div>
          <GraphSummary v-if="!['graph','list'].includes(view)" :view="view" :nodes="nodes" :edges="edges"
            :origin="origin" @choose="choose" />
          <dialog ref="fullPanel" class="graph-full" aria-label="全屏关系图" @cancel.prevent="closeFullscreen">
            <div class="full-head">
              <strong>{{ origin.label }}</strong>
              <UiButton variant="secondary" label="退出全屏" @click="closeFullscreen" />
            </div>
          </dialog>
          <Teleport :to="fullPanel || 'body'" :disabled="!fullscreen">
            <ProjectGraphCanvas v-if="!graphEmpty" v-show="view === 'graph'" :origin="origin" :nodes="nodes" :edges="edges"
              :selection="selected" :reset-count="layoutReset" :fullscreen="fullscreen" @fullscreen="openFullscreen" @select="showDetails" />
          </Teleport>
          <ProjectGraphList v-if="!graphEmpty" v-show="view === 'list'" :origin="origin" :nodes="nodes" :edges="edges"
            :pages="pages" :busy="graphBusy" :branch="branch" @collapse="collapse" @expand="expand" />
          <UiEmptyState v-else-if="['graph','list'].includes(view)" dense
            :title="direction === 'upstream' ? '没有可查看的来源' : direction === 'downstream' ? '没有可查看的使用记录' : '没有可查看的直接关系'"
            :description="origin.href ? '可以打开原页，或换一个方向查看。' : '可以换一个方向，或搜索其他资料。'" />

          <div v-if="relations.size || relation || rootPage != null || pages.size > 1 || selected" class="graph-actions">
            <label v-if="relations.size || relation">关系类型
              <select aria-label="关系类型" :value="relation" @change="setRelation($event.target.value)">
                <option value="">全部关系</option>
                <option v-for="[key, label] in relations" :key="key" :value="key">{{ projectGraphRelationLabel(key, label) }}</option>
              </select>
            </label>
            <UiButton v-if="rootPage != null" variant="secondary" size="sm" label="加载更多关系"
              :loading="graphBusy" @click="expand(origin)" />
            <UiButton v-if="relation || pages.size > 1 || selected" variant="ghost" size="sm" label="回到起点" @click="reset" />
          </div>
          <div v-if="branch" class="branch-status">
            <UiButton v-if="canCollapse && (view === 'graph' || branch.focus?.key === origin.key || branch.state !== 'loaded')" variant="secondary" size="sm" label="收起上次展开" :disabled="graphBusy" @click="collapse" />
            <template v-if="branch.state === 'failed'">
              <p class="graph-note" role="alert">关系加载失败，当前已展开的关系仍可查看。</p>
              <UiButton variant="secondary" label="重试加载关系" size="sm" @click="retryBranch" />
            </template>
            <p v-else class="graph-note" role="status">
              <template v-if="branch.state === 'loading'">正在展开「{{ branch.focus.label }}」的关系…</template>
              <template v-else-if="branch.state === 'unavailable'">部分关系已不可查看，已重新读取当前结果。</template>
              <template v-else-if="branch.state === 'partial'">已恢复前 12 次展开，其他关系可以继续展开查看。</template>
              <template v-else-if="branch.count">已展开 {{ branch.count }} 条新关系。</template>
              <template v-else>没有更多可查看的关系。</template>
            </p>
          </div>
        </div>

        <aside v-if="view === 'graph'" ref="detailPanel" class="graph-inspector" aria-label="详情">
          <ProjectGraphDetails :node="selectedNode || origin" :edge="selectedEdge" :nodes="nodesByKey"
            :can-expand="!!selectedNode && selectedNode.key !== origin.key && pages.get(selectedNode.key) !== null"
            :busy="graphBusy" @expand="expand(selectedNode)" />
        </aside>
      </div>
    </template>
    </template>
  </section>
</template>

<style scoped>
.project-graph {
  --graph-border: var(--border-1, #d8e2ed);
  --graph-surface: var(--surface-1, #fff);
  --graph-wash: var(--surface-2, #f2f6fc);
  --graph-ink: var(--text, #182b43);
  --graph-muted: var(--muted, #4c637d);
  --graph-accent: var(--accent, #2256ba);
  display: grid; gap: 14px; min-width: 0; color: var(--graph-ink);
}
.bookmark { display:inline-flex; align-items:center; gap:6px; cursor:pointer; min-height:44px; padding:0 12px; border:1px solid var(--graph-border); border-radius:9px; background:var(--graph-surface); font-weight:650; color:var(--graph-muted) }
.bookmark[aria-pressed=true] { color:#895900; background:#fff5db; border-color:#f9e4a5 }
.project-graph :deep(.graph-tabs) { display:flex; gap:30px; padding:0 24px; border-bottom:1px solid var(--graph-border) }
.project-graph :deep(.graph-tabs button) { min-height:56px; background:transparent; color:inherit; font:inherit; font-weight:650; cursor:pointer; border:0; border-bottom:3px solid transparent; padding:3px 3px 0 }
.project-graph :deep(.graph-tabs button[aria-pressed=true]) { color:var(--graph-accent); border-color:currentColor }
@media(max-width:760px) {
  .project-graph :deep(.graph-tabs) { gap:0; padding:0 6px }
  .project-graph :deep(.graph-tabs button) { flex:1; font-size:14px; padding-inline:0; min-height:48px }
}
.graph-full { box-sizing:border-box; position:fixed; inset:0; margin:0; width:100vw; height:100dvh; max-width:none; max-height:none; padding:env(safe-area-inset-top) 0 env(safe-area-inset-bottom); color:var(--graph-ink); background:var(--graph-surface); border:0; overflow:hidden }
.graph-full[open] { display:grid; grid-template-rows:auto minmax(0,1fr) }
.full-head { display:flex; align-items:center; justify-content:space-between; gap:10px; padding:8px 12px }
.full-head strong { overflow:hidden; white-space:nowrap; text-overflow:ellipsis }
.full-head .ui-button { flex:none; min-height:44px }
.graph-intro { display: flex; justify-content: space-between; align-items: center; gap: 14px; }
.graph-intro p { margin: 0; color: var(--graph-muted); }
.relation-entry {
  display: inline-flex; align-items: center; gap: 8px; justify-content: center; color: var(--graph-accent);
  font-size: 14px; font-weight: 600; padding: 9px 14px; border: 1px solid var(--graph-border);
  background: var(--graph-surface); border-radius: 10px; text-decoration: none; flex-shrink: 0;
}
.relation-entry:hover { background: var(--graph-wash); }
.relation-entry span { font-size: 19px; line-height: 1; }
.origin-bar, .graph-stage, .graph-inspector {
  min-width: 0; background: var(--graph-surface); border: 1px solid var(--graph-border); border-radius: 12px;
}
.origin-bar, .origin-actions, .toolbar-buttons, .graph-actions, .graph-actions label {
  display: flex; align-items: center; flex-wrap: wrap; gap: 8px 12px;
}
.origin-bar { justify-content: space-between; gap: 8px 14px; padding: 13px 16px; }
.origin-bar h2 { display: block; margin: 0; scroll-margin-block: 120px 80px; font-size: clamp(18px, 2vw, 23px); line-height: 1.4; overflow-wrap: anywhere; }
.origin-caption, .origin-type, .graph-note { color: var(--graph-muted); font-size: 13px; }
.origin-type { font-weight: 650; color: var(--graph-accent); overflow-wrap: anywhere; }
.graph-workspace { display: grid; grid-template-columns: minmax(0, 1fr) minmax(230px, .35fr); gap: 14px; align-items: start; }
.graph-workspace.show-list { grid-template-columns: minmax(0, 1fr); }
.graph-toolbar, .graph-actions, .branch-status { display: flex; justify-content: space-between; flex-wrap: wrap; gap: 8px; padding: 10px 12px; }
.graph-toolbar { border-bottom: 1px solid var(--graph-border); }
.graph-actions { justify-content: flex-start; color: var(--graph-muted); font-size: 13px; border-top: 1px solid var(--graph-border); }
.graph-actions select { min-width: 0; max-width: 100%; min-height: 38px; font: inherit; color: var(--graph-ink); background: var(--graph-surface); border: 1px solid var(--graph-border); border-radius: 7px; padding: 4px 6px; }
.branch-status { justify-content: flex-start; align-items: center; border-top: 1px solid var(--graph-border); }
.graph-error { display: grid; gap: 8px; justify-items: start; }
.graph-note { margin: 0; }
.toolbar-buttons { gap: 4px; }
.graph-stage > :deep(.ui-empty-state), .graph-stage > :deep(.graph-list) { padding: 12px; }
@media (max-width: 1120px) {
  .graph-workspace { grid-template-columns: minmax(0, 1fr); }
}
@media (max-width: 760px) {
  .project-graph { gap: 10px; }
  .graph-intro { justify-content: flex-end; }
  .graph-intro p { display: none; }
  .graph-intro:empty { display:none }
  .relation-entry { min-height: 44px; }
  .origin-bar { padding: 10px 12px; }
  .origin-actions { gap:6px }
  .graph-toolbar, .graph-actions { padding: 8px; }
  .project-graph :deep(.ui-button) { min-height: 44px; }
  .graph-inspector { scroll-margin-block: 14px 78px; }
}
</style>
