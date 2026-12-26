import { onMounted, onUnmounted, ref, watch } from 'vue'
import { USER_KEY } from '../../lib/http'

export function useGraphShortcuts(origin) {
  const recent = ref([])
  const stars = ref([])
  const notice = ref('')
  const tab = ref('recent')
  let actor, key

  function restore() {
    try {
      actor = localStorage.getItem(USER_KEY)
      key = 'eb:relations:' + actor
      const saved = JSON.parse(actor && localStorage.getItem(key))
      const safe = items => Array.isArray(items)
        ? items.filter(item => /^[a-f0-9]{64}$/.test(item?.bookmark) && typeof item.kind === 'string') : []
      recent.value = safe(saved?.recent).slice(0, 20)
      stars.value = safe(saved?.stars).slice(0, 50)
    } catch {
      notice.value = '暂时无法读取本机记录。'
    }
  }
  restore()
  function save() {
    try {
      if (!actor || actor !== localStorage.getItem(USER_KEY)) throw Error()
      localStorage.setItem(key, JSON.stringify({ recent: recent.value, stars: stars.value }))
      notice.value = ''
    } catch {
      notice.value = '浏览器未能保存，记录仅在当前页面有效。'
    }
  }
  const saved = node => stars.value.some(item => item.bookmark === node.bookmark)
  const entry = node => ({ kind: node.kind, bookmark: node.bookmark, at: Date.now() })
  function toggle(node) {
    if (!node.bookmark) return
    if (saved(node)) stars.value = stars.value.filter(item => item.bookmark !== node.bookmark)
    else if (stars.value.length < 50) stars.value.unshift(entry(node))
    else {
      notice.value = '本机已关注 50 项，请先取消一项关注。'
      return
    }
    save()
  }
  watch(origin, node => {
    if (!node?.bookmark) return
    recent.value = [entry(node), ...recent.value.filter(item => item.bookmark !== node.bookmark)].slice(0, 20)
    save()
  })
  const sync = event => { if (event.key === key || event.key === USER_KEY || !event.key) restore() }
  onMounted(() => window.addEventListener('storage', sync))
  onUnmounted(() => window.removeEventListener('storage', sync))
  return { recent, stars, notice, tab, saved, toggle }
}
