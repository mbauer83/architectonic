/**
 * *New diagram…* on a canvas (B212): the right-click menu of the diagram canvas and of a structure canvas opens the
 * create form in a dialog over the canvas, on the type the canvas draws and with what is selected as its members.
 * Creating leaves the canvas and its edit session where they were.
 *
 * In the browser because the entry crosses the canvas that owns the menu, the page that hosts the dialog and the
 * form the create page uses as well. Over two elements and a diagram made here, and a sequence diagram of the
 * spec's own; everything made is deleted, the diagram the dialog creates included.
 */
import { expect, test, type APIRequestContext, type Locator, type Page } from '@playwright/test'
import { writeToBroadcast } from './fixtures/sequenceWriteToBroadcast'
import { ownedDiagram } from './ownedDiagram'

const SHOTS = process.env.B221_SHOTS
const RUN = Date.now().toString(36)
const made = { elements: [] as string[], diagrams: [] as string[] }
const sequence = ownedDiagram(writeToBroadcast)
let drawn = ''
let alpha = ''
let beta = ''

const element = async (request: APIRequestContext, name: string): Promise<string> => {
  const answer = await request.post('/api/entities', { data: {
    artifact_type: 'application-component', name: `${name} ${RUN}`, dry_run: false,
  } })
  expect((await answer.json() as { wrote: boolean }).wrote, await answer.text()).toBe(true)
  const id = (await answer.json() as { artifact_id: string }).artifact_id
  made.elements.push(id)
  return id
}
const aliasOf = (id: string) => `APP_${id.split('.')[1]}`

test.beforeAll(async ({ request }) => {
  alpha = await element(request, 'Seed Alpha')
  beta = await element(request, 'Seed Beta')
  const data = { diagram_type: 'archimate-application', name: `Seeds ${RUN}`, entity_ids: [alpha, beta], connection_ids: [] }
  // An element just written reaches the write path's index a moment later: asked as a dry run until it has.
  await expect.poll(async () => (await request.post('/api/diagrams', { data: { ...data, dry_run: true } })).ok())
    .toBe(true)
  const answer = await request.post('/api/diagrams', { data: { ...data, dry_run: false } })
  expect(answer.ok(), await answer.text()).toBe(true)
  drawn = (await answer.json() as { artifact_id: string }).artifact_id
  made.diagrams.push(drawn)
})

test.afterAll(async ({ request }) => {
  for (const id of made.diagrams) await request.delete(`/api/diagrams/${encodeURIComponent(id)}?dry_run=false`)
  for (const id of made.elements) {
    await expect.poll(async () => (await request.delete(`/api/entities/${encodeURIComponent(id)}?dry_run=false`)).ok(),
      { timeout: 30_000 }).toBe(true)
  }
})

const dialogOf = (page: Page): Locator => page.getByTestId('new-diagram-dialog')
const typeOf = (dialog: Locator) => dialog.getByTestId('new-diagram-type')
const grip = (canvas: Locator, id: string) => canvas.locator(`g.lab-element[data-alias="${aliasOf(id)}"] .lab-grip`)

