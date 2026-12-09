import { expect, test } from '@playwright/test'
import { hostDistFromDisk } from './support/static-site.js'

const policy = '差旅报销制度.txt'
const form = '差旅报销单.txt'
const authority = '费用管理办法.txt'
const review = {
  verification_state: 'verified',
  verified_document: authority,
  verified_document_version: 3,
  verified_section: '第 8 条 · 报销材料',
  status: 'confirmed',
}

test('从资料预览探索已复核关系、缩放并打开核实版本', async ({ page }, testInfo) => {
  const narrow = testInfo.project.name === 'tablet-768'
  if (narrow) await page.setViewportSize({ width: 390, height: 760 })
  await hostDistFromDisk(page.context(), { apiReply: { status: 200, body: '{}' } })
  await page.addInitScript(() => {
    localStorage.setItem('eb_token', 'graph-fixture')
    localStorage.setItem('eb_user', 'graph-tester')
    localStorage.setItem('eb_role', 'employee')
  })
  await page.route('**/api/v1/**', route => {
    const url = new URL(route.request().url())
    const path = decodeURIComponent(url.pathname)
    if (path.endsWith('/account')) {
      return route.fulfill({ json: { username: 'graph-tester', role: 'employee', must_change_password: false } })
    }
    if (path.endsWith('/documents/catalog')) {
      return route.fulfill({ json: { documents: [policy, form, authority].map(filename => ({ filename })) } })
    }
    if (path.endsWith('/preview')) {
      return route.fulfill({ json: { kind: 'text', text: '当前资料：' + path.split('/').at(-2) } })
    }
    if (!path.endsWith('/knowledge-graph/relations')) return route.fallback()
    const name = url.searchParams.get('document')
    const relations = name === policy ? [
      { ...review, relation_id: 'out', source_entity: policy, relation: '要求填写', target: form },
      { ...review, relation_id: 'in', source_entity: '研发部', relation: '执行', target: policy },
      { ...review, relation_id: 'ref', source_entity: policy, relation: '引用', target: authority },
      { relation_id: 'draft', source_entity: policy, relation: '候选关系', target: '未核实实体' },
      { ...review, relation_id: 'disabled', status: 'disabled', source_entity: policy, relation: '已停用', target: '停用实体' },
    ] : []
    return route.fulfill({ json: { relations } })
  })

  await page.goto('/docs?' + new URLSearchParams({ document: policy, version: '2' }))
  const preview = page.getByRole('dialog', { name: policy })
  await expect(preview).toContainText('当前资料：' + policy)
  await preview.getByRole('button', { name: '查看关系图' }).click()
  const graph = preview.getByRole('region', { name: '资料关系图' })
  await expect(graph).toContainText(form)
  await expect(graph).toContainText('研发部')
  await expect(graph).not.toContainText('未核实实体')
  await expect(graph).not.toContainText('停用实体')
  await graph.getByRole('button', { name: '放大', exact: true }).click()
  await expect(graph.getByLabel('缩放比例')).toHaveText('125%')
  await graph.getByRole('button', { name: '缩小', exact: true }).click()
  await expect(graph.getByLabel('缩放比例')).toHaveText('100%')
  const canvas = graph.getByRole('group', { name: '关系图画布' })
  const bounds = await canvas.boundingBox()
  await page.mouse.move(bounds.x + 15, bounds.y + 30)
  await page.mouse.wheel(0, -130)
  await expect.poll(async () => parseInt(await graph.getByLabel('缩放比例').textContent())).toBeGreaterThan(100)
  const scene = canvas.locator('.graph-scene')
  const beforeDrag = await scene.evaluate(element => element.style.transform)
  await page.mouse.down()
  await page.mouse.move(bounds.x + 55, bounds.y + 52, { steps: 4 })
  await page.mouse.up()
  await expect.poll(() => scene.evaluate(element => element.style.transform)).not.toBe(beforeDrag)
  const reset = graph.getByRole('button', { name: '复位', exact: true })
  await reset.click()
  await expect(graph.getByLabel('缩放比例')).toHaveText('100%')
  if (narrow) {
    const cdp = await page.context().newCDPSession(page)
    await cdp.send('Emulation.setTouchEmulationEnabled', { enabled: true, maxTouchPoints: 2 })
    const { x, y } = await canvas.boundingBox()
    await cdp.send('Input.dispatchTouchEvent', {
      type: 'touchStart', touchPoints: [{ x: x + 90, y: y + 70, id: 1 }, { x: x + 190, y: y + 70, id: 2 }],
    })
    await cdp.send('Input.dispatchTouchEvent', {
      type: 'touchMove', touchPoints: [{ x: x + 55, y: y + 70, id: 1 }, { x: x + 220, y: y + 70, id: 2 }],
    })
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] })
    await expect.poll(async () => parseInt(await graph.getByLabel('缩放比例').textContent())).toBeGreaterThan(100)
    await cdp.send('Emulation.setTouchEmulationEnabled', { enabled: false })
    await cdp.detach()
    await reset.click()
  }
  await graph.getByRole('button', { name: '关系：' + policy + ' 要求填写 ' + form }).click()
  await expect(graph).toContainText('第 8 条 · 报销材料')
  await graph.screenshot({ path: testInfo.outputPath('document-graph.png') })

  const evidenceRequest = page.waitForRequest(request => {
    const url = new URL(request.url())
    return decodeURIComponent(url.pathname).endsWith('/' + authority + '/preview') &&
      url.searchParams.get('version_number') === '3'
  })
  await graph.getByRole('button', { name: '查看核实原文' }).click()
  await evidenceRequest
  await expect(page.getByRole('dialog', { name: authority })).toContainText('版本 3')
  await page.getByRole('button', { name: '回到《' + policy + '》' }).click()
  await preview.getByRole('button', { name: '查看关系图' }).click()
  await graph.getByRole('button', { name: '打开《' + form + '》' }).click()
  const formPreview = page.getByRole('dialog', { name: form })
  await expect(formPreview.getByRole('region', { name: '资料关系图' })).toContainText('这份资料暂无已核实的关系')
  await formPreview.getByRole('button', { name: '回到《' + policy + '》' }).click()
  await expect(graph).toContainText('研发部')
})
