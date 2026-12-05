import { expect, test } from '@playwright/test'
import { distReady, hostDistFromDisk } from './support/static-site.js'

test('mobile navigation returns when the keyboard closes with the question still focused', async ({ page }) => {
  test.skip(!distReady(), 'Build frontend/dist first')
  await page.setViewportSize({ width: 377, height: 812 })
  await hostDistFromDisk(page.context(), { apiReply: { status: 200, body: '{}' } })
  await page.addInitScript(() => {
    localStorage.setItem('eb_token', 'mobile-keyboard-fixture')
    localStorage.setItem('eb_user', 'mobile-keyboard-tester')
    localStorage.setItem('eb_role', 'manager')
  })
  await page.route('**/api/v1/account', route => route.fulfill({
    json: { username: 'mobile-keyboard-tester', role: 'manager', must_change_password: false },
  }))
  await page.goto('/chat')
  const input = page.getByTestId('chat-input')
  const feed = page.getByTestId('mobile-nav-feed')
  await expect(feed).toBeVisible()
  await input.focus()
  const setOccludedHeight = height => page.evaluate(value => {
    Object.defineProperty(visualViewport, 'height', { configurable: true, value: innerHeight - value })
    visualViewport.dispatchEvent(new Event('resize'))
  }, height)
  await setOccludedHeight(280)
  await expect(feed).toBeHidden()
  await setOccludedHeight(0)
  await expect(input).toBeFocused()
  await expect(feed).toBeVisible()
  await feed.click()
  await expect(page.getByTestId('feed-panel')).toBeVisible()
})
