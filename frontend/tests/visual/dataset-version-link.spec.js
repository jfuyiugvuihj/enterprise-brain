import { expect, test } from '@playwright/test'
import { hostDistFromDisk } from './support/static-site.js'

test('图谱数据证据只显示指定版本，当前文件由用户另行打开', async ({ page }, testInfo) => {
  if (testInfo.project.name === 'tablet-768') await page.setViewportSize({ width: 390, height: 844 })
  const filename = '销售与研发.csv'
  const version = 'historical-version-1'
  const href = '/data?' + new URLSearchParams({ filename, version })
  let pinnedVersion
  await hostDistFromDisk(page.context(), { apiReply: { status: 200, body: '{}' } })
  await page.addInitScript(() => {
    localStorage.setItem('eb_token', 'data-fixture')
    localStorage.setItem('eb_user', 'data-tester')
    localStorage.setItem('eb_role', 'manager')
  })
  await page.route('**/api/v1/**', route => {
    const url = new URL(route.request().url())
    if (url.pathname.endsWith('/account')) {
      return route.fulfill({ json: { username: 'data-tester', role: 'manager', must_change_password: false } })
    }
    if (url.pathname.endsWith('/project-graph/neighborhood')) {
      const focus = { kind: 'dataset', id: 'sales', version, label: filename, href, key: JSON.stringify(['dataset', 'sales', version]) }
      return route.fulfill({ json: { focus, nodes: [], edges: [], next_offset: null } })
    }
    if (url.pathname.endsWith('/data-files')) {
      return route.fulfill({ json: { files: [{ filename }] } })
    }
    if (url.pathname.endsWith('/preview')) {
      pinnedVersion = url.searchParams.get('version_id')
      if (pinnedVersion === 'no-access') {
        return route.fulfill({ status: 404, json: { detail: 'resource_not_found' } })
      }
      return route.fulfill({
        json: {
          filename,
          version_id: pinnedVersion || 'latest-version-2',
          columns: ['部门', '备注'],
          rows: [{ 部门: '销售部', 备注: pinnedVersion ? '原版本销售数据' : '当前销售数据' }],
          profile: {},
        },
      })
    }
    return route.fallback()
  })

  await page.goto('/project-graph?' + new URLSearchParams({ kind: 'dataset', id: 'sales', version }))
  const origin = page.locator('header').filter({ has: page.getByRole('heading', { name: filename, exact: true }) })
  await expect(origin).toContainText(version)
  await expect(page.getByText('没有可查看的直接关系', { exact: true })).toBeVisible()
  const original = origin.getByRole('link', { name: '打开原页' })
  await expect(original).toHaveAttribute('href', href)
  await original.click()
  const evidence = page.getByRole('region', { name: filename })
  await expect(evidence.getByRole('cell', { name: '原版本销售数据' })).toBeVisible()
  expect(pinnedVersion).toBe(version)
  await expect(evidence).toContainText(version)
  await expect(page.getByTestId('data-upload-input')).toHaveCount(0)
  await expect.poll(() => page.locator('body').evaluate(body => body.scrollWidth <= innerWidth)).toBe(true)

  await evidence.getByRole('link', { name: '查看当前文件' }).click()
  await expect(page.getByTestId('data-panel')).toBeVisible()
  await expect(page.getByTestId('data-upload-input')).toHaveCount(1)
  await expect.poll(() => pinnedVersion).toBe(null)

  await page.goto('/data?' + new URLSearchParams({ filename, version: 'no-access' }))
  await expect(page.getByText('此版本不存在或当前账号无法查看。')).toBeVisible()
  await expect(page.getByRole('table')).toHaveCount(0)
})
