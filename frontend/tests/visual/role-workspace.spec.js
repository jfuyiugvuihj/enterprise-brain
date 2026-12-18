import { expect, test } from '@playwright/test'
import { threePagePdf } from './support/three-page-pdf.js'
import { hostDistFromDisk } from './support/static-site.js'

async function capture(page, name) {
  const folder = process.env.ROLE_SCREENSHOTS
  if (folder) await page.screenshot({ path: folder + '/' + name + '-' + page.viewportSize().width + '.png' })
}

async function openAs(page, role, path = '/overview') {
  const paths = []
  await hostDistFromDisk(page.context(), { apiReply: { status: 200, body: '{}' } })
  await page.addInitScript(() => {
    localStorage.setItem('eb_token', 'local-test')
    localStorage.setItem('eb_role', 'admin')
  })
  await page.route('**/api/v1/**', route => {
    const pathname = new URL(route.request().url()).pathname.slice(7)
    paths.push(pathname)
    const reply = {
      '/account': { username: 'test-user', role, must_change_password: false },
      '/dashboard/summary': { documents: 4, documents_ready: 3, datasets: 5, pending_approvals: 2,
        ...(['manager', 'admin'].includes(role) ? { alerts: { total: 8, unread: 2 } } : {}) },
      '/documents/catalog': { documents: [{ filename: '差旅费用管理办法.pdf', parse_status: 'ready', index_status: 'indexed' }] },
      '/dashboard/trend': { period: 'month', buckets: 1, time_zone: 'Asia/Shanghai',
        series: [{ bucket: '2026-12', documents: 3, documents_ready: 3, datasets: 1 }],
        undated: { documents: 0, documents_ready: 0, datasets: 0 } },
      '/data-files': { files: [{ filename: '月度业务明细.xlsx' }] },
      '/alerts': { alerts: [] },
      '/users': { users: [] },
      '/admin/departments': { departments: [{ key: 'hr', name: '人力资源部' }, { key: 'finance', name: '财务部' }] },
      '/admin/job-roles': { job_roles: [], assignments: [] },
      '/notifications': { notifications: [{ id: 'alert:42', state: 'unread', source_type: 'alert', source_id: '42',
        title: '本周费用超出预算', detail: '请核对住宿费和交通费。' }], unread_total: 1, total: 1, is_exact: true },
      '/expense-workflows/access': { can_review: false },
    }[pathname]
    return reply ? route.fulfill({ json: reply }) : route.fallback()
  })
  await page.goto(path)
  await expect(page.getByTestId('topbar')).toBeVisible()
  return paths
}

for (const role of ['staff', 'manager', 'admin', 'auditor']) {
  test(role + ' 打开工作台后只出现可用的功能', async ({ page }) => {
    const paths = await openAs(page, role)
    const alerts = ['admin', 'manager'].includes(role)
    await expect(page.getByTestId('nav-admin')).toHaveCount(role === 'admin' ? 1 : 0)
    await expect(page.getByTestId('nav-insights')).toHaveCount(alerts ? 1 : 0)
    await expect(page.getByTestId('nav-approval')).toHaveCount(1)
    await expect(page.getByTestId('nav-audit-events')).toHaveCount(['admin', 'auditor'].includes(role) ? 1 : 0)
    if (role === 'auditor') {
      await expect(page.getByTestId('dashboard-panel')).toBeVisible()
      expect(paths.some(path => path.startsWith('/dashboard/'))).toBeFalsy()
    } else {
      await expect(page.getByTestId('dashboard-kpi-documents')).toContainText('4')
      await expect(page.getByTestId('dashboard-risk-card')).toHaveCount(alerts ? 1 : 0)
    }
    await expect(page.getByTestId('workspace-modules')).toBeVisible()
    for (const width of [1440, 390]) {
      await page.setViewportSize({ width, height: width === 390 ? 844 : 900 })
      await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
      if (process.env.ROLE_SCREENSHOTS) await page.screenshot({ path: process.env.ROLE_SCREENSHOTS + '/' + role + '-' + width + '.png' })
    }
    await page.getByTestId('mobile-nav-feed').click()
    await expect(page.getByTestId('document-upload-input')).toHaveCount(role === 'auditor' ? 0 : 1)
    const levels = page.getByTestId('document-classification-select')
    if (role === 'auditor') await expect(levels).toHaveCount(0)
    else {
      await expect(levels.locator('option')).toHaveCount({ staff: 1, manager: 2, admin: 3 }[role])
      if (alerts) {
        await levels.selectOption('2')
        await expect(page.getByTestId('document-classification-note')).toContainText('管理员及授权范围内的负责人、审计员')
      }
    }
    await page.getByTestId('mobile-menu-toggle').click()
    await expect(page.getByTestId('nav-approval')).toBeVisible()
    await page.getByTestId('nav-expense-approval').click()
    await expect(page.getByTestId('expense-workflow-panel')).toBeVisible()
    await expect(page.getByRole('button', { name: '新建费用申请' })).toHaveCount(role === 'auditor' ? 0 : 1)
  })
}

