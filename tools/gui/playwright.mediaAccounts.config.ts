import { defineConfig } from '@playwright/test'

import engagements from './playwright.engagements.config'

/**
 * The documentation's figures of the pages only a deployment with accounts has: Administration, the
 * account's access tokens, the engagement switch.
 *
 * `npm run media` shoots a single-user backend, which serves none of them. This run stands on the
 * stack of the suite for several engagements — the fixture backend under `auth.mode: required`, two
 * engagements, the built bundle — and shoots as the media project does: the same window at twice the
 * pixel density, written to `docs/media/` and recorded in its manifest by the same helpers. A capture
 * adds to the manifest, so the two runs compose in either order.
 *
 * A configuration of its own for the reason the accounts suite has one: the run starts and stops its
 * own backend. Its specs live in `tests/mediaAccounts/`, outside the directories the other
 * configurations collect, so neither browser suite shoots figures and `npm run media` does not start
 * these without their deployment.
 *
 * `npm run media:accounts` runs it. Run `npm run build` first.
 */
export default defineConfig({
  ...engagements,
  testDir: './tests/mediaAccounts',
  use: { ...engagements.use, viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 },
})
