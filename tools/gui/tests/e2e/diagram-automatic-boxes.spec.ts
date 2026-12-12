/**
 * A diagram's boxes on its canvas (B200): every box says whether it is automatic or the diagram's own while it
 * is edited; a box the session empties stays, marked, until Save leaves it out; and the Automatic group turns
 * a kind of box into the diagram's own without changing the picture.
 *
 * Driven on a diagram of its own, made and removed here, with one box the diagram states.
 */
import { expect, test, type Page } from '@playwright/test'

/** Three layers, and two elements of one type: layer boxes and a type box are computed. */
const BOXED = 'REQ@1796315253.A7OpqmJ.serve-several-engagements-from-one-deployment'
const BOXED_ALIAS = 'REQ_A7OpqmJ'
const MEMBERS = [
  'ACT@1712870400.Pp8Qq8.developer', 'APP@1776149382.lmO0mp.gui-authoring-tool', 'APP@1780783991.v6AXNw.ai-agent-host',
  BOXED,
]
const SHOTS = process.env.B200_SHOTS
let own = ''

test.beforeAll(async ({ request }) => {
  const made = await request.post('/api/diagrams', { data: {
    diagram_type: 'archimate-layered', name: 'Automatic boxes', entity_ids: MEMBERS, connection_ids: [],
    authored_groupings: [{ label: 'Review', 'entity-ids': [BOXED] }],
    // Type boxes are the diagram's own unless switched on; this diagram is about the computed ones.
    rendering_options: { type_boxes: 'automatic' }, dry_run: false,
  } })
  expect(made.ok(), await made.text()).toBe(true)
  own = (await made.json()).artifact_id
})

test.afterAll(async ({ request }) => {
  if (own) await request.delete(`/api/diagrams/${encodeURIComponent(own)}?dry_run=false`)
})

