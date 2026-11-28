import { defineConfig } from '@playwright/test'

import accounts from './playwright.accounts.config'

/**
 * The browser suite for a backend that serves several engagements.
 *
 * The accounts suite's stack, started with a second engagement beside the fixture's own: the same
 * deployment under `auth.mode: required`, the same built bundle, the same host name. A run of its own
 * because a backend serves either one engagement at its plain addresses or several at
 * `/e/<engagement>/`, and the accounts specs are written for the first.
 *
 * `npm run test:e2e:accounts` runs it after the accounts suite.
 */
export const SECOND_ENGAGEMENT = 'ENG-SECOND'
process.env.E2E_SECOND_ENGAGEMENT = SECOND_ENGAGEMENT

export default defineConfig({ ...accounts, testDir: './tests/engagements' })
