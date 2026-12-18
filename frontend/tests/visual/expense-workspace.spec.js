import { expect, test } from '@playwright/test'
import { hostDistFromDisk } from './support/static-site.js'

async function capture(page, name) {
  const folder = process.env.ROLE_SCREENSHOTS
  if (folder) await page.screenshot({ path: folder + '/' + name + '-' + page.viewportSize().width + '.png' })
}

const baseRequest = {
  id: 'expense-0123', expense_type: '杭州客户拜访', amount: '1280.50',
  expense_date: '2026-12-07', created_at: '2026-12-08T03:00:00Z',
  department_name: '企业销售部', applicant: 'sales-chen', description: '客户现场培训后的往返交通和住宿。',
  status: 'pending', current_step: 1, current_approver: 'sales-reviewer',
  steps: [
    { sequence: 1, scope: 'department', status: 'pending', approver: 'sales-reviewer' },
    { sequence: 2, scope: 'finance', status: 'waiting', approver: 'finance-lin' },
  ],
}

async function openWorkspace(page, { reviewer = false, narrow = false, conflict = false } = {}) {
  if (narrow) await page.setViewportSize({ width: 390, height: 844 })
  await hostDistFromDisk(page.context(), { apiReply: { status: 200, body: '{}' } })
  const role = reviewer ? 'manager' : 'staff'
  await page.addInitScript(role => {
    localStorage.setItem('eb_token', 'expense-fixture')
    localStorage.setItem('eb_user', role === 'manager' ? 'sales-reviewer' : 'sales-chen')
    localStorage.setItem('eb_role', role)
  }, role)

  let handled
  let decision
  await page.route('**/api/v1/**', route => {
    const url = new URL(route.request().url())
    if (url.pathname.endsWith('/account')) {
      return route.fulfill({ json: { username: reviewer ? 'sales-reviewer' : 'sales-chen', role, must_change_password: false } })
    }
    if (url.pathname.endsWith('/expense-workflows/access')) return route.fulfill({ json: { can_review: reviewer } })
    if (url.pathname.endsWith('/expense-workflows/requests')) {
      const view = url.searchParams.get('view')
      const requests = view === 'handled' ? [handled].filter(Boolean) : handled ? [] : [
        { ...baseRequest, can_decide: reviewer, can_withdraw: !reviewer },
      ]
      return route.fulfill({ json: { requests, next_offset: null } })
    }
    if (url.pathname.endsWith('/decision')) {
      decision = route.request().postDataJSON()
      if (conflict) {
        conflict = false
        return route.fulfill({ status: 409, json: { detail: '申请已处理或进入下一环节，请重新读取。' } })
      }
      const approved = decision.decision === 'approve'
      const performed = { ...baseRequest.steps[0], status: approved ? 'approved' : 'rejected',
        note: decision.note, decided_at: '2026-12-09T03:00:00Z' }
      const response = { ...baseRequest, status: approved ? 'pending' : 'rejected',
        current_step: approved ? 2 : 1, current_approver: approved ? 'finance-lin' : null,
        can_decide: false, steps: [performed, baseRequest.steps[1]] }
      handled = { ...response, handled_step: 1, steps: [performed] }
      return route.fulfill({ json: response })
    }
    return route.fallback()
  })
  await page.goto(reviewer ? '/approval' : '/expense-approval')
  if (reviewer) await page.getByTestId('expense-review-tab').click()
  return () => decision
}

test('申请人从单据列表查看进度，新申请不会挤占列表且可继续填写', async ({ page }, testInfo) => {
  const narrow = testInfo.project.name === 'tablet-768'
  await openWorkspace(page, { narrow })
  const item = page.getByRole('button', { name: /杭州客户拜访/ })
  await expect(item).toBeVisible()
  await expect(page.getByTestId('expense-request-form')).toBeHidden()
  await item.click()
  const detail = page.getByTestId('expense-request-detail')
  await expect(detail.getByText('客户现场培训后的往返交通和住宿。')).toBeVisible()
  await expect(detail.getByText('部门一审', { exact: true })).toBeVisible()
  await expect(detail.getByText('财务复核', { exact: true })).toBeVisible()
  await expect(detail.getByRole('button', { name: '批准' })).toHaveCount(0)
  await capture(page, 'applicant')
  await detail.screenshot({ path: testInfo.outputPath('expense-detail.png') })
  await expect(item).toBeHidden()
  await detail.getByRole('button', { name: '返回单据列表' }).click()
  await expect(item).toBeFocused()
  await page.getByRole('button', { name: '新建费用申请' }).click()
  await page.getByLabel('费用类型').fill('培训')
  await capture(page, 'form')
  await page.getByRole('button', { name: '收起表单' }).click()
  await expect(page.getByRole('button', { name: '新建费用申请' })).toBeFocused()
  await page.getByRole('button', { name: '新建费用申请' }).click()
  await expect(page.getByLabel('费用类型')).toHaveValue('培训')
  await expect.poll(() => page.locator('body').evaluate(body => body.scrollWidth <= innerWidth)).toBe(true)
})

