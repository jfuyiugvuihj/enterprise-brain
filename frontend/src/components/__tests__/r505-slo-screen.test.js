/**
 * R505 判据 A + D · 「三档目标账」这一屏真画出来的样子（SSR 真 HTML）
 *
 * 手法逐字照 r494-profile-screen.test.js（本仓没有 jsdom / @vue/test-utils，vitest 跑在 node）：
 *   ① 真逻辑：跑 SloPanel 自己的 setup，只把网络层换成进程内假实现，走真的 loadIntoView；
 *   ② 真产物：把同一份绑定交给组件自己的 render 出真 HTML —— 「屏上画的就是这一句」只能这样证；
 *   ③ 源码级：不许有裸 button、外部资源、裸色值，也不许出现第二处出口地址。
 *
 * 屏面只显示可用的等待时间、目标和记录数量，缺少的时间不能显示成零。
 */
import { readFileSync } from 'node:fs'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createSSRApp, defineComponent, h } from 'vue'
import { renderToString } from '@vue/server-renderer'

vi.mock('../../lib/http', async importOriginal => {
  const actual = await importOriginal()
  return { ...actual, http: { get: vi.fn() } }
})

import { http } from '../../lib/http'
import {
  SLO_FACE_DENIED,
  SLO_PATH,
  SLO_STATUS_INSUFFICIENT,
  SLO_STATUS_MEASURED,
  SLO_STATUS_NOT_MEASURABLE,
  SLO_TARGET_SET,
  SLO_TARGET_PENDING,
} from '../../lib/slo'
import SloPanel from '../SloPanel.vue'
import { countNativeButtons } from './r288-native-button-scan.js'
import { routes } from '../../router/index.js'

const PANEL = '../SloPanel.vue'
const LIB = '../../lib/slo.js'
const THEME = '../../assets/theme.css'
const read = rel => readFileSync(new URL(rel, import.meta.url), 'utf8').replace(/\r\n/g, '\n')
const panelSource = () => read(PANEL)
const sloRoute = routes.find(route => route.name === 'slo')

const slot = (over = {}) => ({
  n: 3, required_samples: 100, shortfall: 97, status: SLO_STATUS_INSUFFICIENT,
  p50_ms: null, p95_ms: null, percentile_source: 'app/common/performance.py::PerformanceStats',
  target: null, target_status: SLO_TARGET_PENDING, reason: 'insufficient samples: 3 of 100 observed',
  blockers: [{ code: 'lane_attribution_absent', detail: 'no lane on the request event' }],
  label: '整条请求的九成五', population: 'request windows', measured_from: 'stage_ledger', ...over,
})
const tier = (lane, label, over = {}) => ({
  lane, label, note: 'the ' + lane + ' lane', screen: { route: 'chat', path: '/chat', source: 'frontend/src/router/index.js' },
  endpoints: ['/api/v1/chat'], stages: ['retrieval'], observed_requests: 7,
  numbers: { end_to_end_p95_ms: slot() }, stage_numbers: { retrieval: slot({ label: '检索那一段' }) }, ...over,
})
const PAYLOAD = {
  schema: 'r105.slo/1', sample_floor: 100, target_status: SLO_TARGET_PENDING,
  percentile_source: 'app/common/performance.py::PerformanceStats (nearest rank)',
  units: { product_lane: { owns_the_name: 'tiers', decided_by: 'slo_tiers()', members: ['qa'], this_is_the_unit_of_the_slo: true } },
  tiers: [tier('qa', '问答档'), tier('analysis', '分析档'), tier('report', '报告档')],
  unattributed_pool: { what: 'every request window this process recorded', blockers: [{ code: 'cache_hits_are_not_traced', detail: 'a hit records no window' }], end_to_end: slot() },
  sample_population_note: 'requests are counted whether they completed, failed or were cancelled',
  requested_by: { username: 'root', roles: ['admin'], auth_source: 'local' },
}
const REFUSALS = {
  denied: { response: { status: 403, data: { detail: { code: 'permission_denied', message: 'nope', details: {} } } } },
  storage: { response: { status: 503, data: { detail: { code: 'storage_unavailable', message: 'nope', details: {} } } } },
  failed: { response: { status: 500, data: { detail: { code: 'internal_error', message: 'nope', details: {} } } } },
}

