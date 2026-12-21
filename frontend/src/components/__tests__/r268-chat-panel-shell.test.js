/**
 * R268 · 判据⑥ · G15 / G20 / G17 反证钉：删会话两步、按钮接原语、屏名与路由名同源
 *
 * 三格一屏，各自的病灶（行号取本单基点 1142c27）：
 *   G15  ChatPanel.vue:448  删一条会话用的是浏览器原生 confirm —— 全站只剩两枚之一，与仓里
 *        已经有的那套两步内联确认（ArtifactList.vue:141 advanceDelete，DataPanel.vue:10 就是这么
 *        import 的）并存两套词汇。本件把这一格接到【那一套】上，不新建第三套。
 *   G20  ChatPanel.vue 里 10 枚裸 <button>（UiButton / UiDialog 原语早在树上），控件各写各的
 *        焦点、忙碌、禁用与色值 —— 接原语，视觉沿用既有那几枚类。
 *   G17  路由那一屏叫「问一句」（frontend/src/router/index.js:87 meta.title），页内标题自己写着另一个名字。
 *        🔴 router 不在本单写域（块 F 持有），这里只把【页内】统一到 meta.title 那一处真源。
 *
 * 反证怎么算红：把 deleteSession 改回 `if (!confirm(...)) return` → 甲组第 1、2、3 条全红；
 * 把任意一枚按钮退回裸 <button> → 乙组第 1 条红；把页内屏名改回原来那句 → 丙组两条都红。
 */
import { readFileSync } from 'node:fs'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createRenderer, getCurrentInstance, h, nextTick, reactive } from 'vue'
import { renderToString } from '@vue/server-renderer'
import { routeLocationKey, routerKey } from 'vue-router'

vi.mock('../../lib/http', async (importOriginal) => {
  const actual = await importOriginal()
  return { ...actual, http: { get: vi.fn(), post: vi.fn(), delete: vi.fn() }, authedFetch: vi.fn() }
})

import UiButton from '../ui/UiButton.vue'
import ChatPanel from '../ChatPanel.vue'
import { routes } from '../../router/index.js'
import { TOKEN_KEY, http } from '../../lib/http'
import { SESSIONS_KEY, activeDataFilename, activeId, loadSessions, messages, resetSessions, restoreActive, sessions, syncActive } from '../../lib/sessions'

const read = rel => readFileSync(new URL(rel, import.meta.url), 'utf8').replace(/\r\n/g, '\n')
const panel = read('../ChatPanel.vue')
const queueFace = read('../QueueFace.vue')
const SSR_CONTEXT_KEY = Symbol.for('v-scx')
const SCREEN_NAME = '智能助手'

const renderHistory = (expanded = true) => renderToString(h({
  ...ChatPanel,
  setup(props, ctx) {
    const bindings = ChatPanel.setup(props, ctx)
    bindings.sidebarOpen.value = expanded
    return bindings
  },
}))

function node(tag) {
  return { tag, props: {}, children: [], parent: null, text: '' }
}

const nodeOps = {
  createElement: tag => node(tag),
  createText: text => Object.assign(node('#text'), { text }),
  createComment: text => Object.assign(node('#comment'), { text }),
  setText: (target, text) => { target.text = text },
  setElementText: (el, text) => { el.children.length = 0; el.text = text },
  parentNode: target => target.parent || null,
  nextSibling(target) {
    const parent = target.parent
    if (!parent) return null
    return parent.children[parent.children.indexOf(target) + 1] || null
  },
  insert(target, parent, anchor) {
    if (target.parent) {
      const from = target.parent.children.indexOf(target)
      if (from >= 0) target.parent.children.splice(from, 1)
    }
    target.parent = parent
    const at = anchor ? parent.children.indexOf(anchor) : -1
    if (at < 0) parent.children.push(target)
    else parent.children.splice(at, 0, target)
  },
  remove(target) {
    if (target.parent) {
      target.parent.children.splice(target.parent.children.indexOf(target), 1)
      target.parent = null
    }
  },
  patchProp: (el, key, _prev, next) => {
    if (next === null || next === undefined) delete el.props[key]
    else el.props[key] = next
  },
  cloneNode: original => Object.assign(node(original.tag), { props: { ...original.props }, text: original.text }),
  insertStaticContent: () => [node('#static'), node('#static')],
  querySelector: () => null,
  setScopeId: () => {},
}

