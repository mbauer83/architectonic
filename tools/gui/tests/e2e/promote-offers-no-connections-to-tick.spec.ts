/**
 * The Promote view asks for artifacts, not for connections.
 *
 * A promoted entity takes every relation it owns along, or the plan lists the relation as leaving. The view
 * offered each row's connections to tick all the same, and sent the ticks; nothing read them. The rows no
 * longer open onto connections and the plan is asked for with the artifacts alone.
 *
 * Read-only: the plan is computed and nothing is promoted.
 */
import { expect, test } from '@playwright/test'

const ENTITY = 'APP@1776149382.lmO0mp.gui-authoring-tool'
const SHOTS = process.env.B221_SHOTS

test('a row offers no connections, and the plan is asked for without any', async ({ page }) => {
  const asked = page.waitForRequest((request) => request.url().endsWith('/api/promote/plan'))
  await page.goto(`/promote?entity_id=${encodeURIComponent(ENTITY)}`)

  const stated = (await asked).postDataJSON() as Record<string, unknown>
  expect(stated.entity_ids).toEqual([ENTITY])
  expect(Object.keys(stated)).not.toContain('connection_ids')

  const row = page.locator('.entity-row').first()
  await expect(row).toBeVisible()
  await expect(page.getByTitle('Show connections')).toHaveCount(0)
  await row.locator('.row-main').click({ force: true })
  await expect(page.getByTitle('Hide connections')).toHaveCount(0)
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/promote-no-connections.png`, fullPage: true })
})
