// 验证挂载不触发自查，用户确认后才按本次输入检索，失败时明确告知能否重试。
import { readFileSync } from 'node:fs'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createRenderer, getCurrentInstance, h, nextTick, reactive, ref } from 'vue'
import { renderToString } from '@vue/server-renderer'
import { routeLocationKey, routerKey } from 'vue-router'

vi.mock('../../lib/http', async (importOriginal) => {
  const actual = await importOriginal()
  return { ...actual, http: { get: vi.fn(), post: vi.fn(), delete: vi.fn() }, authedFetch: vi.fn() }
})

import ApprovalPanel from '../ApprovalPanel.vue'
import { http } from '../../lib/http'
import { errorCodeOf } from '../../lib/errcodes'

const read = () => readFileSync(new URL('../ApprovalPanel.vue', import.meta.url), 'utf8').replace(/\r\n/g, '\n')
const codeOnly = text => text
  .replace(/<!--[\s\S]*?-->/g, '')
  .replace(/\/\*[\s\S]*?\*\//g, '')
  .split('\n')
  .filter(line => !/^\s*\/\//.test(line))
  .join('\n')

// ==================== 无 DOM 的真生命周期（同一枚 app 里可以拆了再装） ====================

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
const SSR_CONTEXT_KEY = Symbol.for('v-scx')

/** 内存 localStorage 替身（node 没有）：HitlPendingPanel 经 lib/sessions 要读它。 */
function installStorage() {
  const store = new Map()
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

const PENDING_EMPTY = {
  data: {
    items: [], count: 0, limit: 20, offset: 0, has_more: false,
    failed_turns: [], failed_turns_has_more: false,
  },
}

/** 服务端会回的那些形状（逐字段照抄 precheck_payload）：屏上那个标准只可能来自这里。 */
const precheckReply = (over = {}) => ({
  data: {
    department: '市场部',
    expense_type: '住宿费',
    amount: '680',
    standard: '450.00',
    currency: 'CNY',
    excess_amount: '230.00',
    excess_ratio: '1.0444',
    risk_level: 'high',
    status: '需人工审批',
    approved: false,
    recommendation: '提交部门负责人及财务复核',
    evidence: ['差旅费报销制度.pdf chunk=3'],
    standard_source: 'auto_from_knowledge_base',
    standard_evidence: ['差旅费报销制度.pdf chunk=3'],
    matched_expense_type: '住宿费',
    requested_by: 'u-1',
    ...over,
  },
})

/** 后端的两种失败形状：503 是「知识库取不到标准」（app/api/v1/intelligence.py），403 是没权限。 */
const httpError = (status, code) => Object.assign(
  new Error('Request failed with status code ' + status),
  {
    isAxiosError: true,
    config: { url: '/approval/precheck' },
    response: { status, data: { detail: { code, message: 'the policy standard could not be retrieved' } } },
  },
)
const networkError = () => Object.assign(new Error('Network Error'), {
  isAxiosError: true,
  code: 'ERR_NETWORK',
  config: { url: '/approval/precheck' },
})

let session = null

async function settle() {
  await nextTick()
  await nextTick()
  await nextTick()
}

/** 挂载表单，随后由测试按需提交。 */
async function open(reply) {
  installStorage()
  http.get.mockResolvedValue(PENDING_EMPTY)
  http.post.mockImplementation(async () => reply)
  const instances = []
  const shown = ref(true)
  const Face = {
    __name: 'R247ApprovalFace',
    setup: ApprovalPanel.setup,
    render() {
      instances.push(getCurrentInstance())
      return h('div', { 'data-testid': 'approval-panel' })
    },
  }
  const app = createApp({
    __name: 'R247ApprovalHost',
    setup: () => ({ shown }),
    render() { return shown.value ? h(Face) : h('div') },
  })
  app.config.warnHandler = () => {}
  app.provide(SSR_CONTEXT_KEY, {})
  app.provide(routeLocationKey, reactive({ name: 'approval', path: '/approval', query: {}, params: {}, meta: {}, fullPath: '/approval', hash: '' }))
  app.provide(routerKey, { push: () => Promise.resolve(), replace: () => Promise.resolve() })
  app.mount(node('#root'))
  await settle()
  session = { app, instances, shown }
  return session
}

/** 员工切走再切回：同一枚 app 里把面板 unmount 掉再 mount 一次（Vue 的 v-if 语义）。 */
async function remount(s = session) {
  s.shown.value = false
  await nextTick()
  s.shown.value = true
  await settle()
  return s
}

const state = (s = session) => s.instances[s.instances.length - 1].setupState
const stripTagsOnly = html => html.replace(/<!--[\s\S]*?-->/g, '')
/** 屏上现在画着的那张脸：把活 setupState 套回 SFC 自己编译的 ssrRender。 */
const faceHtml = async (s = session) => stripTagsOnly(await renderToString(h({
  __name: 'R247ApprovalScreen',
  setup: () => state(s),
  ssrRender: ApprovalPanel.ssrRender,
})))
const precheckCalls = () => http.post.mock.calls.filter(call => call[0] === '/approval/precheck')
const byTestId = (html, id) => {
  const out = []
  const re = new RegExp('<(\\w+)([^>]*data-testid="' + id + '"[^>]*)>', 'g')
  let match
  while ((match = re.exec(html))) {
    const tag = match[1]
    const end = html.indexOf('</' + tag + '>', re.lastIndex)
    out.push({ tag, text: (end < 0 ? '' : html.slice(re.lastIndex, end)).replace(/<[^>]*>/g, '') })
  }
  return out
}

beforeEach(() => {
  vi.useFakeTimers({ now: new Date(2026, 8, 25, 9, 0, 0) })
})

afterEach(() => {
  session?.app?.unmount()
  session = null
  http.get.mockReset()
  http.post.mockReset()
  vi.useRealTimers()
})

async function check(amount = 450, expense = '住宿费') {
  state().form.amount = amount
  state().form.expense_type = expense
  await settle()
  await state().submitCheck()
  await settle()
}

describe('费用自查由本人发起', () => {
  it('初次访问、重复进入和不完整提交都不请求自查', async () => {
    await open(precheckReply())
    expect(precheckCalls()).toHaveLength(0)
    expect(state().form.amount).toBe('')
    expect(state().form.expense_type).toBe('')
    await remount()
    await check(0)
    await check(100, '  ')
    expect(precheckCalls()).toHaveLength(0)
    expect(await faceHtml()).not.toContain('演示数据')
  })

  it('手动重复查询会刷新自查时间，只留存本人主动提交的结果', async () => {
    await open(precheckReply())
    await check()
    expect(byTestId(await faceHtml(), 'approval-standard')[0].text).toBe('标准：450.00')
    expect(await faceHtml()).toContain('自查时间 09:00')
    vi.setSystemTime(new Date(2026, 8, 25, 9, 6, 0))
    await check()
    expect(precheckCalls()).toHaveLength(2)
    expect(await faceHtml()).toContain('自查时间 09:06')
    expect(precheckCalls()[1][1]).toMatchObject({ amount: 450, retain_result: true, standard_source: 'auto_from_knowledge_base' })
  })

  it('改动金额后移除旧结论，重新自查使用最新金额', async () => {
    await open(precheckReply())
    await check()
    state().form.amount = 1234
    await settle()
    expect(byTestId(await faceHtml(), 'approval-standard')).toHaveLength(0)
    await state().submitCheck()
    expect(precheckCalls()).toHaveLength(2)
    expect(precheckCalls()[1][1].amount).toBe(1234)
  })

  it('失败后再次进入不会自动重试', async () => {
    await open(Promise.reject(httpError(503, 'retrieval_unavailable')))
    await check()
    await remount()
    expect(precheckCalls()).toHaveLength(1)
    await check()
    expect(precheckCalls()).toHaveLength(2)
  })
})

describe('费用自查的成功、制度不可用、网络出错和权限不足状态', () => {
  it('反证钉丙：桩一发 503（知识库取不到标准）⇒ 「等待分析」四个字不许再上屏', async () => {
    const err = httpError(503, 'retrieval_unavailable')
    // 先自证这枚桩打的就是后端那一发的形状，否则下面那张脸是白测的
    expect(errorCodeOf(err), '这枚桩没落进 canonical 码：降级那张脸根本不会被触发').toBe('retrieval_unavailable')
    await open(Promise.reject(err))
    await check()
    const html = await faceHtml()
    expect(html).not.toContain('等待分析')
    expect(html).toContain('data-testid="ui-error-state"')
    expect(html).toContain('未能读取报销标准')
    expect(html).toContain('暂时无法判断是否超标')
    expect(html).toContain('请稍后重试')
    // 降级仍然给重试：知识库恢复了这一点就变得了（与无权限那张脸相反）
    expect(html).toContain('重新自查')
  })

  it('真失败是另一张脸：网络断了说「未能完成自查」，不与降级共用一句话', async () => {
    await open(Promise.reject(networkError()))
    await check()
    const html = await faceHtml()
    expect(html).not.toContain('等待分析')
    expect(html).toContain('data-testid="ui-error-state"')
    expect(html).toContain('未能完成自查')
    expect(html).not.toContain('未能读取报销标准')
    expect(html).toContain('重新自查')
  })

  it('无权限是第三张脸：说没权限，且不给「重新自查」那颗按钮', async () => {
    await open(Promise.reject(httpError(403, 'permission_denied')))
    await check()
    const html = await faceHtml()
    expect(html).not.toContain('等待分析')
    expect(html).toContain('当前账号无权进行费用自查')
    expect(html).not.toContain('重新自查')
    expect(html).not.toContain('未能读取报销标准')
  })

  it('成功显示制度来源，退出后再次挂载不冒用先前输入与结果', async () => {
    await open(precheckReply())
    await check()
    const first = await faceHtml()
    expect(first).toContain('自查时间 09:00')
    expect(first).toContain('标准来自知识库')
    await remount()
    const second = await faceHtml()
    expect(second).not.toContain('自查时间')
    expect(byTestId(second, 'approval-standard')).toHaveLength(0)
    expect(precheckCalls()).toHaveLength(1)
  })

  it('初次进入提示操作步骤', async () => {
    const html = await renderToString(h(ApprovalPanel))
    expect(stripTagsOnly(html)).toContain('填写金额和费用类型后')
    expect(html).toContain('data-testid="ui-empty-state"')
  })
})

describe('自查请求与资源', () => {
  it('自查只请求一次，记录和部门详情均使用读取接口', () => {
    const code = codeOnly(read())
    expect(code.match(/(api|http|axios)\.(post|put|patch|delete)\(/g)).toHaveLength(1)
    expect(code).toContain("api.post('/approval/precheck'")
  })

  it('组件里不许新增裸色值：这条 <style> 里裸 hex/rgba 的条数只准停在原有那一档', () => {
    const style = /<style scoped>([\s\S]*?)<\/style>/.exec(read())[1]
    const bare = style.match(/#[0-9a-fA-F]{3,8}\b|\b(?:rgba?|hsla?)\(/g) || []
    // 原有的一档欠账在 .recommendation 的 background（stylelint 棘轮 148 条里的同一条）；
    // 新增任何一枚裸色值都会把这条咬红。新色值的唯一去路是 src/assets/theme.css。
    expect(bare.length).toBeLessThanOrEqual(1)
  })

  it('运行时零外部请求：这一枚文件里不许出现任何 http(s) 资源、字体 CDN', () => {
    expect(read()).not.toMatch(/https?:\/\//)
    expect(read()).not.toMatch(/fonts\.googleapis|gstatic|cdn\./i)
  })
})