test('无权打开旧链接时不读取管理数据，可以回到自己的工作台', async ({ page }) => {
  const paths = await openAs(page, 'staff', '/audit/events')
  await expect(page.getByTestId('page-unavailable')).toBeVisible()
  expect(paths).not.toContain('/audit/events')
  await page.getByTestId('page-unavailable').getByRole('button', { name: '返回工作台' }).click()
  await expect(page.getByTestId('dashboard-panel')).toBeVisible()
})

test('个人设置写入失败、重读不同都保留输入，重新编辑不留下保存成功提示', async ({ page }) => {
  let attempt = 0
  const profile = { username: 'test-user', role: 'staff', position: '原职位', preferences: [], clearance: 1 }
  await page.route('**/api/v1/profile', route => {
    if (route.request().method() === 'PUT') {
      attempt++
      if (attempt === 1) return route.fulfill({ status: 500, json: { detail: '保存失败' } })
      if (attempt > 2) Object.assign(profile, route.request().postDataJSON())
    }
    return route.fulfill({ json: { profile } })
  })
  await openAs(page, 'staff', '/profile')
  const position = page.getByLabel('职位', { exact: true })
  const save = page.getByRole('button', { name: '保存', exact: true })
  await position.fill('业务主管')
  await save.click()
  await expect(page.getByTestId('profile-write-face')).toBeVisible()
  await expect(position).toHaveValue('业务主管')
  await save.click()
  await expect(page.getByText(/读取到的设置与提交内容不同/)).toBeVisible()
  await expect(position).toHaveValue('业务主管')
  await save.click()
  await expect(page.getByTestId('profile-saved')).toBeVisible()
  await position.fill('新草稿')
  await expect(page.getByTestId('profile-saved')).toHaveCount(0)
  await page.getByRole('button', { name: '恢复已保存的设置' }).click()
  await expect(position).toHaveValue('业务主管')
})

