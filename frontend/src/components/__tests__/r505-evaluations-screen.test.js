/** 回答评测的报告、题目与失败提示，使用组件生成的 HTML 验证。 */
import { readFileSync } from 'node:fs'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'
import { renderToString } from '@vue/server-renderer'

vi.mock('../../lib/http', async importOriginal => {
  const actual = await importOriginal()
  return { ...actual, http: { get: vi.fn() } }
})

import { http } from '../../lib/http'
import {
  EVALUATIONS_PATH,
  EVAL_EMPTY_DESCRIPTION,
  EVAL_FACES,
  EVAL_FACE_DENIED,
  EVAL_FACE_EMPTY,
  EVAL_FACE_FAILED,
  EVAL_FACE_MALFORMED,
  EVAL_FACE_STORAGE,
  EVAL_FACE_UNAUTHORIZED,
  EVAL_STATUS_NO_REPORTS,
  EVAL_STATUS_REPORTS,
  EVAL_TITLES,
} from '../../lib/evaluations'
import EvaluationsPanel from '../EvaluationsPanel.vue'
import EvaluationRuns from '../EvaluationRuns.vue'
import { countNativeButtons } from './r288-native-button-scan.js'
import { routes } from '../../router/index.js'

const PANEL = '../EvaluationsPanel.vue'
const LIB = '../../lib/evaluations.js'
const THEME = '../../assets/theme.css'
const read = rel => readFileSync(new URL(rel, import.meta.url), 'utf8').replace(/\r\n/g, '\n')
const panelSource = () => read(PANEL)
const evalRoute = routes.find(route => route.name === 'evaluations')

const REPORT_ROW = {
  id: 'r498-quality', path: 'reports/r498-quality.json', source: 'configured', status: 'ok',
  metrics: { overall_pass_rate: 0.9123, failed_case_ids: ['c-1', 'c-7'] },
  size_bytes: 40_960, modified_at: '2026-09-28T01:02:03+00:00', category_count: 4,
}
const SUITE_ROW = {
  id: 'ops-hygiene', path: 'fixtures/ops-hygiene.jsonl', exists: true,
  case_count: 84, categories: ['retrieval', 'refusal'], truncated: false,
}
const EXECUTION = {
  runs_on_request: false,
  reason: 'An evaluation executes the full retrieval and model stack over every case, so it cannot run inside a read-only management request.',
  command_template: 'python scripts/run_quality_evaluation.py --fixture {fixture} --answers {answers} --output {output}',
  report_module: 'app.quality.runner.run_recorded_evaluation',
}
const PAYLOAD = {
  status: EVAL_STATUS_REPORTS, requested_by: { username: 'root', roles: ['admin'], auth_source: 'local' },
  generated_at: '2026-09-29T02:03:04+00:00', reports: [REPORT_ROW], reports_total: 3, truncated: true,
  evaluation_sets: [SUITE_ROW], execution: EXECUTION,
  limits: { max_reports: 20, applied_limit: 20, requested_limit: null, clamped: false },
}
const REFUSALS = {
  unauthorized: { response: { status: 401, data: { detail: { code: 'authentication_required', message: 'A valid principal is required.', details: {} } } } },
  denied: { response: { status: 403, data: { detail: { code: 'permission_denied', message: 'evaluation:read is not permitted.', details: { reason_code: 'admin_role_required' } } } } },
  storage: { response: { status: 503, data: { detail: { code: 'storage_unavailable', message: 'report directory is not readable', details: {} } } } },
  failed: { response: { status: 500, data: { detail: { code: 'internal_error', message: 'evaluation listing blew up', details: {} } } } },
}

const count = (html, id) => (html.match(new RegExp('data-testid="' + id + '"', 'g')) || []).length
const countText = (haystack, needle) => haystack.split(needle).length - 1
/** 屏上真长出来的按钮文案：SSR 把插值包在 <!--[-->…<!--]--> 里。 */
const renderedButtonLabels = html => [...html.matchAll(/class="ui-button__label"><!--\[-->([^<]*)<!--\]-->/g)].map(match => match[1])
/** 壳源码里的 UiButton 文案清单（判据 B 的「零枚运行按钮」在源码那一面数一遍）。 */
const buttonLabels = source => [...source.matchAll(/<UiButton\b[\s\S]*?\/>/g)].map(match => {
  const label = /label="([^"]*)"/.exec(match[0])
  return label ? label[1] : '(这一枚 UiButton 没有 label 属性)'
})

