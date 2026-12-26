import {defineConfig} from '@playwright/test'
const baseURL = process.env.EB_TEST_URL
if (!/^http:\/\/127\.0\.0\.1:(18801|18861|18871|18872)$/.test(baseURL || '') ||
    process.env.EB_TEST_SCOPE !== 'isolated') throw Error('需指定隔离验收实例')
export default defineConfig({
  testDir: './tests/integrations', workers: 1, retries: 0, timeout: 90000,
  outputDir:process.env.EB_TEST_TMP || 'test-results/integrations',
  use: { actionTimeout: 8000, baseURL, headless:true, viewport:{width:1440,height:900}, trace:'off', video:'off', screenshot:'off' }
})