const { createApp } = createRenderer(nodeOps)

function installStorage(seed = {}) {
  const store = new Map(Object.entries(seed))
  globalThis.window = globalThis.window || { addEventListener() {}, removeEventListener() {} }
  globalThis.document = globalThis.document || {
    visibilityState: 'visible', addEventListener() {}, removeEventListener() {},
  }
  globalThis.localStorage = {
    getItem: key => (store.has(key) ? store.get(key) : null),
    setItem: (key, value) => store.set(key, String(value)),
    removeItem: key => store.delete(key),
    clear: () => store.clear(),
    key: index => [...store.keys()][index] ?? null,
    get length() { return store.size },
  }
  return store
}

let mounted = null

const settle = async () => {
  await nextTick()
  await vi.advanceTimersByTimeAsync(0)
  await nextTick()
}

function row(id, title, extra = {}) {
  return {
    id, title, msgCount: 2, updatedAt: Date.now(), dataFilename: '',
    messages: [{ role: 'user', content: title, mid: `${id}-u` }, { role: 'assistant', content: '答', mid: `${id}-a` }],
    ...extra,
  }
}

async function mountPanel(rows) {
  installStorage({ [TOKEN_KEY]: 'jwt-live' })
  http.get.mockImplementation(async (url) => {
    if (String(url) === '/health/details') return { data: { problems: [] } }
    return { data: {} }
  })
  http.delete.mockResolvedValue({ status: 200, data: {} })
  activeId.value = rows[0].id
  sessions.value = rows
  messages.value = [...rows[0].messages]
  let instance = null
  const errors = []
  const app = createApp({
    __name: 'R268ShellHost',
    setup: ChatPanel.setup,
    render() {
      instance = getCurrentInstance()
      return h('div', { id: 'r268-shell-host' })
    },
  })
  app.config.warnHandler = () => {}
  app.config.errorHandler = err => errors.push(err)
  app.provide(SSR_CONTEXT_KEY, {})
  app.provide(routeLocationKey, reactive({ name: 'chat', path: '/chat', query: {}, params: {}, meta: {}, fullPath: '/chat', hash: '' }))
  const pushed = []
  app.provide(routerKey, { push: async route => { pushed.push(route) }, replace: () => Promise.resolve() })
  app.mount(node('#root'))
  mounted = { app, errors, state: instance.setupState, pushed }
  await settle()
  return mounted
}

const ids = () => sessions.value.map(item => item.id)

const deleteCalls = () => http.delete.mock.calls.map(call => String(call[0]))

beforeEach(() => {
  vi.useFakeTimers()
  resetSessions()
  messages.value = []
  sessions.value = []
  activeId.value = ''
})

afterEach(() => {
  mounted?.app.unmount()
  mounted = null
  vi.useRealTimers()
  http.get.mockReset()
  http.post.mockReset()
  http.delete.mockReset()
})