/** 跑一次真 setup，按 step 驱动真的读，再拿组件自己的 render 出 HTML（SSR 不跑 onMounted）。 */
async function renderAfter(step, component = EvaluationsPanel) {
  let bindings = null
  const Capture = defineComponent({
    __name: 'R505EvaluationsPanelCapture',
    setup(_props, ctx) {
      bindings = component.setup({}, ctx)
      return () => null
    },
  })
  await renderToString(h(Capture))
  await step(bindings)
  const Probe = defineComponent({ ...component, __name: 'R505EvaluationsPanelProbe', setup: () => bindings })
  return { html: await renderToString(h(Probe)), bindings }
}
const renderWith = payload => renderAfter(async bindings => {
  http.get.mockResolvedValue({ data: payload })
  await bindings.loadIntoView()
})
const renderFailure = error => renderAfter(async bindings => {
  http.get.mockRejectedValue(error)
  await bindings.loadIntoView()
})

beforeEach(() => {
  vi.clearAllMocks()
})

describe('已保存的报告与题目清单', () => {
  it('报告和题目清单可以展开，说明、命令和读取诊断不进页面', async () => {
    const { html } = await renderWith(PAYLOAD)
    expect(count(html, 'evaluations-reports')).toBe(1)
    expect(count(html, 'evaluations-sets')).toBe(1)
    expect(html).toContain('查看从服务器保存的报告')
    expect(html).toContain('查看服务器上的题目清单')
    for (const diagnostic of [...Object.values(EXECUTION).filter(value => typeof value === 'string'),
      '服务器运行命令', '报告读取范围', SUITE_ROW.path, 'retrieval', 'refusal']) {
      expect(html).not.toContain(diagnostic)
    }
  })

  it('报告状态、指标和版本显示用户可读的名称和单位', async () => {
    const report = {
      ...REPORT_ROW,
      path: '/srv/private/evaluations/current.json',
      metrics: { total: 105, answer_correctness: 0.9175, latency_p95: 965.4, internal_debug: 2 },
    }
    const { html } = await renderWith({
      ...PAYLOAD,
      reports: [report, { ...report, id: 'newer', report_version: '2.0' }],
    })
    for (const label of ['有可查看的报告', '总题数 105 题', '答对的比例 91.75%', '读取情况']) {
      expect(html).toContain(label)
    }
    for (const internal of [report.path, EVAL_STATUS_REPORTS, 'answer_correctness', 'latency_p95', '965.4', 'internal_debug', '报告版本']) {
      expect(html).not.toContain(internal)
    }
  })

  it('零枚运行按钮：渲染出的 HTML 上只有「重新读取」，壳的源码里也没有第二枚按钮文案', async () => {
    const { html } = await renderWith(PAYLOAD)
    expect(renderedButtonLabels(html)).toEqual(['重新读取'])
    expect(countNativeButtons(panelSource())).toBe(0)
    expect(buttonLabels(panelSource())).toEqual(['重新读取'])
    expect(panelSource()).not.toMatch(/label="[^"]*(运行|执行|跑一轮|开始|触发|提交)/)
  })

  it('reports 为空是本屏自己的空态脸：报告表一枚不画，也不拿「0 分」冒充「没人跑过」', async () => {
    const { html } = await renderWith({ ...PAYLOAD, status: EVAL_STATUS_NO_REPORTS, reports: [], reports_total: 0 })
    expect(html).toContain('data-face="' + EVAL_FACE_EMPTY + '"')
    expect(count(html, 'evaluations-empty')).toBe(1)
    expect(count(html, 'eval-reports-table')).toBe(0)
    expect(count(html, 'eval-report-metrics')).toBe(0)
    expect(html).toContain(EVAL_TITLES[EVAL_FACE_EMPTY])
    expect(html).toContain(EVAL_EMPTY_DESCRIPTION)
    expect(html).not.toMatch(/0(\.0+)?\s*分/)
  })

  it('只在报告未列全或显示数量被调整时提示下一步', async () => {
    const { html } = await renderWith({
      ...PAYLOAD,
      reports_total: 11,
      truncated: false,
      limits: { max_reports: 20, applied_limit: 11, requested_limit: 11, clamped: false },
    })
    expect(html).toContain('11 份')
    expect(html).not.toContain('当前仅显示部分报告')
    expect(html).not.toContain('已按最多')
    const partial = await renderWith({ ...PAYLOAD, limits: { ...PAYLOAD.limits, clamped: true } })
    expect(partial.html).toContain('当前仅显示部分报告，可调整显示数量查看')
    expect(partial.html).toContain('已按最多 20 份 显示')
  })

  it('limit 那一格真带得出去：表单里填了才有查询参数，空着就一枚不带', async () => {
    await renderAfter(async bindings => {
      http.get.mockResolvedValue({ data: PAYLOAD })
      bindings.form.limit = 7
      await bindings.loadIntoView()
    })
    expect(http.get).toHaveBeenLastCalledWith(EVALUATIONS_PATH, { params: { limit: 7 } })
    await renderAfter(async bindings => {
      http.get.mockResolvedValue({ data: PAYLOAD })
      await bindings.loadIntoView()
    })
    expect(http.get).toHaveBeenLastCalledWith(EVALUATIONS_PATH, undefined)
  })
})

