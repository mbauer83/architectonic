import { defineConfig, devices } from '@playwright/test'

/**
 * The browser suite for the Review page, on a deployment that can carry out reviews of the enterprise repository.
 *
 * A configuration of its own because the Review page holds something only when an engagement has published a
 * working branch to the enterprise remote, which the default suite's backend on :8000 has not, and because the
 * run decides it. `tests/review/startBackend.ts` starts `tools/quality/review_backend.py` on a free port
 * over a throwaway workspace with one review open, and stops it afterwards. Each run decides that review, so
 * the run is one spec, in order.
 *
 * It serves the built bundle in `dist/`: run `npm run build` first.
 */
export default defineConfig({
  testDir: './tests/review',
  testMatch: /.*\.spec\.ts/,
  globalSetup: './tests/review/startBackend.ts',
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: 0,
  workers: 1,
  reporter: process.env.CI ? [['github'], ['list']] : 'list',
  use: { ...devices['Desktop Chrome'], trace: 'retain-on-failure', viewport: { width: 1440, height: 900 } },
})