test('an element or a selection on the diagram canvas starts a new diagram of the same type', async ({ page }) => {
  await page.goto(`/diagrams/${encodeURIComponent(drawn)}`)
  await page.getByTestId('diagram-edit').click()
  const canvas = page.getByTestId('layout-lab-canvas')
  await expect(canvas.locator('g.lab-element').first()).toBeVisible({ timeout: 30_000 })

  await grip(canvas, alpha).click()
  await grip(canvas, alpha).click({ button: 'right' })
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/new-diagram-element-menu.png` })
  await page.getByRole('menuitem', { name: /^New diagram…/ }).click()
  const dialog = dialogOf(page)
  await expect(typeOf(dialog)).toHaveValue('archimate-application')
  await expect(dialog.locator('.entity-row')).toHaveText([new RegExp(`Seed Alpha ${RUN}`)])
  await page.keyboard.press('Escape')
  await expect(dialog).toHaveCount(0)

  await grip(canvas, alpha).click()
  await grip(canvas, beta).click({ modifiers: ['Shift'] })
  await grip(canvas, beta).click({ button: 'right' })
  await page.getByRole('menuitem', { name: /^New diagram…/ }).click()
  await expect(dialog.locator('.entity-row')).toHaveCount(2)
  await expect(dialog.locator('.entity-row').filter({ hasText: `Seed Beta ${RUN}` })).toHaveCount(1)
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/new-diagram-dialog-selection.png` })

  await dialog.getByPlaceholder('Diagram name').fill(`Seeded ${RUN}`)
  await dialog.getByRole('button', { name: 'Preview' }).click()
  await dialog.getByRole('button', { name: 'Create Diagram' }).click()
  const createdLink = page.getByTestId('new-diagram-created').getByRole('link', { name: 'Open it in a new tab' })
  await expect(createdLink).toBeVisible({ timeout: 30_000 })
  const href = (await createdLink.getAttribute('href')) ?? ''
  made.diagrams.push(decodeURIComponent(href.split('/diagrams/')[1] ?? ''))
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/new-diagram-created.png` })

  await page.getByRole('button', { name: 'Back to the canvas' }).click()
  await expect(dialog).toHaveCount(0)
  await expect(page).toHaveURL(new RegExp(encodeURIComponent(drawn).replace(/[.]/g, '\\.')))
  await expect(canvas.locator('g.lab-element')).toHaveCount(2)
  const stored = await (await page.request.get(`/api/diagrams/${encodeURIComponent(made.diagrams[1])}`)).json() as
    { diagram_type: string; entity_ids_used?: string[] }
  expect(stored.diagram_type).toBe('archimate-application')
  expect([...(stored.entity_ids_used ?? [])].sort()).toEqual([alpha, beta].sort())
})

test('a structure canvas offers it after its own entries, on the type it draws', async ({ page }) => {
  await page.goto(`/diagrams/${encodeURIComponent(sequence.id())}`)
  await expect(page.locator('.svg-wrap svg')).toBeVisible({ timeout: 30_000 })
  await page.getByTestId('diagram-edit').click()
  const editor = page.getByTestId('structure-canvas-editor')
  await expect(editor).toHaveAttribute('data-ready', 'true', { timeout: 30_000 })

  await editor.locator('g.participant-head[data-qualified-name="queue"]').first().click({ button: 'right' })
  const entries = page.getByRole('menuitem')
  await expect(entries.last()).toHaveText(/New diagram…/)
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/new-diagram-structure-menu.png` })
  await entries.last().click()

  const dialog = dialogOf(page)
  await expect(typeOf(dialog)).toHaveValue('sequence')
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/new-diagram-structure-dialog.png` })
  await page.keyboard.press('Escape')
  await expect(dialog).toHaveCount(0)
  await expect(page.getByTestId('structure-changes')).toHaveText('No changes')
})

// The keyboard opens the same menus the pointer does, and they offer the same entries: one menu model, whatever
// opened it.
test('the menu the keyboard opens on the diagram canvas offers it as the right-click menu does', async ({ page }) => {
  await page.goto(`/diagrams/${encodeURIComponent(drawn)}`)
  await page.getByTestId('diagram-edit').click()
  const canvas = page.getByTestId('layout-lab-canvas')
  await expect(canvas.locator('g.lab-element').first()).toBeVisible({ timeout: 30_000 })

  for (const key of ['Shift+F10', 'ContextMenu']) {
    await grip(canvas, alpha).click()
    await page.keyboard.press(key)
    await expect(page.getByRole('menuitem', { name: /^New diagram…/ }), key).toBeVisible()
    await page.keyboard.press('Escape')
  }
})

test('the menus the keyboard opens on a structure canvas offer it after their own entries', async ({ page }) => {
  await page.goto(`/diagrams/${encodeURIComponent(sequence.id())}`)
  await expect(page.locator('.svg-wrap svg')).toBeVisible({ timeout: 30_000 })
  await page.getByTestId('diagram-edit').click()
  const editor = page.getByTestId('structure-canvas-editor')
  await expect(editor).toHaveAttribute('data-ready', 'true', { timeout: 30_000 })

  for (const key of ['Shift+F10', 'ContextMenu', 'n']) {
    await editor.locator('g.participant-head[data-qualified-name="queue"]').first().click()
    await page.keyboard.press(key)
    const entries = page.getByRole('menuitem')
    await expect(entries.last(), key).toHaveText(/New diagram…/)
    await page.keyboard.press('Escape')
    await expect(entries).toHaveCount(0)
  }
  await expect(page.getByTestId('structure-changes')).toHaveText('No changes')
})