describe('R505 判据 D · 五张失败脸分开留名（真 HTML）', () => {
  it('401 / 403 / 503 / 500 各画自己那一句，HTML 两两不等', async () => {
    const faces = [EVAL_FACE_UNAUTHORIZED, EVAL_FACE_DENIED, EVAL_FACE_STORAGE, EVAL_FACE_FAILED]
    const rendered = []
    for (const face of faces) {
      const { html } = await renderFailure(REFUSALS[face])
      rendered.push(html)
      expect(html, '这一张脸没上屏：' + face).toContain(EVAL_TITLES[face])
      expect(html).toContain('data-face="' + face + '"')
      expect(count(html, 'evaluations-failure')).toBe(1)
    }
    for (let a = 0; a < rendered.length; a += 1) {
      for (let b = a + 1; b < rendered.length; b += 1) {
        expect(rendered[a], '两张脸塌成了一张：' + faces[a] + ' / ' + faces[b]).not.toBe(rendered[b])
      }
    }
    for (const face of EVAL_FACES) {
      expect(EVAL_TITLES, '脸谱名册里少这一张：' + face).toHaveProperty(face)
    }
  })

  it('403 与 503 不给「重试」：重放同一发既不会让权限长出来，也不会让报告目录变得可读', async () => {
    for (const face of [EVAL_FACE_UNAUTHORIZED, EVAL_FACE_DENIED, EVAL_FACE_STORAGE]) {
      const { html } = await renderFailure(REFUSALS[face])
      expect(html, face + ' 那张脸长出了重试按钮').not.toContain('ui-error-state__actions')
    }
    const plain = await renderFailure(REFUSALS.failed)
    expect(plain.html, '500 那张脸该留着重读一次').toContain('ui-error-state__actions')
  })

  it('读取失败时只显示中文提示，报告表与原始诊断不上屏', async () => {
    const extra = { response: { status: 500, data: { detail: {
      code: 'new_evaluation_debug_code', message: 'Report adapter threw at /srv/evaluation-data',
    } } } }
    for (const error of [...Object.values(REFUSALS), extra]) {
      const { html } = await renderFailure(error)
      expect(count(html, 'evaluations-reports')).toBe(0)
      expect(count(html, 'evaluations-sets')).toBe(0)
      expect(html).not.toContain(error.response.data.detail.message)
      expect(html).not.toContain(error.response.data.detail.code)
    }
  })

  it('200 但形状读不出：走形状脸，不滑成「一份报告都没有」', async () => {
    const { html } = await renderAfter(async bindings => {
      http.get.mockResolvedValue({ data: { status: EVAL_STATUS_REPORTS } })
      await bindings.loadIntoView()
    })
    expect(html).toContain(EVAL_TITLES[EVAL_FACE_MALFORMED])
    expect(html).not.toContain(EVAL_TITLES[EVAL_FACE_EMPTY])
    expect(count(html, 'evaluations-empty')).toBe(0)
    expect(html).toContain('ui-error-state__actions')
  })
})

