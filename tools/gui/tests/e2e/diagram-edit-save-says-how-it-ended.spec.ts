/**
 * A save from the edit canvas shows that it is under way and says how it ended (B223 #65, #78).
 *
 * A layout save of eight elements and five relations took seconds with nothing shown, and looked abandoned;
 * after elements were removed it was not clear whether a save had written. Here: while the write is under way
 * the edit bar says so and the canvas takes no step; afterwards the bar says it was saved, and when, or that it
 * was not and why — with the changes still counted. A removal is written and read back from the stored diagram.
 *
 * On a diagram of its own, of the size the finding was made on.
 */
import { expect, test, type Page } from '@playwright/test'
import { ownedDiagram } from './ownedDiagram'

const REMOVED = 'DOB@1777399930.hExrX3'
const diagram = ownedDiagram({
  diagram_type: 'archimate-layered',
  name: 'Save says how it ended',
  entity_ids: [
    'PRC@1777399926.gtgYvQ.execute-staged-write-transaction', 'FNC@1777399926.DrKMhV.resolve-operation-idempotency',
    'FNC@1777399927.hbgFU3.create-staging-repository', 'FNC@1777399927.g3H3mK.apply-operations-to-staging',
    'FNC@1777399927.6PI0kV.verify-staged-repository', 'FNC@1777399928.tRAV0x.commit-staged-repository',
    'EVT@1777399929.BKj6NZ.staged-repository-committed', `${REMOVED}.operation-record`,
  ],
  connection_ids: [
    'FNC@1777399928.tRAV0x---EVT@1777399929.BKj6NZ@@archimate-triggering',
    'FNC@1777399926.DrKMhV---FNC@1777399927.hbgFU3@@archimate-triggering',
    'FNC@1777399927.g3H3mK---FNC@1777399927.6PI0kV@@archimate-triggering',
    'FNC@1777399927.6PI0kV---FNC@1777399928.tRAV0x@@archimate-triggering',
    'FNC@1777399927.hbgFU3---FNC@1777399927.g3H3mK@@archimate-triggering',
  ],
})
const SHOTS = process.env.B221_SHOTS

const stored = async (page: Page) =>
  (await page.request.get(`/api/diagrams/${encodeURIComponent(diagram.id())}`)).json() as Promise<{
    entity_ids_used: string[]; layout?: { elements?: Record<string, unknown> }
  }>

const grip = (page: Page, key: string) =>
  page.getByTestId('layout-lab-canvas').locator(`g.lab-element[data-alias="${key.replace('@', '_').replace(/_\d+\./, '_')}"] .lab-grip`)

const edit = async (page: Page) => {
  await page.goto(`/diagrams/${encodeURIComponent(diagram.id())}`)
  await page.getByTestId('diagram-edit').click()
  await expect(page.getByTestId('layout-lab-canvas').locator('g.lab-element').first()).toBeVisible({ timeout: 30_000 })
}

/** One element moved by the keyboard, so the session has an arranging change to save. */
const move = async (page: Page, key: string) => {
  await grip(page, key).click()
  await page.keyboard.press('ArrowRight')
  await page.keyboard.press('ArrowRight')
  await expect(page.getByTestId('change-count')).not.toHaveText('No changes')
}

