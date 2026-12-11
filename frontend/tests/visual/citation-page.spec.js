import { expect, test } from '@playwright/test'
import { hostDistFromDisk } from './support/static-site.js'

function threePagePdf() {
  const objects = [
    '<< /Type /Catalog /Pages 2 0 R >>',
    '<< /Type /Pages /Count 3 /Kids [3 0 R 4 0 R 5 0 R] >>',
    ...Array.from({ length: 3 }, () => '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 400 700] /Contents 6 0 R >>'),
    '<< /Length 0 >>\nstream\n\nendstream',
  ]
  let pdf = '%PDF-1.4\n'
  const offsets = objects.map((body, index) => {
    const offset = pdf.length
    pdf += `${index + 1} 0 obj\n${body}\nendobj\n`
    return String(offset).padStart(10, '0') + ' 00000 n \n'
  })
  const xref = pdf.length
  pdf += `xref\n0 7\n0000000000 65535 f \n${offsets.join('')}trailer\n<< /Size 7 /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`
  return Buffer.from(pdf, 'ascii')
}

test('opens the cited version at its page in a reopened conversation', async ({ page }) => {
  await hostDistFromDisk(page.context(), { apiReply: { status: 200, body: '{}' } })
  await page.addInitScript(() => {
    localStorage.setItem('eb_token', 'citation-fixture')
    localStorage.setItem('eb_user', 'citation-tester')
    localStorage.setItem('eb_role', 'manager')
  })
  const requestedVersions = []
  let previewUnavailable = false
  await page.route('**/api/v1/**', route => {
    const { pathname, searchParams } = new URL(route.request().url())
    if (pathname.endsWith('/account')) {
      return route.fulfill({ json: { username: 'citation-tester', role: 'manager', must_change_password: false } })
    }
    if (pathname.endsWith('/sessions/citation-history')) {
      return route.fulfill({ json: { messages: [
        { role: 'user', content: '查报销制度' },
        { role: 'assistant', content: '请核对原文。', sources: [
          { source: 'policy.pdf', document_version_id: 7, locator: { page: 2 } },
        ] },
      ] } })
    }
    if (pathname.endsWith('/documents/policy.pdf/preview')) {
      requestedVersions.push(searchParams.get('version_number'))
      if (previewUnavailable) return route.fulfill({ status: 503, json: { detail: 'storage_unavailable' } })
      return route.fulfill({ json: { kind: 'pdf' } })
    }
    if (pathname.endsWith('/documents/policy.pdf/file')) {
      requestedVersions.push(searchParams.get('version_number'))
      return route.fulfill({ body: threePagePdf(), contentType: 'application/pdf' })
    }
    return route.fallback()
  })
  await page.goto('/chat?session=citation-history')
  const reference = page.getByTestId('source-card').filter({ hasText: 'policy.pdf' })
  await expect(reference).toContainText('第 2 页')
  const opener = reference.getByTestId('source-open')
  const input = page.getByTestId('chat-input')
  await input.fill('这条资料还需要补充什么？')
  await opener.click()

  const dialog = page.getByRole('dialog', { name: 'policy.pdf' })
  await expect(dialog).toContainText('版本 7')
  await expect(dialog).toContainText('引用位置：第 2 页')
  const sheet = dialog.getByTestId('pdf-sheet-scroll')
  await expect.poll(() => sheet.evaluate(element => {
    const pageTop = element.querySelector('[data-pdf-page="2"]').getBoundingClientRect().top
    return Math.abs(pageTop - element.getBoundingClientRect().top)
  })).toBeLessThan(3)
  expect(requestedVersions).toEqual(['7', '7'])
  await expect(dialog.getByTestId('preview-close-x')).toBeFocused()
  await page.keyboard.press('Escape')
  await expect(dialog).toBeHidden()
  await expect(opener).toBeFocused()
  await expect(input).toHaveValue('这条资料还需要补充什么？')
  previewUnavailable = true
  await opener.click()
  await expect(dialog.locator('.preview-error')).toBeVisible()
  await expect(dialog.getByTestId('preview-close-x')).toBeFocused()
  await page.keyboard.press('Escape')
  await expect(dialog).toBeHidden()
  await expect(opener).toBeFocused()
  await expect(input).toHaveValue('这条资料还需要补充什么？')
})

test('opens versioned graph evidence at the linked page or text locator', async ({ page }, testInfo) => {
  if (testInfo.project.name === 'tablet-768') await page.setViewportSize({ width: 390, height: 844 })
  await hostDistFromDisk(page.context(), { apiReply: { status: 200, body: '{}' } })
  await page.addInitScript(() => {
    localStorage.setItem('eb_token', 'citation-fixture')
    localStorage.setItem('eb_user', 'citation-tester')
    localStorage.setItem('eb_role', 'manager')
  })
  const requestedVersions = []
  await page.route('**/api/v1/**', route => {
    const { pathname, searchParams } = new URL(route.request().url())
    if (pathname.endsWith('/account')) {
      return route.fulfill({ json: { username: 'citation-tester', role: 'manager', must_change_password: false } })
    }
    if (pathname.endsWith('/documents/policy.pdf/preview')) {
      requestedVersions.push(searchParams.get('version_number'))
      return route.fulfill({ json: { kind: 'pdf' } })
    }
    if (pathname.endsWith('/documents/policy.pdf/file')) {
      requestedVersions.push(searchParams.get('version_number'))
      return route.fulfill({ body: threePagePdf(), contentType: 'application/pdf' })
    }
    if (pathname.endsWith('/documents/instructions.txt/preview')) {
      requestedVersions.push(searchParams.get('version_number'))
      return route.fulfill({ json: { kind: 'text', text: '第 8 条　填写费用单。' } })
    }
    return route.fallback()
  })

  await page.goto('/docs?document=policy.pdf&version=7&page=2')
  const pdf = page.getByRole('dialog', { name: 'policy.pdf' })
  await expect(pdf).toContainText('版本 7')
  await expect(pdf).toContainText('引用位置：第 2 页')
  const sheet = pdf.getByTestId('pdf-sheet-scroll')
  await expect.poll(() => sheet.evaluate(element => {
    const pageTop = element.querySelector('[data-pdf-page="2"]').getBoundingClientRect().top
    return Math.abs(pageTop - element.getBoundingClientRect().top)
  })).toBeLessThan(3)
  await pdf.getByTestId('preview-close-x').click()
  await expect(page).toHaveURL(/\/feed\?tab=docs$/)

  await page.goto('/docs?' + new URLSearchParams({ document: 'instructions.txt', version: '3', section: '第 8 条' }))
  const text = page.getByRole('dialog', { name: 'instructions.txt' })
  await expect(text).toContainText('版本 3')
  await expect(text.getByTestId('document-text-location')).toHaveText('依据位置：第 8 条')
  expect(requestedVersions).toEqual(['7', '7', '3'])
})