test('从申请表去自查，先填写再发起，自查后返回保留申请草稿', async ({ page }, testInfo) => {
  if (testInfo.project.name === 'tablet-768') await page.setViewportSize({ width: 390, height: 844 })
  const submissions = []
  await page.route('**/api/v1/approval/precheck', route => {
    const body = route.request().postDataJSON()
    submissions.push(body)
    return route.fulfill({ json: { ...body, status: '金额未超过所给标准', standard: 200 } })
  })
  await openAs(page, 'staff', '/expense-approval')
  await page.getByRole('button', { name: '新建费用申请' }).click()
  await page.getByTestId('expense-request-amount').fill('125')
  await page.getByTestId('expense-request-type').fill('住宿费')
  await page.getByTestId('expense-request-date').fill('2026-12-08')
  await page.getByRole('link', { name: '费用制度自查' }).click()
  await expect(page.getByPlaceholder('填写实际金额')).toHaveValue('125')
  await expect(page.getByPlaceholder('例如住宿费')).toHaveValue('住宿费')
  await expect(page.getByLabel('费用发生日期')).toHaveValue('2026-12-08')
  expect(page.url()).not.toContain('125')
  expect(submissions).toEqual([])
  await page.getByPlaceholder('例如住宿费').clear()
  const check = page.getByTestId('run-approval')
  await expect(check).toBeDisabled()
  await page.getByPlaceholder('填写实际金额').fill('120')
  await expect(check).toBeDisabled()
  await page.getByPlaceholder('例如住宿费').fill('住宿费')
  await expect(check).toBeEnabled()
  expect(submissions).toEqual([])
  await check.click()
  await expect(page.getByTestId('approval-standard')).toContainText('200')
  expect(submissions).toEqual([expect.objectContaining({ amount: 120, expense_type: '住宿费', retain_result: true })])
  await capture(page, 'selfcheck')
  await page.getByPlaceholder('填写实际金额').clear()
  await expect(page.getByTestId('approval-standard')).toHaveCount(0)
  await page.getByRole('button', { name: '返回费用申请' }).click()
  await expect(page.getByTestId('expense-request-amount')).toHaveValue('125')
  const goToChat = page.getByTestId('mobile-nav-chat')
  await page.setViewportSize({ width: 390, height: 844 })
  await goToChat.click()
  const input = page.getByTestId('chat-input')
  await expect(input).toBeVisible()
  await input.fill('尚未发送的工作问题')
  await page.getByTestId('mobile-menu-toggle').click()
  await page.getByTestId('nav-expense-approval').click()
  await expect(page.getByTestId('expense-request-amount')).toHaveValue('125')
  await goToChat.click()
  await expect(input).toHaveValue('尚未发送的工作问题')

  await page.route('**/api/v1/login', route => route.fulfill({
    json: { token: 'another-fixture', username: 'second-user', role: 'staff', must_change_password: false },
  }))
  await page.getByTestId('mobile-profile-trigger').click()
  await page.getByTestId('mobile-profile-menu').getByRole('button', { name: '退出登录' }).click()
  await page.getByTestId('login-username').fill('second-user')
  await page.getByTestId('login-password').fill('test-password')
  await page.getByTestId('login-submit').click()
  await expect(page.getByTestId('dashboard-panel')).toBeVisible()
  await goToChat.click()
  await expect(input).toHaveValue('')
  await page.getByTestId('mobile-menu-toggle').click()
  await page.getByTestId('nav-expense-approval').click()
  await page.getByRole('button', { name: '新建费用申请' }).click()
  await expect(page.getByTestId('expense-request-amount')).toHaveValue('')
})

test('从旧通知只读取当次确认结果，列表里同一对话的新待办不会串过来', async ({ page }, testInfo) => {
  if (testInfo.project.name === 'tablet-768') await page.setViewportSize({ width: 390, height: 844 })
  const ids = []
  await page.route('**/api/v1/hitl/pending**', route => route.fulfill({ json: {
    items: [{ session_id: 's', approval_id: 'new', status: 'awaiting', labels: ['新的操作'] }],
  } }))
  await page.route('**/api/v1/hitl/decision/s**', route => {
    ids.push(new URL(route.request().url()).searchParams.get('approval_id'))
    return route.fulfill({ json: { ledger_status: 'refused' } })
  })
  await openAs(page, 'staff', '/approval?session=s&approval=old')
  await expect(page.getByText('你已驳回这次操作。')).toBeVisible()
  await expect(page.getByTestId('hitl-rows')).toHaveCount(0)
  expect(ids).toEqual(['old'])
  await page.getByRole('button', { name: '返回全部待办' }).click()
  await expect(page.getByTestId('hitl-rows')).toContainText('新的操作')
  await capture(page, 'confirm')
})