describe('空白编辑区与历史对话分开', () => {
  it('连点新对话不产生空行，未发送的草稿可切回，首问只保存一次', async () => {
    const { state } = await mountPanel([row('keep', '其他对话')])
    await state.startNewTask()
    await state.startNewTask()
    const draftId = activeId.value
    expect(ids()).toEqual(['keep'])
    state.input = '汇总研发部金额'
    await state.startNewTask()
    expect(state.historyChoices.map(item => item.label)).toEqual(['草稿 · 汇总研发部金额', '其他对话'])
    expect(JSON.parse(localStorage.getItem(SESSIONS_KEY)).sessions.map(s => s.id)).toEqual(['keep'])
    await state.openSession(draftId)
    expect(state.input).toBe('汇总研发部金额')
    state.input = ''
    expect(state.historyChoices.map(item => item.label)).toEqual(['其他对话'])
    messages.value.push({ role: 'user', content: '平均金额是多少？' })
    syncActive()
    syncActive()
    expect(state.historyChoices.map(item => item.label)).toEqual(['平均金额是多少？', '其他对话'])
    loadSessions()
    expect(ids()).toEqual([draftId, 'keep'])
  })

  it('删除当前旧空行后编辑区仍可输入，不回填同名空记录，也不删服务端历史', async () => {
    const { state } = await mountPanel([row('empty', '', { messages: [], msgCount: 0 }), row('keep', '保留')])
    await state.deleteSession('empty')
    await state.deleteSession('empty')
    expect(deleteCalls()).toEqual([])
    expect(activeId.value).not.toBe('empty')
    expect(ids()).toEqual(['keep'])
    loadSessions()
    expect(ids()).toEqual(['keep'])
  })

  it('打开本地草稿不会写入刷新后无效的服务端链接，选表可恢复', async () => {
    const { state, pushed } = await mountPanel([row('keep', '保留')])
    await state.startNewTask()
    state.chooseDataTable('费用.xlsx')
    state.input = '按部门汇总'
    const id = activeId.value
    await state.openSession('keep')
    expect(pushed.at(-1).query.session).toBe('keep')
    await state.openSession(id)
    expect(pushed.every(route => route.query.session !== id)).toBe(true)
    activeDataFilename.value = ''
    restoreActive(loadSessions())
    expect(activeDataFilename.value).toBe('费用.xlsx')
    expect(ids()).toEqual(['keep'])
  })

  it('重新进入过滤旧版空行，服务端未读正文仍可打开', async () => {
    await mountPanel([row('keep', '保留')])
    localStorage.setItem(SESSIONS_KEY, JSON.stringify({ activeId: 'blank', sessions: [
      { id: 'blank', title: '', msgCount: 0 },
      { id: 'server', fromServer: true, msgCount: 0 },
      { id: 'pending', msgCount: 1 },
    ] }))
    loadSessions()
    expect(ids()).toEqual(['server', 'pending'])
  })
})

