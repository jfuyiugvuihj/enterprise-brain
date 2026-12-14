import { computed, onMounted, onScopeDispose, shallowRef, watch } from 'vue'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import { http, USER_KEY } from '../lib/http'
import { projectGraphKinds, projectGraphLocation } from '../lib/project-graph'

const DIRECTIONS = new Set(['both', 'upstream', 'downstream'])
const SEARCH_LIMIT = 20
const GRAPH_LIMIT = 8

export function useProjectGraph() {
  const route = useRoute()
  const router = useRouter()
  const query = shallowRef('')
  const kind = shallowRef('')
  const matches = shallowRef([])
  const searchOffset = shallowRef(null)
  const searchBusy = shallowRef(false)
  const searchFailed = shallowRef(false)
  const submittedSearch = shallowRef(null)
  const direction = shallowRef('both')
  const relation = shallowRef('')
  const view = shallowRef('graph')
  const origin = shallowRef(null)
  const nodes = shallowRef([])
  const edges = shallowRef([])
  const relations = shallowRef(new Map())
  const pages = shallowRef(new Map())
  const graphBusy = shallowRef(false)
  const rootError = shallowRef('')
  const branch = shallowRef(null)
  const selected = shallowRef(null)
  const layoutReset = shallowRef(0)
  let searchRequest
  let graphRequest

  const nodesByKey = computed(() => new Map(nodes.value.map(node => [node.key, node])))
  const graphEmpty = computed(() => origin.value && !edges.value.length)
  const selectedNode = computed(() => selected.value?.type === 'node' ? nodesByKey.value.get(selected.value.key) : null)
  const selectedEdge = computed(() => selected.value?.type === 'edge' ? edges.value.find(edge => edge.key === selected.value.key) : null)
  const rootPage = computed(() => origin.value && pages.value.get(origin.value.key))

  // Keep the submitted filter on this history entry only. Never carry the
  // previous response across a return from the source or an account switch.
  let actor
  onMounted(() => {
    try { actor = localStorage.getItem(USER_KEY) } catch { return }
    const previous = router.options?.history?.state?.graphSearch
    if (!actor || previous?.actor !== actor || !routeOrigin()) return
    if (typeof previous.q !== 'string' || (previous.kind && !Object.hasOwn(projectGraphKinds, previous.kind))) return
    query.value = previous.q
    kind.value = previous.kind || ''
    submittedSearch.value = { q: query.value, kind: kind.value }
    if (previous.view === 'list') view.value = 'list'
  })
  onBeforeRouteLeave(() => {
    if (!actor || !routeOrigin() || window.history.state?.current !== route.fullPath) return
    const graphSearch = submittedSearch.value ? { ...submittedSearch.value, actor, view: view.value } : null
    window.history.replaceState({ ...window.history.state, graphSearch }, '')
  })

  function cancelSearch() {
    searchRequest?.abort()
    if (searchBusy.value && !matches.value.length) submittedSearch.value = null
    searchBusy.value = false
  }

  async function search(more = false, retry = false) {
    if (more && (searchOffset.value == null || searchBusy.value)) return
    if (!more && !retry) submittedSearch.value = { q: query.value.trim(), kind: kind.value }
    if (!submittedSearch.value) return
    searchRequest?.abort()
    const request = searchRequest = new AbortController()
    searchBusy.value = true
    searchFailed.value = false
    const offset = more ? searchOffset.value : 0
    if (!more) {
      matches.value = []
      searchOffset.value = null
    }
    try {
      const { data } = await http.get('/project-graph/nodes', {
        params: { ...submittedSearch.value, offset, limit: SEARCH_LIMIT }, signal: request.signal,
      })
      if (request.signal.aborted) return
      matches.value = mergeByKey(more ? matches.value : [], data.nodes)
      searchOffset.value = data.next_offset
    } catch {
      if (!request.signal.aborted) searchFailed.value = true
    } finally {
      if (!request.signal.aborted) searchBusy.value = false
    }
  }

  function clearGraph(clearRelations = false) {
    graphRequest?.abort()
    graphBusy.value = false
    rootError.value = ''
    branch.value = null
    origin.value = null
    nodes.value = []
    edges.value = []
    pages.value = new Map()
    selected.value = null
    layoutReset.value += 1
    if (clearRelations) relations.value = new Map()
  }

  async function loadNeighborhood(focus, { root = false, offset = 0 } = {}) {
    graphRequest?.abort()
    const request = graphRequest = new AbortController()
    graphBusy.value = true
    if (!root) branch.value = { state: 'loading', focus, offset }
    try {
      const { data } = await http.get('/project-graph/neighborhood', {
        params: {
          kind: focus.kind, id: focus.id, version: focus.version,
          direction: direction.value, relation: relation.value || undefined,
          depth: 1, offset, limit: GRAPH_LIMIT,
        },
        signal: request.signal,
      })
      if (request.signal.aborted) return
      if (root) origin.value = data.focus
      nodes.value = mergeByKey(nodes.value, [data.focus, ...data.nodes])
      const previousCount = edges.value.length
      edges.value = mergeByKey(edges.value, data.edges)
      if (!root) branch.value = { state: 'loaded', count: edges.value.length - previousCount }
      pages.value = new Map(pages.value).set(data.focus.key, data.next_offset)
      const known = new Map(relations.value)
      for (const edge of data.edges) known.set(edge.relation, edge.label)
      relations.value = known
    } catch (error) {
      if (request.signal.aborted) return
      const unavailable = [403, 404].includes(error.response?.status)
      if (root) {
        rootError.value = unavailable
          ? '此对象不可用。请从搜索结果选择起点。'
          : '关系读取失败，请重试。'
      } else if (unavailable) {
        relation.value = ''
        refreshOrigin(true)
        branch.value = { state: 'unavailable' }
      } else {
        branch.value = { state: 'failed', focus, offset }
      }
    } finally {
      if (!request.signal.aborted) graphBusy.value = false
    }
  }

  function routeOrigin() {
    const { kind, id, version } = route?.query || {}
    if (typeof kind !== 'string' || !Object.hasOwn(projectGraphKinds, kind) || typeof id !== 'string' || !id) return null
    return { kind, id, version: typeof version === 'string' ? version : '' }
  }

  function refreshOrigin(clearRelations = false) {
    clearGraph(clearRelations)
    const focus = routeOrigin()
    if (focus) void loadNeighborhood(focus, { root: true })
  }

  function pin(node) {
    return router.push(projectGraphLocation(node.kind, node.id, node.version, direction.value, view.value))
  }

  function setDirection(value) {
    if (!DIRECTIONS.has(value)) return
    router.replace({ query: { ...route.query, direction: value } })
  }

  function setRelation(value) {
    relation.value = value
    refreshOrigin()
  }

  function reset() {
    setRelation('')
  }

  function expand(node) {
    if (graphBusy.value || pages.value.get(node.key) === null) return
    void loadNeighborhood(node, { offset: pages.value.get(node.key) ?? 0 })
  }

  function retryBranch() {
    const task = branch.value
    if (task?.state === 'failed' && !graphBusy.value) {
      void loadNeighborhood(task.focus, { offset: task.offset })
    }
  }

  function select(type, key) {
    selected.value = { type, key }
  }

  watch(() => [route?.query.kind, route?.query.id, route?.query.version, route?.query.direction], (next, previous) => {
    direction.value = DIRECTIONS.has(next[3]) ? next[3] : 'both'
    relation.value = ''
    const changedOrigin = !previous || next.slice(0, 3).some((value, index) => value !== previous[index])
    refreshOrigin(changedOrigin)
  }, { immediate: true })
  watch(() => route?.query.view, value => { view.value = value === 'list' ? 'list' : 'graph' }, { immediate: true })
  onScopeDispose(() => {
    searchRequest?.abort()
    graphRequest?.abort()
  })

  return {
    query, kind, matches, searchOffset, searchBusy, searchFailed, submittedSearch, search, cancelSearch, direction, relation, view,
    origin, nodes, nodesByKey, edges, relations, rootPage, pages, graphBusy, graphEmpty,
    rootError, branch, selected, selectedNode, selectedEdge, layoutReset,
    pin, setDirection, setRelation, refreshOrigin, reset, expand, retryBranch, select,
  }
}

function mergeByKey(previous, incoming) {
  const merged = new Map(previous.map(item => [item.key, item]))
  for (const item of incoming) merged.set(item.key, item)
  return [...merged.values()]
}