test('成果预览下载失败后仍可关闭，Esc 和关闭按钮都回到原文件', async ({ page }, testInfo) => {
  if (testInfo.project.name === 'tablet-768') await page.setViewportSize({ width: 390, height: 844 })
  const content_url = '/api/v1/artifacts/report/content'
  await page.route('**/api/v1/artifacts?**', route => route.fulfill({ json: {
    artifacts: [{ artifact_id: 'report', filename: '销售分析.pdf', artifact_type: 'report', content_url }],
    total: 1, returned: 1, has_more: false,
  } }))
  await page.route('**' + content_url, route => route.fulfill({ body: threePagePdf(), contentType: 'application/pdf' }))
  await page.route('**/api/v1/artifacts/report/download-link', route => route.fulfill({ status: 500, json: {} }))
  await openAs(page, 'staff', '/artifacts')
  const opener = page.getByTestId('artifact-open')
  await opener.click()
  const preview = page.getByRole('dialog', { name: '销售分析.pdf' })
  await expect(preview).toBeVisible()
  await expect(preview.locator('canvas')).toHaveCount(3)
  await capture(page, 'preview')
  await preview.getByRole('button', { name: '下载', exact: true }).click()
  await expect(preview.getByRole('alert')).toBeVisible()
  await capture(page, 'preview-error')
  await page.keyboard.press('Escape')
  await expect(preview).toHaveCount(0)
  await expect(opener).toBeFocused()
  await opener.click()
  await expect(preview.getByRole('alert')).toHaveCount(0)
  await preview.getByRole('button', { name: '关闭' }).click()
  await expect(opener).toBeFocused()
})

test('趋势分析中切换数据和模板后能恢复原问题', async ({ page }, testInfo) => {
  if (testInfo.project.name === 'tablet-768') await page.setViewportSize({ width: 390, height: 844 })
  await openAs(page, 'staff', '/chat')
  const input = page.getByTestId('chat-input')
  await input.fill('原问题')
  await page.getByRole('button', { name: '选择分析模板', exact: true }).click()
  await page.getByTestId('assistant-template-trend').click()
  await expect(input).toHaveValue(/请分析变化趋势/)
  await capture(page, 'trend')
  await page.getByTestId('template-pick-data').click()
  await expect(page.getByRole('button', { name: '确认选择' })).toBeDisabled()
  await page.getByRole('radio', { name: '月度业务明细.xlsx' }).check()
  await page.getByRole('button', { name: '取消', exact: true }).click()
  await expect(page.getByText('尚未选择数据表')).toBeVisible()
  await page.getByTestId('template-pick-data').click()
  await page.getByRole('radio', { name: '月度业务明细.xlsx' }).check()
  await page.getByRole('button', { name: '确认选择' }).click()
  await capture(page, 'trend-selected')
  await page.getByTestId('template-pick-documents').click()
  await page.getByRole('checkbox', { name: '差旅费用管理办法.pdf' }).check()
  await page.getByRole('button', { name: '确认选择' }).click()
  await input.fill('按月统计')
  await page.getByRole('button', { name: '更换模板' }).click()
  await page.getByTestId('assistant-template-budget').click()
  await expect(page.getByText('月度业务明细.xlsx', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: '更换模板' }).click()
  await page.getByTestId('assistant-template-trend').click()
  await expect(input).toHaveValue('按月统计')
  await page.route('**/api/v1/data-files**', route => route.fulfill({ json: { files: [] } }))
  await page.route('**/api/v1/documents/catalog**', route => route.fulfill({ json: { documents: [] } }))
  for (const picker of ['template-pick-data', 'template-pick-documents']) {
    await page.getByTestId(picker).click()
    await expect(page.getByText(/之前选择的部分文件已不可用/)).toBeVisible()
    await expect(page.getByRole('button', { name: '确认选择' })).toBeDisabled()
    await page.getByRole('button', { name: '清空选择' }).click()
  }
  await expect(page.getByText('尚未选择数据表')).toBeVisible()
  await expect(page.getByRole('button', { name: '移除文档 差旅费用管理办法.pdf' })).toHaveCount(0)
  await expect(input).toHaveValue('按月统计')
  await input.clear()
  await expect(page.getByTestId('chat-send')).toBeDisabled()
  await page.getByRole('button', { name: '返回原对话' }).click()
  await expect(input).toHaveValue('原问题')
})

