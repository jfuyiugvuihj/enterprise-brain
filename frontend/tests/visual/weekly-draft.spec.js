import { test, expect } from '@playwright/test'
import { distReady, hostDistFromDisk } from './support/static-site.js'

const dataset = '销售台账.csv'
const policy = '费用制度.txt'
const priorQuestion = '2026-11-02至2026-11-08，按区域汇总净销售额（元），同时给出合计和记录数。'
const question = priorQuestion.replace('11-02至2026-11-08', '11-09至2026-11-15')
const sort = '表格请按区域名称排序。'
const answer = '净销售额合计：120 元，记录数：3。'
const dataVersion = 'sales:v1'

async function prepareWeeklyDraft(page) {
  if (test.info().project.name === 'tablet-768') await page.setViewportSize({ width: 390, height: 844 })
  const requestId = 'original-request'
  const sessionId = 'original-task'
  const calculation = {
    calculation_run_id: 'original-calculation', request_id: requestId, status: 'completed',
    started_at: '2026-11-09T00:00:00Z', dataset_version_id: dataVersion,
    parameters: { filename: dataset, session_id: sessionId, query: priorQuestion },
    result: { columns: ['区域'], analysis_scope: { period: '2026-11-02 至 2026-11-08（日期）' } },
  }
  await hostDistFromDisk(page.context(), { apiReply: { status: 200, body: '{}' } })
  await page.addInitScript(({ dataset, policy, priorQuestion, sessionId, requestId }) => {
    localStorage.setItem('eb_token', 'weekly-browser-fixture')
    localStorage.setItem('eb_user', 'weekly-tester')
    localStorage.setItem('eb_role', 'staff')
    localStorage.setItem('eb_sessions_v2', JSON.stringify({ activeId: sessionId,
      sessions: [{ id: sessionId, dataFilename: dataset, documentFilenames: [policy] }] }))
    localStorage.setItem(`eb_msg_${sessionId}`, JSON.stringify([
      { role: 'user', content: priorQuestion },
      { role: 'assistant', content: '上周已有计算结果。', request_id: requestId, serverDataFilename: dataset },
    ]))
  }, { dataset, policy, priorQuestion, sessionId, requestId })
  let latest = '2'
  const submitted = []
  await page.route('**/api/v1/**', async route => {
    const url = new URL(route.request().url())
    const path = url.pathname
    if (path.endsWith('/account')) {
      return route.fulfill({ json: { username: 'weekly-tester', role: 'staff', must_change_password: false } })
    }
    if (path.endsWith('/calculations')) return route.fulfill({ json: { items: [calculation] } })
    if (path.endsWith('/original-calculation/reuse')) {
      return route.fulfill({ json: { filename: dataset, version_id: dataVersion, profile: { columns: ['区域'] } } })
    }
    if (path.endsWith('/versions')) return route.fulfill({ json: { versions: [{ version: latest }] } })
    if (path.endsWith('/preview')) {
      expect(url.searchParams.get('expected_version')).toBe(latest)
      return route.fulfill({ json: { kind: 'text', text: `第 ${latest} 版费用制度原文` } })
    }
    if (!path.endsWith('/ask')) return route.fallback()
    const body = route.request().postDataJSON()
    submitted.push(body)
    if (body.expected_document_versions?.[policy] && body.expected_document_versions[policy] !== latest) {
      return route.fulfill({ status: 409, json: { detail: 'document_version_changed' } })
    }
    return route.fulfill({ contentType: 'text/event-stream', body: [
      `event: text\ndata: ${JSON.stringify({ content: answer })}\n\n`,
      `event: request.completed\ndata: ${JSON.stringify({ data: { data_filename: dataset } })}\n\n`,
    ].join('') })
  })
  await page.goto('/chat')
  await page.getByTestId('weekly-reuse').click({ timeout: 5000 })
  const draft = page.getByTestId('weekly-draft')
  await expect(draft).toContainText('2026-11-09 至 2026-11-15')
  async function pickPolicy(version) {
    await draft.getByTestId('weekly-preview-policy').click()
    await page.getByTestId('weekly-use-policy').click()
    await expect(draft).toContainText(`已选第 ${version} 版`)
  }
  return { draft, pickPolicy, submitted, publishNewVersion() { latest = '3' } }
}

