<script setup>
import { UiButton, UiEmptyState, UiErrorState, UiLoadingState } from '../ui'
import ProjectGraphSearch from './ProjectGraphSearch.vue'
import ProjectGraphCanvas from './ProjectGraphCanvas.vue'
import ProjectGraphList from './ProjectGraphList.vue'
import GraphSourceLink from './GraphSourceLink.vue'
import { useProjectGraph } from '../../composables/useProjectGraph'
import { projectGraphNodeLabel } from '../../lib/project-graph'

const {
  query, kind, matches, searchOffset, searchBusy, searchFailed, search, direction, relation, view,
  origin, nodes, nodesByKey, edges, relations, rootPage, pages, graphBusy, graphEmpty,
  rootError, branchError, selected, selectedNode, selectedEdge, layoutReset,
  pin, setDirection, setRelation, refreshOrigin, reset, expand, select,
} = useProjectGraph()
</script>

<template>
  <section class="project-graph">
    <ProjectGraphSearch v-model:query="query" v-model:kind="kind" :matches="matches" :busy="searchBusy"
      :failed="searchFailed" :has-more="searchOffset !== null" :pinned="origin?.key"
      @search="search()" @more="search(true)" @pin="pin" />
    <div class="project-graph-workspace">
      <UiLoadingState v-if="graphBusy && !origin" label="正在读取关系…" dense />
      <UiErrorState v-else-if="rootError" :title="rootError" dense @retry="refreshOrigin()" />
      <UiEmptyState v-else-if="!origin" title="选择一个对象开始探索" description="从搜索结果打开资料、口径、报告或其他对象。" />
      <template v-else>
        <div class="origin-bar">
          <div aria-label="已固定起点">
            <span class="origin-label">探索起点</span>
            <strong>{{ projectGraphNodeLabel(origin) }}</strong>
          </div>
          <div class="origin-actions">
            <GraphSourceLink :href="origin.href">打开起点原页</GraphSourceLink>
            <UiButton variant="secondary" label="回到起点" size="sm" @click="reset" />
          </div>
        </div>
        <div class="graph-toolbar">
          <label>探索方向
            <select aria-label="探索方向" :value="direction" @change="setDirection($event.target.value)">
              <option value="both">全部方向</option>
              <option value="upstream">上游依据</option>
              <option value="downstream">下游影响</option>
            </select>
          </label>
          <label>关系类型
            <select aria-label="关系类型" :value="relation" @change="setRelation($event.target.value)">
              <option value="">全部关系</option>
              <option v-for="[key, label] in relations" :key="key" :value="key">{{ label }}</option>
            </select>
          </label>
          <div class="view-switch" role="group" aria-label="呈现方式">
            <UiButton :variant="view === 'graph' ? 'primary' : 'secondary'" size="sm" label="关系图" :aria-pressed="view === 'graph'" @click="view = 'graph'" />
            <UiButton :variant="view === 'list' ? 'primary' : 'secondary'" size="sm"
              :label="direction === 'downstream' ? '影响清单' : direction === 'upstream' ? '依据清单' : '关系清单'"
              :aria-pressed="view === 'list'" @click="view = 'list'" />
          </div>
        </div>
        <ProjectGraphCanvas v-if="view === 'graph'" :origin="origin" :nodes="nodes" :edges="edges"
          :selection="selected" :reset-count="layoutReset" @select="select" />
        <ProjectGraphList v-else :origin="origin" :nodes="nodes" :edges="edges" :pages="pages" :busy="graphBusy" @expand="expand" />
        <p v-if="view === 'graph' && graphEmpty" class="graph-note" role="status">当前条件下没有可查看的关系。</p>
        <p v-if="branchError" class="graph-note" role="alert">{{ branchError }}</p>
        <p v-if="graphBusy" class="graph-note" role="status">正在读取更多关系…</p>
        <div v-if="view === 'graph' && (selectedNode || selectedEdge)" class="graph-detail" aria-live="polite">
          <template v-if="selectedNode">
            <strong>{{ projectGraphNodeLabel(selectedNode) }}</strong>
            <div class="origin-actions">
              <GraphSourceLink :href="selectedNode.href">打开原页</GraphSourceLink>
              <UiButton v-if="pages.get(selectedNode.key) !== null" variant="secondary" size="sm"
                :label="pages.has(selectedNode.key) ? '更多关系' : '展开 ' + selectedNode.label" :disabled="graphBusy"
                @click="expand(selectedNode)" />
            </div>
          </template>
          <template v-else>
            <strong>{{ nodesByKey.get(selectedEdge.source)?.label }} · {{ selectedEdge.label }} → {{ nodesByKey.get(selectedEdge.target)?.label }}</strong>
            <p v-if="selectedEdge.evidence?.text">{{ selectedEdge.evidence.text }}</p>
            <GraphSourceLink :href="selectedEdge.evidence?.href">查看依据原文</GraphSourceLink>
          </template>
        </div>
        <UiButton v-if="rootPage != null" variant="secondary" size="sm" label="更多起点关系" :loading="graphBusy" @click="expand(origin)" />
      </template>
    </div>
  </section>
</template>

<style scoped>
.project-graph {
  display: grid; grid-template-columns: minmax(180px, 230px) minmax(0, 1fr);
  gap: 18px; align-items: start; color: var(--legacy-ink-strong);
}
.project-graph-workspace { display: grid; gap: 12px; min-width: 0; justify-items: stretch; }
.origin-bar, .graph-toolbar, .origin-actions, .view-switch { display: flex; align-items: center; gap: 8px 12px; flex-wrap: wrap; }
.origin-bar, .graph-detail { padding: 10px 12px; border: 1px solid var(--legacy-fill-cool); border-radius: 10px; background: var(--legacy-paper); overflow-wrap: anywhere; }
.origin-bar { justify-content: space-between; }
.origin-bar strong, .origin-label { display: block; }
.origin-label { font-size: 12px; color: var(--legacy-ink-soft); margin-bottom: 3px; }
.graph-toolbar label { display: grid; gap: 4px; min-width: 0; font-size: 13px; font-weight: 650; color: var(--legacy-ink-soft); }
.graph-toolbar select {
  min-width: 0; min-height: 36px; padding: 6px 9px; font: inherit; color: var(--legacy-ink-strong);
  background: var(--legacy-paper); border: 1px solid var(--legacy-fill-cool); border-radius: 8px;
}
.view-switch { align-self: end; margin-inline-start: auto; }
.graph-note, .graph-detail p { margin: 0; color: var(--legacy-ink-soft); }
.graph-detail { display: grid; gap: 6px; }
.project-graph-workspace > .ui-button { justify-self: start; }
@media (max-width: 800px) {
  .project-graph { grid-template-columns: minmax(0, 1fr); }
}
@media (max-width: 520px) {
  .graph-toolbar { align-items: start; }
  .graph-toolbar label { flex: 1 1 0; }
  .view-switch { flex: 1 0 100%; margin-inline-start: 0; }
}
</style>
