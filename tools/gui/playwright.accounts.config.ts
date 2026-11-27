import { defineConfig, devices } from '@playwright/test'

/**
 * The browser suite for a deployment that serves accounts.
 *
 * A configuration of its own, not a project of the default one, because the two runs stand on
 * different stacks. The default suite drives the developer's or CI's single-user backend on :8000 and
 * its preflight insists on that backend's bundle, schemas and open assurance store. This one starts a
 * backend for itself — `auth.mode: required`, plain HTTP, a throwaway workspace, a free port — and
 * stops it afterwards (`tests/accounts/startBackend.ts`).
 *
 * The browser addresses that backend as `http://arch-accounts.test:<port>`, a host name of its own
 * resolved to the loopback by a Chromium flag. That is the first deployment shape there is: an
 * intranet host over HTTP, which is **not a secure context**, unlike `localhost`. A page that uses a
 * secure-context-only browser API without a fallback works in the default suite and fails here.
 *
 * It serves the built bundle in `dist/`: run `npm run build` first.
 */
export const ACCOUNTS_HOST = 'arch-accounts.test'

export default defineConfig({
  testDir: './tests/accounts',
  testMatch: /.*\.spec\.ts/,
  globalSetup: './tests/accounts/startBackend.ts',
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  workers: 1,
  reporter: process.env.CI ? [['github'], ['list']] : 'list',
  use: {
    ...devices['Desktop Chrome'],
    trace: 'on-first-retry',
    viewport: { width: 1440, height: 900 },
    launchOptions: { args: [`--host-resolver-rules=MAP ${ACCOUNTS_HOST} 127.0.0.1`] },
  },
})