/** 跑一次真 setup，按 step 驱动真的读，再拿组件自己的 render 出 HTML（SSR 不跑 onMounted）。 */
async function renderAfter(step) {
  let bindings = null
  const Capture = defineComponent({
    __name: 'R505SloPanelCapture',
    setup(_props, ctx) {
      bindings = SloPanel.setup({}, ctx)
      return () => null
    },
  })
  await renderToString(h(Capture))
  await step(bindings)
  const Probe = defineComponent({ ...SloPanel, __name: 'R505SloPanelProbe', setup: () => bindings })
  const app = createSSRApp(Probe)
  app.component('RouterLink', { render() { return h('a', { href: '/traces' }, this.$slots.default?.()) } })
  return { html: await renderToString(app), bindings }
}
const renderWith = payload => renderAfter(async bindings => {
  http.get.mockResolvedValue({ data: payload })
  await bindings.loadIntoView()
})
const renderFailure = error => renderAfter(async bindings => {
  http.get.mockRejectedValue(error)
  await bindings.loadIntoView()
})
const count = (html, id) => (html.match(new RegExp('data-testid="' + id + '"', 'g')) || []).length
/** 通用计数：数一段文本里某一枚字面片段出现了几遍（本件的正控用它）。 */
const countText = (haystack, needle) => haystack.split(needle).length - 1
function buttonLabels(source) {
  return [...source.matchAll(/<UiButton\b[\s\S]*?\/>/g)].map(match => {
    const label = /label="([^"]*)"/.exec(match[0])
    return label ? label[1] : '(这一枚 UiButton 没有 label 属性)'
  })
}

beforeEach(() => {
  vi.clearAllMocks()
})

describe('R505 判据 A · 三档逐档画欠账，一枚 0 都不许画成读数', () => {
  it('三档就是三张卡；未归因那一池不冒充第四档', async () => {
    const { html } = await renderWith(PAYLOAD)
    expect(count(html, 'slo-tier')).toBe(3)
    expect(html).toContain('知识问答')
    expect(html).toContain('数据分析')
    expect(html).toContain('生成报告')
    expect(html).toContain('已记录 7 次任务')
    expect(html).not.toContain('未分类的历史请求')
  })

  it('记录太少时说明还差多少，目标不会显示成实测时间', async () => {
    const { html } = await renderWith({
      ...PAYLOAD,
      tiers: [tier('qa', '问答档', {
        numbers: {
          end_to_end_p95_ms: slot({ target: 10_000, target_status: SLO_TARGET_SET }),
          first_text_p95_ms: slot({ status: SLO_STATUS_NOT_MEASURABLE }),
        },
      })],
    })
    expect(html).toContain('还差 97 条记录。')
    expect(html).toContain('这一项还没有开始记录。')
    expect(html).toContain('目标在 10 秒内完成')
    expect(html).not.toMatch(/\b0 秒|达标|一半记录在这个时间内/)
  })

  it('有效读数直接显示为秒，尚未设定目标时没有达标判断', async () => {
    const { html } = await renderWith({
      ...PAYLOAD,
      tiers: [tier('qa', '问答档', {
        numbers: { end_to_end_p95_ms: slot({
          status: SLO_STATUS_MEASURED, n: 120, shortfall: 0, p50_ms: 412, p95_ms: 1890,
        }) },
      })],
    })
    expect(html).toContain('0.412 秒')
    expect(html).toContain('约每 20 次中有 19 次在 1.89 秒内')
    expect(html).toContain('尚未设定目标')
    expect(html).not.toContain('达标')
  })

  it('时间说明使用中文，回复里的开发说明和代码没有渲染到页面', async () => {
    const { html } = await renderWith(PAYLOAD)
    expect(html).toContain('时间怎么算？')
    expect(html).toContain('等到第一行答案，是指从发送问题到屏幕上出现第一行文字。')
    expect(html).not.toMatch(/lane_attribution_absent|cache_hits_are_not_traced|PerformanceStats|\/api\/v1|百分位|样本闸|insufficient samples|r105\.slo/)
  })

  it('这一屏连一枚输入框都没有：样本闸不是能被界面调低的旋钮', async () => {
    const { html } = await renderWith(PAYLOAD)
    expect(html).not.toMatch(/<input\b/i)
    expect(panelSource()).not.toMatch(/<UiField\b/)
    expect(html).toContain('记录太少时，先显示还差多少条')
  })
})