describe('甲 · G15 删一条会话是两步，而且用的是仓里已有的那一套状态机', () => {
  it('这一屏不再出现浏览器原生 confirm（全站只剩两枚之一，本单收掉一枚）', () => {
    expect(panel).not.toMatch(/[^a-zA-Z]confirm\s*\(/)
    expect(panel).not.toContain('window.confirm')
    expect(panel).toMatch(/import \{[\s\S]{0,200}?advanceDelete[\s\S]{0,200}?\} from '\.\/ArtifactList\.vue'/)
  })

  it('第一次点击只把这一行改成确认文案，一个请求都不发', async () => {
    await mountPanel([row('keep-me', '留着这条'), row('drop-me', '删掉这条')])
    expect(mounted.state.sessionDeleteLabel('drop-me')).toBe('✕')
    await mounted.state.deleteSession('drop-me')
    await settle()
    expect(http.delete).not.toHaveBeenCalled()
    expect(ids()).toContain('drop-me')
    expect(mounted.state.sessionDeleteLabel('drop-me'), '待确认那一行说的是确认文案').toBe('确认删除？')
  })

  it('同一行第二次点击才真删：本机那份与服务端那份都去掉', async () => {
    await mountPanel([row('keep-me', '留着这条'), row('drop-me', '删掉这条')])
    await mounted.state.deleteSession('drop-me')
    await settle()
    await mounted.state.deleteSession('drop-me')
    await settle()
    expect(deleteCalls()).toEqual(['/sessions/drop-me'])
    expect(ids()).toEqual(['keep-me'])
    expect(localStorage.getItem('eb_msg_drop-me')).toBe(null)
    expect(mounted.state.pendingSessionDelete).toBe('')
  })

  it('换一行点只把「待确认」挪过去：一次错位的点击删不掉没点过的会话', async () => {
    await mountPanel([row('a', 'A 条'), row('b', 'B 条'), row('c', 'C 条')])
    await mounted.state.deleteSession('a')
    await settle()
    expect(mounted.state.sessionDeleteLabel('a')).toBe('确认删除？')
    await mounted.state.deleteSession('b')
    await settle()
    expect(http.delete).not.toHaveBeenCalled()
    expect(mounted.state.sessionDeleteLabel('a'), '待确认挪走了，A 那条就不该被顺手删掉').toBe('✕')
    expect(mounted.state.sessionDeleteLabel('b')).toBe('确认删除？')
    await mounted.state.deleteSession('b')
    await settle()
    expect(deleteCalls()).toEqual(['/sessions/b'])
    expect(ids()).toEqual(['a', 'c'])
  })

  it('未获准删除时只在历史区说明原因，保留当前问题的错误', async () => {
    await mountPanel([row('keep-me', '留着这条'), row('drop-me', '删掉这条')])
    mounted.state.note('请选择有效的数据表', 'error')
    http.delete.mockRejectedValue(Object.assign(new Error('Request failed with status code 403'), {
      isAxiosError: true, config: { url: '/sessions/drop-me' },
      response: { status: 403, data: { detail: 'permission_denied' } },
    }))
    await mounted.state.deleteSession('drop-me')
    await settle()
    await mounted.state.deleteSession('drop-me')
    await settle()
    expect(ids(), '本机那一份该拿掉').not.toContain('drop-me')
    const { title, text: note } = mounted.state.historyNotice
    expect(title).toBe('删掉这条')
    expect(mounted.state.streamNote).toBe('请选择有效的数据表')
    expect(note).toContain('已从本机移除')
    expect(note).toContain('当前账号没有这项权限，请联系管理员开通。')
    expect(note).not.toContain('从服务器取回')
    expect(note).not.toContain('请稍后再试')
  })

  it('另一窗口已经删除时不承诺可恢复，不把提示带到输入区', async () => {
    await mountPanel([row('keep', '当前'), row('gone', '历史报告')])
    http.delete.mockRejectedValue({ response: { status: 404 } })
    await mounted.state.deleteSession('gone')
    await mounted.state.deleteSession('gone')
    await settle()
    expect(mounted.state.historyNotice).toMatchObject({
      title: '历史报告', text: '找不到这条对话，已从本机列表移除。', error: false,
    })
    expect(mounted.state.streamNote).toBe('')
    expect(ids()).toEqual(['keep'])
  })

  it('待确认那一行改口的是钮上的字：面板把这句话绑给了原语，不是只活在函数里', async () => {
    await mountPanel([row('keep-me', '留着这条'), row('drop-me', '删掉这条')])
    // 面板模板上那一格绑的就是这枚函数（两处：title 与钮上的字），本件不另起第三套画法
    expect(panel).toMatch(/:title="sessionDeleteLabel\(s\.id\)"/)
    expect(panel).toMatch(/>\{\{ sessionDeleteLabel\(s\.id\) \}\}<\/UiButton>/)
    const sidebar = await renderHistory()
    expect(sidebar.match(/data-testid="session-del"/g), '每一行一枚，不多不少').toHaveLength(2)
    // 真发一枚原语：SSR 出来的字就是发给浏览器的那一句
    const idle = await renderToString(h(UiButton, { class: 'session-del', label: mounted.state.sessionDeleteLabel('drop-me') }))
    expect(idle).toContain('✕')
    await mounted.state.deleteSession('drop-me')
    await settle()
    const armed = await renderToString(h(UiButton, { class: 'session-del', label: mounted.state.sessionDeleteLabel('drop-me') }))
    expect(armed).toContain('确认删除？')
    expect(armed).not.toContain('✕')
    const untouched = await renderToString(h(UiButton, { class: 'session-del', label: mounted.state.sessionDeleteLabel('keep-me') }))
    expect(untouched, '没点过的那一行不许跟着改口').toContain('✕')
  })
})

describe('乙 · G20 这一屏的按钮一律接原语，控件不再各写各的一套', () => {
  it('对话页两件件里裸 <button> 归零，且都从 ./ui 引进原语', () => {
    expect(panel).not.toMatch(/<button\b/)
    expect(queueFace).not.toMatch(/<button\b/)
    expect(panel).toMatch(/import \{[^}]*UiButton[^}]*\} from '\.\/ui'/)
    expect(queueFace).toMatch(/import UiButton from '\.\/ui\/UiButton\.vue'/)
  })

  it('每一枚动作都还在（一枚都不许在接线时弄丢），且都带着自己的 testid', async () => {
    const required = [
      'sidebar-toggle', 'new-session', 'session-pull', 'session-del', 'deep-link-retry',
      'hitl-approve-chat', 'hitl-reject', 'chat-data-table-reload', 'chat-cancel-confirm-yes',
      'chat-cancel-confirm-no', 'chat-cancel', 'chat-send',
      // R458（判据②）：员工伸手才发的「再看一次」那一枚，连同枚数一起进账。
      'runtime-recheck-button',
    ]
    for (const testId of required) {
      expect(panel, `接线时把 ${testId} 这枚控件弄丢了`).toMatch(
        new RegExp(`<UiButton[\\s\\S]{0,320}?data-testid="${testId}"`),
      )
    }
    // 只计模板里的入口。样式表也会按发送按钮的 testid 定位图标。
    const template = panel.slice(panel.indexOf('<template>'), panel.lastIndexOf('</template>'))
    for (const id of required.filter(id => id !== 'new-session')) expect(template.split(`data-testid="${id}"`), id).toHaveLength(2)
    for (const expanded of [true, false]) {
      const html = await renderHistory(expanded)
      expect(html.match(/data-testid="new-session"/g)).toHaveLength(1)
    }
  })

  it('HITL 那两枚的既有形状没被洗掉：块 C 读的就是这一行源码字面量', () => {
    expect(panel).toMatch(/class="hitl-btn approve"/)
    expect(panel).toMatch(/@action="openApprovalTurn"/)
    expect(queueFace).toMatch(/class="queue-retry"/)
  })
})

