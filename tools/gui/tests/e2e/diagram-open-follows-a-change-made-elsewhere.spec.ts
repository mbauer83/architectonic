/**
 * A diagram open on its page while it is changed elsewhere (B223 #74, #77): read, the picture follows; edited
 * with nothing unsaved, the canvas follows; edited with something unsaved, the session says it is stale and
 * offers Reload — and after Reload a save keeps what was changed elsewhere.
 *
 * The open page kept the diagram as it had read it. Its edit session went on with elements the diagram no
 * longer held, and its save was refused for what its layout named, with nothing saying the session was stale.
 *
 * The change is made over REST, as another client would; an MCP write is announced by the same event.
 * On a diagram of its own, put back to what it was made as before each test.
 */
import { expect, test, type APIRequestContext, type Page } from '@playwright/test'
import { ownedDiagram } from './ownedDiagram'

const ENTITIES = [
  'PRC@1777399926.gtgYvQ.execute-staged-write-transaction', 'FNC@1777399926.DrKMhV.resolve-operation-idempotency',
  'FNC@1777399927.hbgFU3.create-staging-repository', 'FNC@1777399927.g3H3mK.apply-operations-to-staging',
  'FNC@1777399927.6PI0kV.verify-staged-repository', 'FNC@1777399928.tRAV0x.commit-staged-repository',
  'EVT@1777399929.BKj6NZ.staged-repository-committed', 'DOB@1777399929.hhYsiw.staged-repository',
]
const CONNECTIONS = [
  'FNC@1777399926.DrKMhV---FNC@1777399927.hbgFU3@@archimate-triggering',
  'FNC@1777399927.hbgFU3---FNC@1777399927.g3H3mK@@archimate-triggering',
]
/** The element the change elsewhere takes off the diagram, and one the session moves. */
const TAKEN_OFF = 'DOB_hhYsiw'
const MOVED = 'EVT_BKj6NZ'
const fixture = { diagram_type: 'archimate-layered', name: 'Changed elsewhere', entity_ids: ENTITIES, connection_ids: CONNECTIONS }
const diagram = ownedDiagram(fixture)
const SHOTS = process.env.B221_SHOTS

const address = () => `/api/diagrams/${encodeURIComponent(diagram.id())}`
const written = async (request: APIRequestContext, entities: readonly string[]) => {
  const answer = await request.put(address(), { data: { ...fixture, entity_ids: entities, dry_run: false } })
  expect(answer.ok(), await answer.text()).toBe(true)
}
/** What another client does while the page is open: take one element off the diagram. */
const changeElsewhere = (page: Page) => written(page.request, ENTITIES.filter((id) => !id.startsWith('DOB@')))

const canvas = (page: Page) => page.getByTestId('layout-lab-canvas')
const element = (page: Page, alias: string) => canvas(page).locator(`g.lab-element[data-alias="${alias}"]`)
const edit = async (page: Page) => {
  await page.goto(`/diagrams/${encodeURIComponent(diagram.id())}`)
  await page.getByTestId('diagram-edit').click()
  await expect(element(page, TAKEN_OFF)).toBeVisible({ timeout: 30_000 })
}
const nudge = async (page: Page) => {
  await element(page, MOVED).locator('.lab-grip').click()
  await page.keyboard.press('ArrowRight')
  await expect(page.getByTestId('change-count')).not.toHaveText('No changes')
}

test.beforeEach(async ({ request }) => { await written(request, ENTITIES) })

test('a diagram being read follows a change made elsewhere', async ({ page }) => {
  await page.goto(`/diagrams/${encodeURIComponent(diagram.id())}`)
  const drawn = page.locator('.svg-wrap [data-entity-id*="hhYsiw"]')
  await expect(drawn.first()).toBeVisible({ timeout: 30_000 })

  await changeElsewhere(page)
  await expect(drawn).toHaveCount(0, { timeout: 15_000 })
})

test('an edit session with nothing unsaved follows a change made elsewhere', async ({ page }) => {
  await edit(page)
  await changeElsewhere(page)
  await expect(element(page, TAKEN_OFF)).toHaveCount(0, { timeout: 15_000 })
  await expect(page.getByTestId('change-count')).toHaveText('No changes')
  await expect(page.getByTestId('edit-reload')).toHaveCount(0)
})

test('an edit session with unsaved changes says it is stale, and Reload starts it from the diagram as it is', async ({ page }) => {
  await edit(page)
  await nudge(page)
  await changeElsewhere(page)

  await expect(page.getByTestId('edit-error')).toContainText('changed elsewhere', { timeout: 15_000 })
  // Nothing is taken away: the unsaved step and the picture it was made on are still there.
  await expect(page.getByTestId('change-count')).not.toHaveText('No changes')
  await expect(element(page, TAKEN_OFF)).toHaveCount(1)
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/5-stale.png` })

  await page.getByTestId('edit-reload').click()
  await expect(element(page, TAKEN_OFF)).toHaveCount(0, { timeout: 15_000 })
  await expect(page.getByTestId('change-count')).toHaveText('No changes')
  await expect(page.getByTestId('edit-error')).toHaveCount(0)
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/5-reloaded.png` })

  // What is saved from here is saved over the diagram as it is: the change made elsewhere stays.
  await nudge(page)
  await page.getByTestId('edit-save').click()
  await expect(page.getByTestId('save-outcome')).toContainText('Saved', { timeout: 30_000 })
  const stored = await (await page.request.get(address())).json() as { entity_ids_used: string[] }
  expect(stored.entity_ids_used.some((id) => id.startsWith('DOB@'))).toBe(false)
  expect(stored.entity_ids_used).toHaveLength(ENTITIES.length - 1)
})

test('a session is not called stale by its own save', async ({ page }) => {
  await edit(page)
  await nudge(page)
  await page.getByTestId('edit-save').click()
  await expect(page.getByTestId('save-outcome')).toContainText('Saved', { timeout: 30_000 })
  await nudge(page)
  // The save's own announcement arrives after it; time for it to, since absence has nothing to wait on.
  await page.waitForTimeout(1500)
  await expect(page.getByTestId('edit-reload')).toHaveCount(0)
  await expect(page.getByTestId('edit-error')).toHaveCount(0)
  await expect(element(page, TAKEN_OFF)).toHaveCount(1)
})
