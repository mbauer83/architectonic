import { defineConfig, devices } from '@playwright/test'

/**
 * The browser suite for the whole enterprise loop: promote, save, submit for review, review, decide, take back.
 *
 * A configuration of its own because every step writes: it promotes into the enterprise repository, pushes a
 * working branch to its remote and decides the review on `main`. The default suite runs against a developer's own
 * backend and must not do any of that. `tests/loop/startBackend.ts` starts `tools/quality/self_model_backend.py`
 * on a free port over a throwaway copy of the self-model — an ordinary deployment, not in admin mode, whose one
 * user holds every role — and removes it afterwards. The steps depend on each other, so the run is one spec, in
 * order.
 *
 * It serves the built bundle in `dist/`: run `npm run build` first.
 */
export default defineConfig({
  testDir: './tests/loop',
  testMatch: /.*\.spec\.ts/,
  globalSetup: './tests/loop/startBackend.ts',
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: 0,
  workers: 1,
  timeout: 240_000,
  reporter: process.env.CI ? [['github'], ['list']] : 'list',
  use: { ...devices['Desktop Chrome'], trace: 'retain-on-failure', viewport: { width: 1440, height: 900 } },
})
