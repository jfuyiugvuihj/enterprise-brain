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
  await reference.getByTestId('source-open').click()

  const dialog = page.getByRole('dialog', { name: 'policy.pdf' })
  await expect(dialog).toContainText('版本 7')
  await expect(dialog).toContainText('引用位置：第 2 页')
  const sheet = dialog.getByTestId('pdf-sheet-scroll')
  await expect.poll(() => sheet.evaluate(element => {
    const pageTop = element.querySelector('[data-pdf-page="2"]').getBoundingClientRect().top
    return Math.abs(pageTop - element.getBoundingClientRect().top)
  })).toBeLessThan(3)
  expect(requestedVersions).toEqual(['7', '7'])
})