test('a layout save shows it is under way, takes no step meanwhile, and says it was saved', async ({ page }) => {
  await edit(page)
  await move(page, 'FNC@1777399927.hbgFU3')
  // The write held back, so that what is shown while it is under way can be read at leisure.
  let release!: () => void
  const held = new Promise<void>((resolve) => { release = resolve })
  await page.route('**/api/diagrams/*/layout', async (route) => {
    if (route.request().method() === 'PATCH') await held
    await route.continue()
  })

  await page.getByTestId('edit-save').click()

  // Save says it is under way, with the application's one busy state.
  await expect(page.getByTestId('edit-save')).toHaveAttribute('aria-busy', 'true')
  await expect(page.getByTestId('edit-save')).toHaveAccessibleName('Saving…')
  await expect(page.getByTestId('diagram-canvas-host')).toHaveAttribute('aria-busy', 'true')
  expect(await page.locator('.pan-canvas').evaluate((canvas) => (canvas as HTMLElement).inert)).toBe(true)
  await expect(page.getByTestId('save-outcome')).toHaveCount(0)
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/2-saving.png` })
  // A step asked for now is not taken: it would be counted as saved without having been written.
  await page.keyboard.press('ArrowRight')

  release()
  await expect(page.getByTestId('save-outcome')).toContainText('Saved')
  await expect(page.getByTestId('edit-save')).not.toHaveAttribute('aria-busy', 'true')
  await expect(page.getByTestId('change-count')).toHaveText('No changes')
  await expect(page.getByTestId('diagram-canvas-host')).toHaveAttribute('aria-busy', 'false')
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/2-saved.png` })
  expect(Object.keys((await stored(page)).layout?.elements ?? {})).toContain('FNC@1777399927.hbgFU3')

  // The next change takes the outcome away: it described the state before it.
  await page.keyboard.press('ArrowRight')
  await expect(page.getByTestId('save-outcome')).toHaveCount(0)
})

// The bar wraps where its window is narrow. What it says of the last save belongs with the count of changes and
// Save, and stayed behind on the first row when they went to the second.
test('on a 1280 px window the bar says it was saved on the row of the count and Save', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 })
  await edit(page)
  await move(page, 'FNC@1777399927.6PI0kV')

  await page.getByTestId('edit-save').click()
  await expect(page.getByTestId('save-outcome')).toContainText('Saved', { timeout: 30_000 })

  const middles = await page.getByTestId('diagram-edit-bar').evaluate((bar) =>
    ['save-outcome', 'change-count', 'edit-discard', 'edit-save'].map((name) => {
      const box = bar.querySelector(`[data-testid="${name}"]`)!.getBoundingClientRect()
      return { middle: box.top + box.height / 2, height: box.height }
    }))
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/saved-at-1280.png` })
  const [outcome, ...others] = middles
  // One line of text, level with each of the others.
  expect(outcome.height).toBeLessThan(30)
  for (const other of others) expect(Math.abs(other.middle - outcome.middle)).toBeLessThan(outcome.height / 2)
})

test('a refused save says it was not saved and why, and keeps the changes', async ({ page }) => {
  await edit(page)
  await move(page, 'FNC@1777399927.g3H3mK')
  await page.route('**/api/diagrams/*/layout', (route) => (route.request().method() === 'PATCH'
    ? route.fulfill({
        status: 400, contentType: 'application/json',
        body: JSON.stringify({ detail: { code: 'bad_request', message: 'The layout was refused for this test.' } }),
      })
    : route.continue()))

  await page.getByTestId('edit-save').click()

  const said = page.getByTestId('edit-error')
  await expect(said).toContainText('Not saved')
  await expect(said).toContainText('The layout was refused for this test.')
  await expect(page.getByTestId('save-outcome')).toHaveCount(0)
  await expect(page.getByTestId('change-count')).not.toHaveText('No changes')
  await expect(page.getByTestId('edit-save')).toBeEnabled()
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/2-refused.png` })
})

test('a save after an element was removed writes the diagram without it, and says so', async ({ page }) => {
  await edit(page)
  expect((await stored(page)).entity_ids_used.join(' ')).toContain(REMOVED)
  await grip(page, REMOVED).click()
  await page.keyboard.press('Delete')
  await expect(page.getByTestId('change-count')).not.toHaveText('No changes')

  const written = page.waitForResponse((response) => response.request().method() === 'PUT')
  await page.getByTestId('edit-save').click()
  expect((await written).ok()).toBe(true)

  await expect(page.getByTestId('save-outcome')).toContainText('Saved')
  await expect(page.getByTestId('change-count')).toHaveText('No changes')
  expect((await stored(page)).entity_ids_used.join(' ')).not.toContain(REMOVED)
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/2-removed-and-saved.png` })
})
