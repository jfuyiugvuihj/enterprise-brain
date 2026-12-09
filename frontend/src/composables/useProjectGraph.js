import { computed, onMounted, onScopeDispose, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { http } from '../lib/http'
import { projectGraphKinds, projectGraphLocation } from '../lib/project-graph'

const DIRECTIONS = new Set(['both', 'upstream', 'downstream'])
const SEARCH_LIMIT = 30
const GRAPH_LIMIT = 40

export function useProjectGraph() {
  const route = useRoute()
  const router = useRouter()
  const query = shallowRef('')
  const kind = shallowRef('')
  const matches = shallowRef([])
  const searchOffset = shallowRef(null)
  const searchBusy = shallowRef(false)
  const searchFailed = shallowRef(false)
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
  const branchError = shallowRef('')
  const selected = shallowRef(null)
  const layoutReset = shallowRef(0)
  let searchRequest
  let graphRequest
  let searchParams = {}

  const nodesByKey = computed(() => new Map(nodes.value.map(node => [node.key, node])))
  const graphEmpty = computed(() => origin.value && !edges.value.length)
  const selectedNode = computed(() => selected.value?.type === 'node' ? nodesByKey.value.get(selected.value.key) : null)
  const selectedEdge = computed(() => selected.value?.type === 'edge' ? edges.value.find(edge => edge.key === selected.value.key) : null)
  const rootPage = computed(() => origin.value && pages.value.get(origin.value.key))

  async function search(more = false) {
    searchRequest?.abort()
    const request = searchRequest = new AbortController()
    searchBusy.value = true
    searchFailed.value = false
    const offset = more ? searchOffset.value : 0
    if (!more) {
      searchParams = { q: query.value.trim(), kind: kind.value }
      matches.value = []
      searchOffset.value = null
    }
    try {
      const { data } = await http.get('/project-graph/nodes', {
        params: { ...searchParams, offset, limit: SEARCH_LIMIT }, signal: request.signal,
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
    branchError.value = ''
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
    branchError.value = ''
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
      edges.value = mergeByKey(edges.value, data.edges)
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
      } else {
        branchError.value = '没有读取到更多关系，请重试。'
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
    router.push(projectGraphLocation(node.kind, node.id, node.version, direction.value, view.value))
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
  onMounted(() => search())
  onScopeDispose(() => {
    searchRequest?.abort()
    graphRequest?.abort()
  })

  return {
    query, kind, matches, searchOffset, searchBusy, searchFailed, search, direction, relation, view,
    origin, nodes, nodesByKey, edges, relations, rootPage, pages, graphBusy, graphEmpty,
    rootError, branchError, selected, selectedNode, selectedEdge, layoutReset,
    pin, setDirection, setRelation, refreshOrigin, reset, expand, select,
  }
}

function mergeByKey(previous, incoming) {
  const merged = new Map(previous.map(item => [item.key, item]))
  for (const item of incoming) merged.set(item.key, item)
  return [...merged.values()]
}
