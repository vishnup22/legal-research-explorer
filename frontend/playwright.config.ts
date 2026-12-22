import { defineConfig } from '@playwright/test'

// Defaults to the isolated test stack (docker-compose.test.yml), so saved reviews
// in the application are never changed by a test run.
export default defineConfig({
  testDir: './e2e',
  workers: 1,
  use: {
    baseURL: process.env.APP_URL ?? 'http://127.0.0.1:18080',
    viewport: { width: 1440, height: 900 },
  },
})