describe('R505 判据 D · 三张失败脸分开留名（真 HTML）', () => {
  it('403 / 503 / 500 各画自己那一句，HTML 两两不等', async () => {
    const denied = await renderFailure(REFUSALS.denied)
    const storage = await renderFailure(REFUSALS.storage)
    const failed = await renderFailure(REFUSALS.failed)
    expect(denied.html).toContain('你没有权限查看响应速度，请联系管理员。')
    expect(storage.html).toContain('暂时无法读取速度记录，请稍后再来。')
    expect(failed.html).toContain('未能读取响应速度，请重试。')
    expect(denied.html).not.toContain('暂时无法读取速度记录，请稍后再来。')
    expect(storage.html).not.toContain('未能读取响应速度，请重试。')
    expect(denied.html).not.toBe(storage.html)
    expect(storage.html).not.toBe(failed.html)
    expect(denied.html).toContain('data-face="' + SLO_FACE_DENIED + '"')
  })

  it('403 那张脸不给「重试」：重放同一发不会让权限长出来', async () => {
    const denied = await renderFailure(REFUSALS.denied)
    expect(denied.html).toContain('请联系管理员')
    // UiErrorState 的动作区只在 retryable（或有 actions 插槽）时才渲染 —— 「不给重试」在 HTML 上
    // 就是这一格整枚不存在；存储脸同一口径：重放这一发也变不出一个落得下读数的存储。
    expect(denied.html, '403 那张脸长出了重试按钮：重放同一发不会让权限长出来').not.toContain('ui-error-state__actions')
    const storage = await renderFailure(REFUSALS.storage)
    expect(storage.html, '503 那张脸长出了重试按钮').not.toContain('ui-error-state__actions')
    const plain = await renderFailure(REFUSALS.failed)
    expect(plain.html).not.toBe(denied.html)
    expect(plain.html, '500 那张脸该留着「重新读取」：读失败是可能自愈的').toContain('ui-error-state__actions')
  })

  it('三张脸都不画档位卡：失败就是失败，不许留一份看着像读数的空壳', async () => {
    for (const error of [REFUSALS.denied, REFUSALS.storage, REFUSALS.failed]) {
      const { html } = await renderFailure(error)
      expect(count(html, 'slo-tier')).toBe(0)
      expect(count(html, 'slo-explanation')).toBe(0)
      expect(count(html, 'slo-failure')).toBe(1)
    }
  })

  it('200 但形状读不出：走形状脸，不滑成「三档都是零」', async () => {
    const { html } = await renderAfter(async bindings => {
      http.get.mockResolvedValue({ data: { schema: 'r105.slo/1' } })
      await bindings.loadIntoView()
    })
    expect(html).toContain('未能读取响应速度，请重试。')
    expect(count(html, 'slo-tier')).toBe(0)
    expect(html, '形状脸该能重读一次').toContain('ui-error-state__actions')
  })
})

describe('R505 交付卫生 · 这一屏不自造第二套真源', () => {
  it('选择类型与重新读取均走 UI 原语，不触发业务操作', () => {
    expect(countNativeButtons(panelSource())).toBe(0)
    expect(buttonLabels(panelSource())).toContain('重新读取')
    expect(panelSource()).toContain('选择任务类型')
    expect(panelSource()).not.toMatch(/label="[^"]*(运行|执行|跑一轮|开始|触发)/)
  })

  it('运行时零外部请求、零位图、零裸色值（色值只归 theme.css）', () => {
    const source = panelSource()
    expect(source).not.toMatch(/https?:\/\/|\bwww\./i)
    expect(source).not.toMatch(/\.(png|jpe?g|gif|svg|webp)\b/i)
    expect(source).not.toMatch(/#[0-9a-fA-F]{3,8}\b/)
    expect(source).not.toMatch(/rgba?\(/)
    const styleBlock = /<style scoped>([\s\S]*?)<\/style>/.exec(source)
    expect(styleBlock, '样式块读不出来：这一屏的排版声明去哪儿了？').toBeTruthy()
    expect(styleBlock[1]).not.toMatch(/#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(/)
    for (const token of styleBlock[1].match(/var\(--[\w-]+\)/g) || []) {
      expect(read(THEME) + source, token + ' 没有定义').toContain(token)
    }
  })

  it('取数只在 lib/slo.js：壳里不许出现第二处出口地址或 axios', () => {
    const code = panelSource().replace(/<!--[\s\S]*?-->/g, '').replace(/\/\*[\s\S]*?\*\//g, '')
    // 出口地址要找的是「被引号包起来的那一枚常量值」；裸 SLO_PATH（/slo）会命中本屏自己
    // import 的那一行 '../lib/slo'，那是取数件的名字，不是第二处出口地址。
    for (const needle of ['axios', 'fetch(', "from '../lib/http'", '/api/v1/', "'" + SLO_PATH + "'"]) {
      expect(code, '屏壳里出现了取数件：' + needle).not.toContain(needle)
    }
    expect(code).toMatch(/from '\.\.\/lib\/slo'/)
    // 正控：那枚出口地址确实只在取数件里被定义一次 —— 上面那条「壳里没有」才不会是空话。
    const libSource = read(LIB)
    expect(libSource).toContain("SLO_PATH = '" + SLO_PATH + "'")
    expect(countText(libSource, "'" + SLO_PATH + "'"), '出口地址在取数件里也不许出现第二遍').toBe(1)
  })

  it('屏上没有页级主标题：屏名只由路由表那一格说一次', () => {
    const source = panelSource()
    expect(source).not.toMatch(/<header\b[^>]*class="[^"]*\bpanel-head\b[^>]*>[\s\S]*?<h3\b/)
    expect(source).not.toMatch(/class="panel-hd"[\s\S]*?<strong>/)
    expect(source).not.toContain('<h2>' + sloRoute.meta.title + '</h2>')
    expect(panelSource(), '这一屏自己起了第二枚页级屏名').not.toContain('chat-screen-name')
  })
})
