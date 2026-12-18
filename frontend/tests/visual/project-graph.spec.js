import { expect, test } from '@playwright/test'
import { hostDistFromDisk } from './support/static-site.js'

function node(kind, id, version, label, href = null) {
  return { key: JSON.stringify([kind, id, version]), kind, id, version, label, href }
}

const metric = node('metric', 'expense-rate', 'v3', '费用超标率', '/data?filename=expense.csv')
const policy = node('document', 'expense-policy.pdf', '2', '费用管理制度.pdf', '/docs?document=expense-policy.pdf&version=2')
const rule = { ...node('rule', 'rule-4', '', '月度超标预警'), owner: 'finance-a' }
const report = { ...node('report', 'report-9', '', '八月费用报告', '/artifacts?artifact=report-9'), owner: 'finance-b' }

function edge(source, target, relation, label, text, href = null) {
  return { key: JSON.stringify([source.key, target.key, relation]), source: source.key, target: target.key, relation, label, evidence: { text, href } }
}

const defines = edge(policy, metric, 'defines_metric', '核实并发布为指标口径', '费用管理制度第八条', policy.href)
const uses = edge(metric, rule, 'uses_metric', '使用口径', '已发布规则引用 v3')
const produces = edge(rule, report, 'produces', '影响报告', '报告使用了告警规则')
const relatedReports = Array.from({ length: 8 }, (_, index) => node('report', 'related-' + index, '', '费用台账 ' + (index + 1)))
const reportUses = relatedReports.map(item => edge(metric, item, 'uses_metric', '使用口径', '报告使用了该规则'))