test('部门一审转交财务后退出待办，审批人能从已处理读回自己的意见', async ({ page }, testInfo) => {
  const getDecision = await openWorkspace(page, { reviewer: true, narrow: testInfo.project.name === 'tablet-768' })
  await page.getByRole('button', { name: /杭州客户拜访/ }).click()
  const detail = page.getByTestId('expense-request-detail')
  await expect(detail.getByText('批准后转交财务复核')).toBeVisible()
  await capture(page, 'approval')
  await detail.getByRole('button', { name: '驳回' }).click()
  await expect(detail.getByRole('alert')).toHaveText('请填写驳回理由。')
  expect(getDecision()).toBeUndefined()
  await detail.getByLabel('审批意见').fill('用途已核对')
  await expect(detail.getByRole('alert')).toHaveCount(0)
  await detail.screenshot({ path: testInfo.outputPath('expense-review.png') })
  await detail.getByRole('button', { name: '批准', exact: true }).click()
  await expect(page.getByText('已批准部门一审，单据已转财务复核。')).toBeVisible()
  await expect(page.getByRole('button', { name: /杭州客户拜访/ })).toHaveCount(0)
  await page.getByRole('button', { name: '已处理' }).click()
  await expect(page.getByTestId('expense-request-row')).toContainText('部门一审已通过')
  await page.getByRole('button', { name: /杭州客户拜访/ }).click()
  await expect(detail.getByText('用途已核对')).toBeVisible()
  await expect(detail.getByRole('button', { name: '批准' })).toHaveCount(0)
  await expect(detail.getByTestId('expense-request-status')).toHaveText('部门一审已通过')
  await capture(page, 'handled')
  expect(getDecision()).toMatchObject({ decision: 'approve', expected_step: 1, note: '用途已核对' })
})

test('当前单据有冲突时停用操作，刷新后保留已写审批意见', async ({ page }, testInfo) => {
  await openWorkspace(page, { reviewer: true, conflict: true, narrow: testInfo.project.name === 'tablet-768' })
  await page.getByRole('button', { name: /杭州客户拜访/ }).click()
  const detail = page.getByTestId('expense-request-detail')
  await detail.getByLabel('审批意见').fill('复查用的意见')
  const approve = detail.getByRole('button', { name: '批准', exact: true })
  await approve.click()
  await expect(detail.getByRole('alert')).toContainText('请重新读取')
  await expect(approve).toBeDisabled()
  await detail.getByRole('button', { name: '刷新当前单据' }).click()
  await expect(detail.getByLabel('审批意见')).toHaveValue('复查用的意见')
  await expect(approve).toBeEnabled()
})

for (const alreadySubmitted of [false, true]) {
  test(`费用提交丢失回执后${alreadySubmitted ? '找回已保存的单据' : '用原内容安全重试'}`, async ({ page }, testInfo) => {
    await openWorkspace(page, { narrow: testInfo.project.name === 'tablet-768' })
    const submissions = []
    const receipt = { ...baseRequest, id: 'expense-new', expense_type: '异地培训' }
    await page.route('**/api/v1/expense-workflows/requests**', route => {
      const request = route.request()
      const url = new URL(request.url())
      if (url.pathname.includes('/submissions/')) {
        if (alreadySubmitted && submissions.length) return route.fulfill({ json: receipt })
        return route.fulfill({ status: 404, json: { detail: '未找到申请' } })
      }
      if (url.pathname.endsWith('/requests') && request.method() === 'POST') {
        submissions.push(request.postDataJSON())
        if (submissions.length === 1) return route.abort('connectionreset')
        return route.fulfill({ status: 201, json: receipt })
      }
      if (url.pathname.endsWith('/requests') && submissions.length > 1) {
        return route.fulfill({ json: { requests: [receipt], next_offset: null } })
      }
      return route.fallback()
    })
    await page.getByRole('button', { name: '新建费用申请' }).click()
    await page.getByTestId('expense-request-amount').fill('380')
    await page.getByLabel('费用类型').fill('异地培训')
    await page.getByTestId('expense-request-date').fill('2026-12-09')
    await page.getByLabel('费用用途').fill('交通费用')
    await page.getByTestId('expense-request-submit').click()
    if (alreadySubmitted) {
      await expect(page.getByText('已找到上次提交的费用申请，请核对单据。')).toBeVisible()
      await expect(page.getByTestId('expense-request-detail')).toContainText('异地培训')
      expect(submissions).toHaveLength(1)
      return
    }
    await expect(page.getByText('暂时无法确认是否提交成功。', { exact: false })).toBeVisible()
    await page.reload()
    await expect(page.getByLabel('费用用途')).toHaveValue('交通费用')
    await expect(page.getByLabel('费用用途')).toBeDisabled()
    await page.getByRole('button', { name: '用原内容重试' }).click()
    await expect(page.getByText('费用申请已提交。')).toBeVisible()
    expect(submissions).toHaveLength(2)
    expect(submissions[1]).toEqual(submissions[0])
  })
}

test('最窄手机查看最后一笔撤回申请，返回列表后该行仍在底栏上方', async ({ page }) => {
  await openWorkspace(page)
  await page.setViewportSize({ width: 320, height: 650 })
  await page.route('**/api/v1/expense-workflows/requests**', route => route.fulfill({ json: {
    requests: Array.from({ length: 12 }, (_, i) => ({ ...baseRequest, id: 'withdrawn-' + i, status: 'withdrawn',
      current_approver: null, steps: [{ ...baseRequest.steps[0], status: 'withdrawn', decided_at: '2026-12-09T03:00:00Z' },
        { ...baseRequest.steps[1], status: 'skipped' }] })), next_offset: null,
  } }))
  await page.getByTestId('expense-request-refresh').click()
  await page.getByRole('button', { name: '已结束' }).click()
  const last = page.getByTestId('expense-request-row').last()
  await last.click()
  await expect(page.getByTestId('expense-request-detail')).toContainText('申请人 sales-chen 已撤回')
  await page.getByRole('button', { name: '返回单据列表' }).click()
  await expect(last).toBeFocused()
  await expect.poll(async () => {
    const row = await last.boundingBox()
    const bar = await page.getByTestId('mobile-bottom-nav').boundingBox()
    return row.y + row.height - bar.y
  }).toBeLessThanOrEqual(0)
  await capture(page, 'withdrawn-list')
})