test('周报排序保留已选依据，制度更新时停发，重新核对后报告沿用确认版本', async ({ page }) => {
  test.skip(!distReady(), '先构建 frontend/dist')
  const { draft, pickPolicy, submitted, publishNewVersion } = await prepareWeeklyDraft(page)
  await pickPolicy('2')
  await draft.scrollIntoViewIfNeeded()
  if (process.env.ROLE_SCREENSHOTS) await page.screenshot({ path: process.env.ROLE_SCREENSHOTS + '/weekly-' + page.viewportSize().width + '.png' })
  const input = page.getByTestId('chat-input')
  await input.fill(question + sort)
  await expect(draft).toContainText('已选第 2 版', { timeout: 1500 })
  await expect(draft).toContainText('2026-11-09 至 2026-11-15')
  publishNewVersion()
  await page.getByTestId('chat-send').click()
  await expect(page.getByTestId('chat-note')).toContainText('本轮未开始')
  expect(submitted[0]).toMatchObject({ expected_data_version_id: dataVersion,
    expected_document_versions: { [policy]: '2' }, document_filenames: [policy], weekly_data_only: false })
  await expect(input).toHaveValue(question + sort)
  await expect(page.getByTestId('context-generate-report')).toHaveCount(0)
  await pickPolicy('3')
  await page.getByTestId('chat-send').click()
  await expect(page.getByTestId('context-generate-report')).toBeVisible()
  expect(submitted[1].message).toContain(question + sort)
  await page.getByTestId('context-generate-report').click()
  await expect.poll(() => submitted.length).toBe(3)
  expect(submitted[2]).toMatchObject({ lane: 'report', expected_data_version_id: dataVersion,
    expected_document_versions: { [policy]: '3' }, document_filenames: [policy] })
  expect(submitted[2].message).toContain('经营周报 2026-11-09')
  expect(submitted[2].message).toContain(answer)
})

test('周报范围修改要确认，数据模式和期间继续随报告提交', async ({ page }) => {
  test.skip(!distReady(), '先构建 frontend/dist')
  const { draft, submitted } = await prepareWeeklyDraft(page)
  await draft.getByTestId('weekly-data-only').click()
  const input = page.getByTestId('chat-input')
  const changed = question.replace('按区域', '筛选华北，按区域')
  await input.fill(question + sort)
  await expect(draft).toContainText('已选择只分析数据')
  await expect(page.getByTestId('chat-send')).toBeEnabled()
  await input.fill(changed.replace('11-09', '11-10'))
  await expect(draft).toContainText('问题中的日期与周报期间不一致')
  await expect(page.getByTestId('chat-send')).toBeDisabled()
  await input.fill(changed)
  await expect(draft).toContainText('请核对修改后的统计条件', { timeout: 1500 })
  await input.press('Enter')
  expect(submitted).toHaveLength(0)
  await expect(draft).toContainText('已选择只分析数据')
  await draft.getByRole('button', { name: '确认统计条件' }).click()
  await input.fill(changed + '仅统计已确认订单。')
  await expect(page.getByTestId('chat-send')).toBeDisabled()
  await input.fill(changed)
  await page.getByTestId('chat-send').click()
  await expect(page.getByTestId('context-generate-report')).toBeVisible()
  expect(submitted[0]).toMatchObject({ message: changed, expected_data_version_id: dataVersion,
    expected_document_versions: {}, document_filenames: [], weekly_data_only: true })
  await page.getByTestId('context-generate-report').click()
  await expect.poll(() => submitted.length).toBe(2)
  expect(submitted[1]).toMatchObject({ lane: 'report', expected_data_version_id: dataVersion,
    expected_document_versions: {}, document_filenames: [], weekly_data_only: true })
  expect(submitted[1].message).toContain('经营周报 2026-11-09')
  expect(submitted[1].message).toContain(answer)
})

test('未修改的周报按选择的周正常发送和生成报告', async ({ page }) => {
  test.skip(!distReady(), '先构建 frontend/dist')
  const { draft, submitted } = await prepareWeeklyDraft(page)
  await draft.getByTestId('weekly-data-only').click()
  await draft.getByLabel('周开始日期').fill('2026-11-16')
  await expect(draft).toContainText('2026-11-16 至 2026-11-22')
  await page.getByTestId('chat-send').click()
  await expect(page.getByTestId('context-generate-report')).toBeVisible()
  expect(submitted[0]).toMatchObject({ lane: 'analysis', expected_data_version_id: dataVersion,
    expected_document_versions: {}, weekly_data_only: true })
  expect(submitted[0].message).toContain('2026-11-16至2026-11-22')
  await page.getByTestId('context-generate-report').click()
  await expect.poll(() => submitted.length).toBe(2)
  expect(submitted[1].message).toContain('经营周报 2026-11-16')
})