test('从工作区查计算规则的来源与使用方、沿规则展开并回到起点', async ({ page }, testInfo) => {
  if (testInfo.project.name === 'tablet-768') await page.setViewportSize({ width: 377, height: 820 })
  await hostDistFromDisk(page.context(), { apiReply: { status: 200, body: '{}' } })
  await page.addInitScript(() => {
    localStorage.setItem('eb_token', 'graph-fixture')
    localStorage.setItem('eb_user', 'graph-tester')
    localStorage.setItem('eb_role', 'staff')
  })
  let searchRequests = 0
  let reimbursementRequests = 0
  let expandAttempts = 0
  const policies = Array.from({ length: 25 }, (_, index) => node('document', 'rule-' + index, '1', '制度资料 ' + (index + 1)))
  await page.route('**/api/v1/**', async route => {
    const url = new URL(route.request().url())
    const p = url.searchParams
    if (url.pathname.endsWith('/account')) {
      return route.fulfill({ json: { username: 'graph-tester', role: 'staff', must_change_password: false } })
    }
    if (url.pathname.endsWith('/artifacts') && p.get('artifact_id') === report.id) {
      return route.fulfill({ json: { artifacts: [{ artifact_id: report.id, artifact_type: 'report', filename: '八月费用报告.pdf' }] } })
    }
    if (url.pathname.endsWith('/project-graph/nodes')) {
      searchRequests += 1
      if (p.get('q') === '报销' && ++reimbursementRequests === 1) {
        return route.fulfill({ status: 503, json: { detail: 'storage_unavailable' } })
      }
      const matches = p.get('q') === '制度' && p.get('kind') === 'document' ? policies
        : p.get('q') === '费用超标' && p.get('kind') === 'metric' ? [metric]
        : p.get('q') === '报销' ? [{ ...metric, matched_by_alias: true }] : []
      const offset = Number(p.get('offset'))
      const end = offset + Number(p.get('limit'))
      return route.fulfill({ json: { nodes: matches.slice(offset, end), next_offset: end < matches.length ? end : null } })
    }
    if (url.pathname.endsWith('/semantics/metrics')) {
      return route.fulfill({ json: { metrics: [
        { definition_version: 'v4', formula: 'SUM(其他版本专用)', provenance: { definition_id: metric.id } },
        { definition_version: 'v3', formula: 'AVG(超标率)', unit: '%', filters: { 状态: '已支付' }, provenance: { definition_id: metric.id } },
      ] } })
    }
    if (url.pathname.endsWith('/project-graph/neighborhood')) {
      expect(p.get('depth')).toBe('1')
      expect(p.get('limit')).toBe('8')
      const id = p.get('id')
      if (id === rule.id && ++expandAttempts === 1) {
        return route.fulfill({ status: 503, json: { detail: 'storage_unavailable' } })
      }
      if (id === metric.id && p.get('direction') === 'both') await new Promise(resolve => setTimeout(resolve, 300))
      const focus = [metric, rule, report].find(item => item.id === id && item.version === p.get('version'))
      if (!focus) return route.fulfill({ status: 404, json: { detail: 'not_found' } })
      const relations = id === rule.id || id === report.id ? [produces] : [
        ...(p.get('direction') === 'downstream' ? [] : [defines]),
        ...(p.get('direction') === 'upstream' ? [] : [uses]),
        ...(p.get('direction') === 'downstream' ? reportUses : []),
      ]
      const allowed = relations.filter(line => !p.get('relation') || line.relation === p.get('relation'))
      const offset = Number(p.get('offset'))
      const end = offset + Number(p.get('limit'))
      const edges = allowed.slice(offset, end)
      const nodes = [policy, metric, rule, report, ...relatedReports]
        .filter(item => edges.some(line => line.source === item.key || line.target === item.key))
      return route.fulfill({ json: { focus, nodes, edges, next_offset: end < allowed.length ? end : null } })
    }
    return route.fallback()
  })

  await page.goto('/overview')
  if (testInfo.project.name === 'tablet-768') await page.getByTestId('mobile-menu-toggle').click()
  const entry = page.getByRole('button', { name: '关系探索' })
  await expect(entry).toBeVisible()
  await entry.click()
  await expect(page).toHaveURL(/\/project-graph$/)
  await expect(page.getByText('先找一份资料或报告')).toBeVisible()
  expect(searchRequests).toBe(0)
  await page.getByLabel('按类型查找').selectOption('document')
  await page.getByLabel('搜索名称或编号').fill('制度')
  await page.getByRole('button', { name: '搜索', exact: true }).click()
  const results = page.getByRole('list', { name: '搜索结果' })
  await expect(results.getByRole('listitem')).toHaveCount(20)
  await page.getByRole('button', { name: '更多搜索结果' }).click()
  await expect(results.getByRole('listitem')).toHaveCount(25)
  await page.getByLabel('按类型查找').selectOption('metric')
  await page.getByLabel('搜索名称或编号').fill('费用超标')
  await page.getByRole('button', { name: '搜索', exact: true }).click()
  await page.getByRole('button', { name: '费用超标率 · 计算规则 · 版本 v3' }).click()
  await expect(page.getByText('正在读取「费用超标率」的关系…', { exact: true })).toBeVisible()
  await expect(page.getByRole('heading', { name: '费用超标率', exact: true })).toBeFocused()

  const canvas = page.getByRole('group', { name: '关系图画布' })
  await canvas.getByRole('button', { name: '关系：费用管理制度.pdf 定义规则 费用超标率' }).click()
  await expect(results).toHaveCount(0)
  await expect(page.getByText('费用管理制度第八条')).toBeVisible()
  await expect(page.getByText('计算「超标率」列的平均值')).toBeVisible()
  await expect(page.getByText('状态为已支付')).toBeVisible()
  await expect(page.getByText('其他版本专用', { exact: false })).toHaveCount(0)
  const sourceBox = await canvas.getByRole('button', { name: policy.label, exact: true }).boundingBox()
  const metricBox = await canvas.getByRole('button', { name: metric.label, exact: true }).boundingBox()
  const ruleBox = await canvas.getByRole('button', { name: rule.label, exact: true }).boundingBox()
  if (testInfo.project.name === 'tablet-768') {
    expect(sourceBox.y).toBeLessThan(metricBox.y)
    expect(metricBox.y).toBeLessThan(ruleBox.y)
    await page.setViewportSize({ width: 320, height: 760 })
    await expect.poll(() => page.locator('body').evaluate(body => body.scrollWidth <= innerWidth)).toBe(true)
    await page.setViewportSize({ width: 377, height: 820 })
  } else {
    expect(sourceBox.x).toBeLessThan(metricBox.x)
    expect(metricBox.x).toBeLessThan(ruleBox.x)
  }
  await expect(page.getByRole('link', { name: '查看依据原文' })).toHaveAttribute('href', policy.href)
  if (testInfo.project.name !== 'tablet-768') {
    await page.getByRole('button', { name: '放大', exact: true }).click()
    await expect(page.getByLabel('缩放比例')).toHaveText('125%')
    await page.getByRole('button', { name: '复位画布', exact: true }).click()
    const box = await canvas.boundingBox()
    const scene = canvas.locator('.graph-scene')
    const originalTransform = await scene.evaluate(element => element.style.transform)
    await page.mouse.move(box.x + 15, box.y + 30)
    await page.mouse.down()
    await page.mouse.move(box.x + 26, box.y + 39, { steps: 4 })
    await page.mouse.up()
    await expect.poll(() => scene.evaluate(element => element.style.transform)).not.toBe(originalTransform)
    await page.getByRole('button', { name: '复位画布', exact: true }).click()
  }
  await page.screenshot({ path: testInfo.outputPath('project-graph.png'), fullPage: true })

  const input = page.getByLabel('搜索名称或编号')
  await input.fill('没有这样的资料')
  await page.getByRole('button', { name: '搜索', exact: true }).click()
  await expect(page.getByText('没找到匹配结果', { exact: true })).toBeVisible()
  await expect(page.getByRole('link', { name: '去资料中心' })).toBeVisible()
  await expect(canvas).toHaveCount(0)
  await page.getByRole('button', { name: '返回原来的关系' }).click()
  await expect(canvas).toBeVisible()

  await input.fill('报销')
  await page.getByRole('button', { name: '搜索', exact: true }).click()
  await expect(page.getByText('搜索失败', { exact: true })).toBeVisible()
  await expect(canvas).toHaveCount(0)
  await input.fill('还没提交的新词')
  await page.getByRole('button', { name: '重试', exact: true }).click()
  await expect(page.getByText('“报销”的搜索结果', { exact: false }).first()).toBeVisible()
  await expect(page.getByText('相关规则', { exact: true })).toBeVisible()
  expect(reimbursementRequests).toBe(2)
  await page.getByRole('button', { name: '费用超标率 · 计算规则 · 版本 v3' }).click()
  await expect(canvas).toBeVisible()

  await page.getByRole('button', { name: '看谁在用' }).click()
  await expect(canvas.getByRole('button', { name: '月度超标预警', exact: true })).toBeVisible()
  await expect(canvas.getByRole('button', { name: /费用管理制度/ })).toHaveCount(0)
  await page.getByRole('button', { name: '清单', exact: true }).click()
  await expect(page.getByText('费用台账 7', { exact: true })).toBeVisible()
  await expect(page.getByText('费用台账 8', { exact: true })).toHaveCount(0)
  await page.getByRole('button', { name: '加载更多关系', exact: true }).click()
  await expect(page.getByText('费用台账 8', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: '展开 月度超标预警' }).click()
  await expect(page.getByRole('alert')).toContainText('当前已展开的关系仍可查看')
  await expect(page.getByText('月度超标预警', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: '重试加载关系' }).click()
  await expect(page.getByText('已展开 1 条新关系。')).toBeVisible()
  await expect(page.getByText('八月费用报告', { exact: true })).toBeVisible()
  await expect(page.getByRole('link', { name: '打开原页', exact: true }).last()).toHaveAttribute('href', report.href)
  const owner = page.getByLabel('按负责人筛选')
  await owner.selectOption('finance-b')
  await expect(page.getByText('八月费用报告', { exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: '展开 月度超标预警' })).toHaveCount(0)
  await owner.selectOption('')
  await page.getByLabel('关系类型').selectOption('uses_metric')
  await expect(page.getByText('八月费用报告', { exact: true })).toHaveCount(0)
  await page.getByRole('button', { name: '回到起点' }).click()
  await expect(page.getByLabel('关系类型')).toHaveValue('')
  await expect(page.getByLabel('已固定起点')).toContainText('费用超标率')
  await expect.poll(() => page.locator('body').evaluate(body => body.scrollWidth <= innerWidth)).toBe(true)
  await page.getByRole('button', { name: '展开 月度超标预警' }).click()
  const reportRow = page.getByRole('listitem').filter({ has: page.getByText('八月费用报告', { exact: true }) })
  const reportLink = reportRow.getByRole('link', { name: '打开原页', exact: true })
  await expect(reportLink).toHaveAttribute('href', report.href)
  await reportLink.click()
  await expect(page).toHaveURL(url => url.pathname === '/artifacts' && url.searchParams.get('artifact') === report.id)
  const artifact = page.getByTestId('artifact-item')
  await expect(artifact).toContainText('八月费用报告.pdf')
  await artifact.getByRole('link', { name: '查看计算依据' }).click()
  await expect(page.getByLabel('已固定起点')).toContainText('八月费用报告')
  await expect(page.getByRole('button', { name: '清单', exact: true })).toHaveAttribute('aria-pressed', 'true')
})

test('不可见深链只显示统一空态', async ({ page }) => {
  await hostDistFromDisk(page.context(), { apiReply: { status: 200, body: '{}' } })
  await page.addInitScript(() => {
    localStorage.setItem('eb_token', 'graph-fixture')
    localStorage.setItem('eb_user', 'graph-tester')
    localStorage.setItem('eb_role', 'staff')
  })
  await page.route('**/api/v1/account', route => route.fulfill({
    json: { username: 'graph-tester', role: 'staff', must_change_password: false },
  }))
  await page.route('**/api/v1/project-graph/neighborhood?*', route => route.fulfill({ status: 404, json: { detail: 'not_found' } }))
  await page.goto('/project-graph?kind=metric&id=private-key&version=v1&direction=downstream')
  await expect(page.getByText('此对象不可用。请从搜索结果选择起点。')).toBeVisible()
  await expect(page.getByLabel('已固定起点')).toHaveCount(0)
  await expect(page.locator('main')).not.toContainText('private-key')
})
