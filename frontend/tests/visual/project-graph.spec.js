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

const defines = edge(policy, metric, 'defines', '规定口径', '费用管理制度第八条', policy.href)
const uses = edge(metric, rule, 'uses', '引用口径', '已发布规则引用 v3')
const produces = edge(rule, report, 'produces', '影响报告', '报告使用了告警规则')

test('从工作区查口径影响、沿规则展开并回到起点', async ({ page }, testInfo) => {
  if (testInfo.project.name === 'tablet-768') await page.setViewportSize({ width: 390, height: 844 })
  await hostDistFromDisk(page.context(), { apiReply: { status: 200, body: '{}' } })
  await page.addInitScript(() => {
    localStorage.setItem('eb_token', 'graph-fixture')
    localStorage.setItem('eb_user', 'graph-tester')
    localStorage.setItem('eb_role', 'employee')
  })
  await page.route('**/api/v1/**', route => {
    const url = new URL(route.request().url())
    const p = url.searchParams
    if (url.pathname.endsWith('/account')) {
      return route.fulfill({ json: { username: 'graph-tester', role: 'employee', must_change_password: false } })
    }
    if (url.pathname.endsWith('/artifacts') && p.get('artifact_id') === report.id) {
      return route.fulfill({ json: { artifacts: [{ artifact_id: report.id, artifact_type: 'report', filename: '八月费用报告.pdf' }] } })
    }
    if (url.pathname.endsWith('/project-graph/nodes')) {
      const matches = p.get('q') === '费用超标' && p.get('kind') === 'metric' ? [metric] : []
      return route.fulfill({ json: { nodes: matches, next_offset: null } })
    }
    if (url.pathname.endsWith('/project-graph/neighborhood')) {
      const id = p.get('id')
      const focus = [metric, rule, report].find(item => item.id === id && item.version === p.get('version'))
      if (!focus) return route.fulfill({ status: 404, json: { detail: 'not_found' } })
      const relations = id === rule.id || id === report.id ? [produces] : [
        ...(p.get('direction') === 'downstream' ? [] : [defines]),
        ...(p.get('direction') === 'upstream' ? [] : [uses]),
      ]
      const edges = relations.filter(line => !p.get('relation') || line.relation === p.get('relation'))
      const nodes = [policy, metric, rule, report].filter(item => edges.some(line => line.source === item.key || line.target === item.key))
      return route.fulfill({ json: { focus, nodes, edges, next_offset: null } })
    }
    return route.fallback()
  })

  await page.goto('/overview')
  if (testInfo.project.name === 'tablet-768') await page.getByTestId('mobile-menu-toggle').click()
  const entry = page.getByRole('button', { name: '关系探索' })
  await expect(entry).toBeVisible()
  await entry.click()
  await expect(page).toHaveURL(/\/project-graph$/)
  await page.getByLabel('对象类型', { exact: true }).selectOption('metric')
  await page.getByLabel('搜索对象').fill('费用超标')
  await page.getByRole('button', { name: '搜索', exact: true }).click()
  await page.getByRole('button', { name: '费用超标率 · 指标口径 · 版本 v3' }).click()

  const canvas = page.getByRole('group', { name: '关系图画布' })
  await canvas.getByRole('button', { name: '关系：费用管理制度.pdf 规定口径 费用超标率' }).click()
  await expect(page.getByText('费用管理制度第八条')).toBeVisible()
  await expect(page.getByRole('link', { name: '查看依据原文' })).toHaveAttribute('href', policy.href)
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
  await canvas.screenshot({ path: testInfo.outputPath('project-graph.png') })

  await page.getByLabel('探索方向').selectOption('downstream')
  await expect(canvas.getByRole('button', { name: '月度超标预警', exact: true })).toBeVisible()
  await expect(canvas.getByRole('button', { name: /费用管理制度/ })).toHaveCount(0)
  await page.getByRole('button', { name: '影响清单' }).click()
  await page.getByRole('button', { name: '展开 月度超标预警' }).click()
  await expect(page.getByText('八月费用报告', { exact: true })).toBeVisible()
  await expect(page.getByRole('link', { name: '打开原页', exact: true }).last()).toHaveAttribute('href', report.href)
  const owner = page.getByLabel('清单负责人')
  await owner.selectOption('finance-b')
  await expect(page.getByText('八月费用报告', { exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: '展开 月度超标预警' })).toHaveCount(0)
  await owner.selectOption('')
  await page.getByLabel('关系类型').selectOption('uses')
  await expect(page.getByText('八月费用报告', { exact: true })).toHaveCount(0)
  await page.getByRole('button', { name: '回到起点' }).click()
  await expect(page.getByLabel('关系类型')).toHaveValue('')
  await expect(page.getByLabel('已固定起点')).toContainText('费用超标率')
  await expect.poll(() => page.locator('body').evaluate(body => body.scrollWidth <= innerWidth)).toBe(true)
  await page.getByRole('button', { name: '展开 月度超标预警' }).click()
  await page.getByRole('link', { name: '打开原页', exact: true }).last().click()
  const artifact = page.getByTestId('artifact-item')
  await expect(artifact).toContainText('八月费用报告.pdf')
  await artifact.getByRole('link', { name: '查看计算依据' }).click()
  await expect(page.getByLabel('已固定起点')).toContainText('八月费用报告')
  await expect(page.getByRole('button', { name: '依据清单' })).toHaveAttribute('aria-pressed', 'true')
})

test('不可见深链只显示统一空态', async ({ page }) => {
  await hostDistFromDisk(page.context(), { apiReply: { status: 200, body: '{}' } })
  await page.addInitScript(() => {
    localStorage.setItem('eb_token', 'graph-fixture')
    localStorage.setItem('eb_user', 'graph-tester')
    localStorage.setItem('eb_role', 'employee')
  })
  await page.route('**/api/v1/account', route => route.fulfill({
    json: { username: 'graph-tester', role: 'employee', must_change_password: false },
  }))
  await page.route('**/api/v1/project-graph/neighborhood?*', route => route.fulfill({ status: 404, json: { detail: 'not_found' } }))
  await page.goto('/project-graph?kind=metric&id=private-key&version=v1&direction=downstream')
  await expect(page.getByText('此对象不可用。请从搜索结果选择起点。')).toBeVisible()
  await expect(page.getByLabel('已固定起点')).toHaveCount(0)
  await expect(page.locator('main')).not.toContainText('private-key')
})