describe('站内答题与比较', () => {
  it('展开题目和比较仍能看懂结果，且不输出测试编号、版本指纹或未知诊断', async () => {
    const { html } = await renderAfter(bindings => {
      const finished = { run_id: 'internal-run-id', created_at: '2026-12-11T10:20:00Z', status: 'completed' }
      bindings.runs.value = [finished, { ...finished, run_id: 'internal-previous-id' }]
      bindings.run.value = {
        ...finished, total: 2, processed: 2, error: 'technical_run_failure',
        conditions: { scope: 'raw_scope_value', code_revision: 'deadbeef', suite_version: 'deadbeef' },
        retry_of: 'source_run_internal_id',
        comparison: { comparable: false, different: ['model', 'internal_debug_field'], deltas: { internal_debug_metric: 0.5 } },
        report: {
          metrics: {},
          questions: [
            { id: 'first', question: '住宿额度是多少？', answer: '每晚 500 元。', correct: true },
            { id: 'second', question: '报销需要哪些资料？', error: 'internal_question_error' },
          ],
        },
      }
    }, EvaluationRuns)

    for (const content of ['住宿额度是多少？', '每晚 500 元。', '报销需要哪些资料？',
      '这次测试遇到了问题', '与以前的结果比较', '答题模型、其他测试条件']) {
      expect(html).toContain(content)
    }
    for (const diagnostic of ['technical_run_failure', 'raw_scope_value', 'deadbeef', 'source_run_internal_id',
      'internal_debug_field', 'internal_debug_metric', 'internal_question_error']) {
      expect(html).not.toContain(diagnostic)
    }
  })
})

describe('R505 交付卫生 · 这一屏不自造第二套真源', () => {
  it('运行时零外部请求、零位图、零裸色值（色值只归 theme.css）', () => {
    const source = panelSource()
    expect(source).not.toMatch(/https?:\/\/|\bwww\./i)
    expect(source).not.toMatch(/\.(png|jpe?g|gif|svg|webp)\b/i)
    expect(source).not.toMatch(/#[0-9a-fA-F]{3,8}\b/)
    expect(source).not.toMatch(/rgba?\(/)
    const styleBlock = /<style scoped>([\s\S]*?)<\/style>/.exec(source)
    expect(styleBlock, '样式块读不出来：这一屏的排版声明去哪儿了？').toBeTruthy()
    // 着色那一类只准引用 theme.css 里的令牌：裸色值（hex / rgb() / rgba() / hsl()）一枚都不许有，
    // 而 color / font-family 这类会着色的属性必须逐条走 var(--…) —— 令牌有没有定义由下面那圈钉。
    expect(styleBlock[1]).not.toMatch(/#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(/)
    for (const declaration of styleBlock[1].match(/(?:^|\n)\s*(?:color|background|background-color|border-color|font-family)\s*:\s*([^;]+);/g) || []) {
      expect(declaration, '样式块里有一枚不走令牌的着色声明：' + declaration.trim()).toContain('var(--')
    }
    for (const token of styleBlock[1].match(/var\(--[\w-]+\)/g) || []) {
      expect(read(THEME) + source, token + ' 没有定义').toContain(token)
    }
  })

  it('取数只在 lib/evaluations.js：壳里不许出现第二处出口地址或 axios', () => {
    const code = panelSource().replace(/<!--[\s\S]*?-->/g, '').replace(/\/\*[\s\S]*?\*\//g, '')
    for (const needle of ['axios', 'fetch(', 'http.get(', 'http.post(', '/api/v1/', "'" + EVALUATIONS_PATH + "'"]) {
      expect(code, '屏壳里出现了取数件：' + needle).not.toContain(needle)
    }
    expect(code).toMatch(/from '\.\.\/lib\/evaluations'/)
    const libSource = read(LIB)
    expect(libSource).toContain("EVALUATIONS_PATH = '" + EVALUATIONS_PATH + "'")
    expect(countText(libSource, "'" + EVALUATIONS_PATH + "'"), '出口地址在取数件里也不许出现第二遍').toBe(1)
  })

  it('屏上没有页级主标题：屏名只由路由表那一格说一次', () => {
    const source = panelSource()
    expect(source).not.toMatch(/<header\b[^>]*class="[^"]*\bpanel-head\b[^>]*>[\s\S]*?<h3\b/)
    expect(source).not.toMatch(/class="panel-hd"[\s\S]*?<strong>/)
    expect(source).not.toContain('<h2>' + evalRoute.meta.title + '</h2>')
    expect(source, '这一屏自己起了第二枚页级屏名').not.toContain('chat-screen-name')
  })
})
