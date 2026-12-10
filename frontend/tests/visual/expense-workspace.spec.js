import { expect, test } from '@playwright/test'
import { hostDistFromDisk } from './support/static-site.js'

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
  await detail.screenshot({ path: testInfo.outputPath('expense-detail.png') })
  if (narrow) {
    await expect(item).toBeHidden()
    await detail.getByRole('button', { name: '返回单据列表' }).click()
    await expect(item).toBeFocused()
  }
  await page.getByRole('button', { name: '新建费用申请' }).click()
  await page.getByLabel('费用类型').fill('培训')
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
  await page.getByRole('button', { name: /杭州客户拜访/ }).click()
  await expect(detail.getByText('用途已核对')).toBeVisible()
  await expect(detail.getByRole('button', { name: '批准' })).toHaveCount(0)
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