const shot = async (page: Page, name: string) => {
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}.png` })
}
const previewed = (page: Page) => page.waitForResponse((response) => response.url().endsWith('/layout/geometry/preview'))
const edit = async (page: Page) => {
  await page.goto(`/diagrams/${encodeURIComponent(own)}`)
  await page.getByTestId('diagram-edit').click()
  await expect(page.getByTestId('automatic-group')).toBeVisible()
}
const marks = (page: Page) => page.getByTestId('box-marks').locator('.box-mark')
const boxed = (page: Page) =>
  page.getByTestId('layout-lab-canvas').locator(`g.lab-element[data-alias="${BOXED_ALIAS}"] .lab-grip`)
/** How many boxes carry the mark *word*, once the picture is drawn: a count is one frame's, so the first is awaited. */
const marked = async (page: Page, word: string | RegExp): Promise<number> => {
  await expect(marks(page).first()).toBeVisible()
  return marks(page).filter({ hasText: word }).count()
}

test('a box the session empties stays, marked, takes an element back, and is left out by Save', async ({ page }) => {
  await edit(page)
  await expect(marks(page).filter({ hasText: 'own' })).toHaveCount(1)
  await shot(page, '1-edit-mode-marks')

  let preview = previewed(page)
  await boxed(page).click({ button: 'right' })
  await page.getByRole('menuitem', { name: 'Take out of Review' }).click()
  expect((await preview).ok()).toBe(true)
  await expect(marks(page).filter({ hasText: 'empty — not saved' })).toHaveCount(1)
  await page.getByTestId('change-count').click()
  await expect(page.getByTestId('change-list')).toContainText('Remove empty box “Review”')
  await shot(page, '2-empty-box-kept')
  await page.keyboard.press('Escape')

  preview = previewed(page)
  await boxed(page).click({ button: 'right' })
  await page.getByRole('menuitem', { name: 'Nest in…' }).click()
  await page.getByRole('dialog', { name: 'nest' }).getByText('Review').click()
  expect((await preview).ok()).toBe(true)
  await expect(marks(page).filter({ hasText: 'empty — not saved' })).toHaveCount(0)
  await expect(marks(page).filter({ hasText: 'own' })).toHaveCount(1)

  await page.getByTestId('edit-undo').click()
  await expect(marks(page).filter({ hasText: 'empty — not saved' })).toHaveCount(1)
  const saved = page.waitForResponse((response) => response.request().method() === 'PUT')
  await page.getByTestId('edit-save').click()
  expect((await saved).ok()).toBe(true)
  await expect(page.getByTestId('change-count')).toHaveText('No changes')
  await expect(marks(page).filter({ hasText: /own|empty/ })).toHaveCount(0)
  await shot(page, '2b-saved-without-the-empty-box')
  const stored = await (await page.request.get(`/api/diagrams/${encodeURIComponent(own)}`)).json()
  expect(JSON.stringify(stored.authored_groupings ?? [])).not.toContain('Review')
})

test('an emptied box is deleted from its menu after the move that emptied it', async ({ page, request }) => {
  // The diagram's own box again, as the test before left it out.
  const stored = await (await request.get(`/api/diagrams/${encodeURIComponent(own)}`)).json()
  const restored = await request.put(`/api/diagrams/${encodeURIComponent(own)}`, { data: {
    diagram_type: stored.diagram_type, name: stored.name, entity_ids: stored.entity_ids_used,
    connection_ids: stored.connection_ids_used ?? [], authored_groupings: [{ label: 'Review', 'entity-ids': [BOXED] }],
    dry_run: false,
  } })
  expect(restored.ok(), await restored.text()).toBe(true)
  await edit(page)
  let preview = previewed(page)
  await boxed(page).click({ button: 'right' })
  await page.getByRole('menuitem', { name: 'Take out of Review' }).click()
  expect((await preview).ok()).toBe(true)
  const empty = page.getByTestId('layout-lab-canvas').locator('g.lab-box').filter({ hasText: 'Review' })
  preview = previewed(page)
  await empty.locator('.lab-grip').first().click({ button: 'right' })
  await page.getByRole('menuitem', { name: 'Delete box' }).click()
  expect((await preview).ok()).toBe(true)
  await expect(marks(page).filter({ hasText: /own|empty/ })).toHaveCount(0)
  await page.getByTestId('change-count').click()
  await expect(page.getByTestId('change-list')).toContainText('Box deleted: Review')
  await expect(page.getByTestId('change-list')).not.toContainText('Remove empty box')
})

/**
 * Where every box and element is drawn, within the picture: measured from the picture's own top-left corner,
 * because the window may shift the picture as a whole by a few pixels when the page around it changes.
 */
const boxesDrawn = async (page: Page): Promise<string[]> => {
  const drawn = await page.getByTestId('layout-lab-canvas').locator('g.lab-box > rect, g.lab-element .lab-grip')
    .evaluateAll((shapes) => shapes.map((shape) => {
      const at = shape.getBoundingClientRect()
      return [at.x, at.y, at.width, at.height]
    }))
  const [left, top] = [Math.min(...drawn.map((at) => at[0])), Math.min(...drawn.map((at) => at[1]))]
  return drawn.map(([x, y, w, h]) => [x - left, y - top, w, h].map(Math.round).join(',')).sort()
}

test('choosing own hands the automatic boxes over to the diagram where they are drawn, and automatic gives them back', async ({ page }) => {
  await edit(page)
  const [automatic, own] = [await marked(page, 'automatic'), await marked(page, 'own')]
  expect(automatic).toBeGreaterThan(1)
  // Two states under the option's own words, not a checkbox: the boxes are still drawn when they are own.
  await expect(page.getByTestId('box-switch-layer_boxes')).toHaveText(/Layer boxes:\s*automatic\s*own/)
  const [layersAutomatic, layersOwn] = [
    page.getByTestId('box-switch-layer_boxes-automatic'), page.getByTestId('box-switch-layer_boxes-own'),
  ]
  await expect(layersAutomatic).toBeChecked()
  const before = await boxesDrawn(page)

  let preview = previewed(page)
  await layersOwn.click()
  expect((await preview).ok()).toBe(true)
  await expect(layersOwn).toBeChecked()
  // The layer boxes are the diagram's own now, drawn as they were; the type box inside one stays automatic.
  const left = await marked(page, 'automatic')
  expect(left).toBeGreaterThan(0)
  expect(left).toBeLessThan(automatic)
  await expect(marks(page).filter({ hasText: 'own' })).toHaveCount(own + automatic - left)
  // Handed over, not redrawn: every box is where it was.
  expect(await boxesDrawn(page)).toEqual(before)
  await page.getByTestId('change-count').click()
  await expect(page.getByTestId('change-list')).toContainText('Layer boxes: own — handed over to this diagram as drawn')
  await shot(page, '3-layer-boxes-own')
  await page.keyboard.press('Escape')

  // Straight after the handover the own boxes are the automatic ones: nothing is asked.
  preview = previewed(page)
  await layersAutomatic.click()
  expect((await preview).ok()).toBe(true)
  await expect(page.getByTestId('automatic-question')).toHaveCount(0)
  await expect(layersAutomatic).toBeChecked()
  await expect(marks(page).filter({ hasText: 'automatic' })).toHaveCount(automatic)
})

test('an automatic box deleted from its menu is the diagram’s own first, and stays deleted after Save', async ({ page }) => {
  await edit(page)
  await expect(marks(page).first()).toBeVisible()
  const business = page.getByTestId('layout-lab-canvas').locator('g.lab-box[data-alias="DOM_business"] > .lab-grip')
  await business.click({ button: 'right' })
  await page.getByRole('menuitem', { name: 'Delete box' }).click()
  await expect(page.getByTestId('box-switch-layer_boxes-own')).toBeChecked()
  await expect(page.getByTestId('layout-lab-canvas').locator('g.lab-box').filter({ hasText: 'Business' })).toHaveCount(0)
  await page.getByTestId('change-count').click()
  await expect(page.getByTestId('change-list')).toContainText('Layer boxes: own — handed over to this diagram as drawn')
  await expect(page.getByTestId('change-list')).toContainText('Box deleted: Business')
  // The layer boxes written down are the boxes they were, and the type box is still computed: neither is listed.
  await expect(page.getByTestId('change-list')).not.toContainText('Box added')
  await expect(page.getByTestId('change-list')).not.toContainText('Application Components')
  await shot(page, '4-automatic-box-deleted')
  await page.keyboard.press('Escape')
  const saved = page.waitForResponse((response) => response.request().method() === 'PUT')
  await page.getByTestId('edit-save').click()
  expect((await saved).ok()).toBe(true)
  await expect(page.getByTestId('change-count')).toHaveText('No changes')
  const stored = await (await page.request.get(`/api/diagrams/${encodeURIComponent(own)}`)).json()
  const labels = (stored.authored_groupings ?? []).map((one: { label: string }) => one.label)
  expect(labels).not.toContain('Business')
  expect(labels).toContain('Application')
  expect(stored.rendering_options.layer_boxes).toBe('own')
})
