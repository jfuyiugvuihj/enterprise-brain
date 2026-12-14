<script setup>
import { nextTick, shallowRef, useTemplateRef, watch } from 'vue'
import { UiButton, UiEmptyState, UiErrorState, UiLoadingState } from '../ui'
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
  rootError, branch, selected, selectedNode, selectedEdge, layoutReset,
  pin, setDirection, setRelation, refreshOrigin, reset, expand, retryBranch, select,
} = useProjectGraph()

const directions = [
  ['both', '全部'],
  ['upstream', '看来源'],
  ['downstream', '看谁在用'],
]
const searchPanel = useTemplateRef('searchPanel')
const detailPanel = useTemplateRef('detailPanel')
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
  await nextTick()
  originHeading.value?.focus()
}, { flush: 'post' })

async function showDetails(type, key) {
  select(type, key)
  await nextTick()
  if (window.matchMedia('(max-width: 760px)').matches) {
    detailPanel.value?.scrollIntoView({ block: 'nearest' })
  }
}
</script>

<template>
  <section class="project-graph">
    <header class="graph-intro">
      <p>查一份资料、报告或计算规则从哪来，又被用在哪。</p>
      <RouterLink v-if="access.canUpload || access.canReviewRelations" :to="{ name: 'graph' }"
        class="relation-entry" data-testid="relation-maintenance">
        {{ access.canReviewRelations ? '登记与复核关系' : '登记资料关系' }} <span aria-hidden="true">›</span>
      </RouterLink>
    </header>
    <ProjectGraphSearch ref="searchPanel" v-model:query="query" v-model:kind="kind"
      :matches="matches" :busy="searchBusy" :failed="searchFailed" :submitted="submittedSearch"
      :has-more="searchOffset !== null" :pinned="origin?.key" :open="searchOpen" :can-return="!!origin"
      @search="startSearch" @retry="search(false, true)" @more="search(true)" @pin="choose" @pick="openSuggestion" @return="restoreOrigin" />

    <template v-if="!searchOpen">
    <UiLoadingState v-if="graphBusy && !origin" :label="pendingOrigin ? '正在读取「' + pendingOrigin + '」的关系…' : '正在读取关系…'" dense />
    <div v-else-if="rootError" class="graph-error">
      <UiErrorState :title="rootError" dense @retry="refreshOrigin()" />
      <UiButton v-if="submittedSearch" variant="secondary" label="返回搜索结果" size="sm" @click="changeOrigin" />
    </div>
    <UiEmptyState v-else-if="!origin" title="先找一份资料或报告"
      description="输入名称或编号，也可以从报告和告警详情直接打开关系图。" />
    <template v-else>
      <header class="origin-bar">
        <div aria-label="已固定起点">
          <span class="origin-caption">当前查看</span>
          <h2 ref="originHeading" tabindex="-1">{{ origin.label }}</h2>
          <span class="origin-type">{{ projectGraphKinds[origin.kind] }}<template v-if="origin.version"> · {{ projectGraphVersionLabel(origin) }}</template></span>
        </div>
        <div class="origin-actions">
          <GraphSourceLink :href="origin.href">打开原页</GraphSourceLink>
          <UiButton variant="secondary" :label="submittedSearch ? '返回搜索结果' : '更换查看对象'" size="sm" @click="changeOrigin" />
        </div>
      </header>

      <div class="graph-workspace" :class="{ 'show-list': view === 'list' }">
        <div class="graph-stage">
          <div class="graph-toolbar">
            <div class="toolbar-buttons" role="group" aria-label="探索方向">
              <UiButton v-for="[value, label] in directions" :key="value" :label="label" size="sm"
                :variant="direction === value ? 'primary' : 'secondary'" :aria-pressed="direction === value"
                @click="setDirection(value)" />
            </div>
            <div class="toolbar-buttons" role="group" aria-label="显示方式">
              <UiButton :variant="view === 'graph' ? 'secondary' : 'ghost'" size="sm" label="关系图"
                :aria-pressed="view === 'graph'" @click="view = 'graph'" />
              <UiButton :variant="view === 'list' ? 'secondary' : 'ghost'" size="sm" label="清单"
                :aria-pressed="view === 'list'" @click="view = 'list'" />
            </div>
          </div>
          <ProjectGraphCanvas v-if="view === 'graph' && !graphEmpty" :origin="origin" :nodes="nodes" :edges="edges"
            :selection="selected" :reset-count="layoutReset" @select="showDetails" />
          <ProjectGraphList v-else-if="view === 'list'" :origin="origin" :nodes="nodes" :edges="edges"
            :pages="pages" :busy="graphBusy" @expand="expand" />
          <UiEmptyState v-else dense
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
            <template v-if="branch.state === 'failed'">
              <p class="graph-note" role="alert">关系加载失败，当前已展开的关系仍可查看。</p>
              <UiButton variant="secondary" label="重试加载关系" size="sm" @click="retryBranch" />
            </template>
            <p v-else class="graph-note" role="status">
              <template v-if="branch.state === 'loading'">正在展开「{{ branch.focus.label }}」的关系…</template>
              <template v-else-if="branch.state === 'unavailable'">部分关系已不可查看，已重新读取当前结果。</template>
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
  .relation-entry { min-height: 44px; }
  .origin-bar { padding: 10px 12px; }
  .graph-toolbar, .graph-actions { padding: 8px; }
  .project-graph :deep(.ui-button) { min-height: 44px; }
  .graph-inspector { scroll-margin-block: 14px 78px; }
}
</style>