describe('丙 · G17 页内屏名与路由名同源（router 一行未动）', () => {
  it('路由那一格就叫这一句：页内文案向它对齐', () => {
    const chat = routes.find(route => String(route.name) === 'chat')
    expect(chat.meta.title).toBe(SCREEN_NAME)
  })

  it('屏上画出来的那一句与 meta.title 逐字相等', async () => {
    const html = await renderHistory()
    const match = /data-testid="chat-screen-name"[^>]*>([^<]*)</.exec(html)
    expect(match, '这一屏把页级屏名弄丢了').toBeTruthy()
    expect(match[1].trim()).toBe(routes.find(route => String(route.name) === 'chat').meta.title)
  })

  it('旧叫法在这一件里一个字都不留（转出项：导航与面包屑由块 F 复核）', () => {
    expect(panel).not.toContain('智能问答')
    expect(panel).toMatch(/data-testid="chat-screen-name"/)
  })
})
describe('数据问题待补充与上次计算说明', () => {
  it.each([
    ['请先说明怎样判定异常，例如要检查哪个字段、阈值是多少。计算占比时也请说明分母范围。本轮未计算。', '请补充统计条件', false],
    ['请说明要计算的字段、统计方式和筛选范围。本轮未计算。', '请补充统计条件', false],
    ['沿用上次结果，没有重新计算。原问题为“金额均值”。', '上次计算说明', true],
  ])('待补充的答复不能生成报告或提示缺少文档 %s', async (content, label, hasAnswer) => {
    const { state } = await mountPanel([row('one', '费用统计')])
    const msg = { role: 'assistant', content, steps: [] }
    messages.value = [{role: 'user', content: '统计费用'}, msg]
    await settle()
    expect(state.taskStatus.label).toBe(label)
    expect(state.contextHasAnswer).toBe(hasAnswer)
    expect(state.sourceFaceOf(msg, 1)).toBeNull()
    expect(state.canReportAnswer).toBe(false)
  })
})