test('账号弹窗下拉不被裁切，Esc 先收起选项，关闭通知焦点回到消息', async ({ page }, testInfo) => {
  const narrow = testInfo.project.name === 'tablet-768'
  if (narrow) await page.setViewportSize({ width: 320, height: 650 })
  await openAs(page, 'admin', '/admin')
  await page.getByTestId('open-create').click()
  const modal = page.getByRole('dialog')
  const field = modal.getByRole('combobox', { name: '部门归属' })
  await expect(field).toContainText('暂不分配部门')
  await field.click()
  const option = modal.getByRole('option', { name: '财务部' })
  await expect(option).toBeInViewport({ ratio: .98 })
  await capture(page, 'create')
  await page.keyboard.press('Escape')
  await expect(option).toHaveCount(0)
  await expect(field).toBeFocused()
  await field.click()
  await option.click()
  await expect(field).toContainText('财务部')
  await page.getByTestId('cancel-create').click()
  const trigger = page.getByTestId(narrow ? 'mobile-nav-messages' : 'notification-trigger')
  await trigger.click()
  await expect(page.getByTestId('notification-row')).toContainText('本周费用超出预算')
  await capture(page, 'messages')
  await page.keyboard.press('Escape')
  await expect(trigger).toBeFocused()
  await trigger.click()
  await page.getByTestId('notification-close').click()
  await expect(trigger).toBeFocused()
})

test('模板选表失败后可以重试，发送时收起模板，问答历史显示实际答复', async ({ page }, testInfo) => {
  if (testInfo.project.name === 'tablet-768') await page.setViewportSize({ width: 390, height: 844 })
  await openAs(page, 'staff', '/chat')
  let attempts = 0
  await page.route('**/api/v1/data-files**', route => ++attempts === 1
    ? route.fulfill({ status: 503, json: {} })
    : route.fulfill({ json: { files: [{ filename: '本月销售.xlsx' }] } }))
  let complete
  const pending = new Promise(resolve => { complete = resolve })
  let body
  await page.route('**/api/v1/ask', async route => {
    body = route.request().postDataJSON()
    await pending
    return route.fulfill({ contentType: 'text/event-stream', body: [
      'event: text\ndata: {"content":"本月记录有 3 行。"}\n\n',
      'event: request.completed\ndata: {"data":{"data_filename":"本月销售.xlsx"}}\n\n',
    ].join('') })
  })
  await page.getByTestId('assistant-template-quality').click()
  await page.getByTestId('template-pick-data').click()
  await page.getByRole('button', { name: '重试', exact: true }).click()
  await page.getByRole('radio', { name: '本月销售.xlsx' }).check()
  await page.getByRole('button', { name: '确认选择' }).click()
  await page.getByTestId('chat-input').fill('本月有多少行？')
  await page.getByTestId('chat-send').click()
  await expect(page.getByTestId('chat-cancel')).toBeVisible()
  await expect(page.getByTestId('template-pick-data')).toHaveCount(0)
  await expect.poll(() => body).toMatchObject({ message: '本月有多少行？', lane: 'analysis', data_filename: '本月销售.xlsx' })
  complete()
  await expect(page.getByText('本月记录有 3 行。', { exact: true }).first()).toBeVisible()
  await expect(page.getByTestId('chat-input')).toBeEnabled()
  await capture(page, 'reply')
})
