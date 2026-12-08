/**
 * @verifies REQ@1795678685.0iGUiHR  edit a diagram on its canvas
 *
 * Canvas stage 4b, sequence, the drags at an edge and what is refused while it is drawn (ACCEPTANCE-0.13.0-canvas
 * SQ-13, SQ-19, SQ-23, SQ-24, SQ-25, SQ-27, OD-refused-drop): an activation bar's foot snaps to a message its
 * lifeline sends; a fragment's edge snaps to a message boundary and is refused across another fragment — both show
 * the resize cursor where the pointer rests on them; a message drawn onto a destroyed lifeline is refused before it
 * is released; "Note over…" lets the lifelines be chosen; a box frames neighbouring heads, is named in place where
 * it is drawn, and a head is not moved out of its middle.
 *
 * Nothing here saves: every session is left with nothing written.
 */
import { expect, test, type Locator, type Page } from '@playwright/test'
import { writeToBroadcast } from './fixtures/sequenceWriteToBroadcast'
import { ownedDiagram } from './ownedDiagram'

// A copy the spec owns, so enriching the self-model's diagram cannot move what the tests click.
const owned = ownedDiagram(writeToBroadcast)

const openEditor = async (page: Page): Promise<Locator> => {
  await page.goto(`/diagrams/${encodeURIComponent(owned.id())}`)
  await expect(page.locator('.svg-wrap svg')).toBeVisible({ timeout: 30_000 })
  await page.getByTestId('diagram-edit').click()
  const editor = page.getByTestId('structure-canvas-editor')
  await expect(editor).toHaveAttribute('data-ready', 'true', { timeout: 30_000 })
  await expect(editor.locator('.svg-wrap svg')).toBeVisible()
  return editor
}
/** Where an element is drawn, once it is: the picture is redrawn after every step. */
const boxOf = async (element: Locator) => {
  await expect.poll(() => element.boundingBox(), { timeout: 10_000 }).not.toBeNull()
  const box = await element.boundingBox()
  if (!box) throw new Error('not drawn')
  return box
}
const centre = async (element: Locator) => {
  const box = await boxOf(element)
  return { x: box.x + box.width / 2, y: box.y + box.height / 2 }
}
const stem = (editor: Locator, alias: string) =>
  editor.locator(`g.participant-lifeline[data-qualified-name="${alias}"] line`).first()
const head = (editor: Locator, alias: string) =>
  editor.locator(`g.participant-head[data-qualified-name="${alias}"]`).first()
/** A message's label, by its place in time (1-based). */
const arrow = (editor: Locator, nth: number) => editor.locator('g.message').nth(nth - 1).locator('text').first()
/** The height a message's arrow runs at, on the screen. */
const lineY = async (editor: Locator, nth: number) =>
  (await boxOf(editor.locator('g.message').nth(nth - 1).locator('line').first())).y
const tag = (page: Page) => page.getByTestId('shapes-drag-reason')
const changes = (page: Page) => page.getByTestId('structure-changes')

const drag = async (page: Page, from: { x: number; y: number }, to: { x: number; y: number }) => {
  await page.mouse.move(from.x, from.y)
  await page.mouse.down()
  await page.mouse.move(to.x, to.y, { steps: 12 })
}

/** Messages `first`–`last` grouped as `operator` from their selection menu, the guard typed in place. */
const group = async (page: Page, editor: Locator, first: number, last: number, operator: string, nth: number) => {
  await arrow(editor, first).click()
  await arrow(editor, last).click({ modifiers: ['Shift'] })
  const at = await centre(arrow(editor, last))
  await page.mouse.click(at.x, at.y, { button: 'right' })
  await page.getByTestId('canvas-add-menu').getByRole('menuitem', { name: `Group as ${operator}` }).click()
  await expect(page.getByTestId('canvas-in-place-name').getByRole('textbox')).toBeFocused({ timeout: 15_000 })
  await page.keyboard.type('ok')
  await page.keyboard.press('Enter')
  await expect(page.getByTestId('canvas-in-place-name')).toHaveCount(0)
  await expect(editor.locator('svg text', { hasText: /^\[ok\]$/ })).toHaveCount(nth)
  await expect(editor).toHaveAttribute('data-ready', 'true')
}
const frames = (editor: Locator) => editor.locator('svg rect[fill="none"]')

test('an activation bar’s foot is dragged onto a later message its lifeline sends (SQ-19)', async ({ page }) => {
  const editor = await openEditor(page)
  await arrow(editor, 3).click()
  await page.keyboard.press('a')
  await expect(changes(page)).toHaveText('1 change')
  await expect(editor.getByTestId('canvas-notice')).toHaveCount(1)

  const line = await boxOf(stem(editor, 'verifier'))
  const picture = editor.getByTestId('structure-canvas-picture')
  await page.mouse.move(line.x + line.width / 2, line.y + line.height - 1)
  await expect(picture).toHaveCSS('cursor', 'ns-resize')
  await page.mouse.move(line.x + line.width / 2, await lineY(editor, 2))
  await expect(picture).not.toHaveCSS('cursor', 'ns-resize')
  await drag(page, { x: line.x + line.width / 2, y: line.y + line.height - 1 },
    { x: line.x + line.width / 2, y: await lineY(editor, 1) })
  await expect(tag(page)).toHaveText('an activation of Model Verifier closes on a message Model Verifier sends')
  await page.mouse.move(line.x + line.width / 2, await lineY(editor, 4), { steps: 6 })
  await expect(tag(page)).toHaveText('close here: Model Verifier sends ‘valid’')
  await page.screenshot({ path: 'test-results/canvas-sequence-bar-foot.png' })
  await page.mouse.up()

  await expect(changes(page)).toHaveText('2 changes')
  await expect(editor.getByTestId('canvas-notice')).toHaveCount(0)
})

test('a fragment’s edge snaps to a message boundary, and is refused across another fragment (SQ-23, SQ-24)', async ({ page }) => {
  const editor = await openEditor(page)
  await group(page, editor, 3, 4, 'alt', 1)
  await expect(changes(page)).toHaveText('1 change')
  const alt = await boxOf(frames(editor).first())
  const picture = editor.getByTestId('structure-canvas-picture')
  await page.mouse.move(alt.x + 40, alt.y + alt.height)
  await expect(picture).toHaveCSS('cursor', 'ns-resize')
  await page.screenshot({ path: 'test-results/canvas-sequence-fragment-edge-cursor.png' })
  await page.mouse.move(alt.x + 40, alt.y)
  await expect(picture).toHaveCSS('cursor', 'ns-resize')

  await drag(page, { x: alt.x + 40, y: alt.y + alt.height }, { x: alt.x + 40, y: await lineY(editor, 5) + 12 })
  await expect(tag(page)).toContainText('alt [ok] → ‘verify')
  await expect(tag(page)).toContainText('– ‘publish verified change’')
  await page.screenshot({ path: 'test-results/canvas-sequence-fragment-edge.png' })
  await page.mouse.up()
  await expect(changes(page)).toHaveText('2 changes')

  await group(page, editor, 1, 2, 'opt', 2)
  await expect(changes(page)).toHaveText('3 changes')
  const later = await boxOf(frames(editor).nth(1))
  await drag(page, { x: later.x + 40, y: later.y }, { x: later.x + 40, y: (await lineY(editor, 2)) - 6 })
  await expect(tag(page)).toHaveText('the opt and the alt would cross: fragments nest or stay apart')
  await page.screenshot({ path: 'test-results/canvas-sequence-fragment-overlap.png' })
  await page.mouse.up()
  await expect(changes(page)).toHaveText('3 changes')
})

test('a message drawn onto a lifeline destroyed above is refused while it is drawn (SQ-13)', async ({ page }) => {
  const editor = await openEditor(page)
  const gui = await boxOf(stem(editor, 'gui'))
  const below = (await lineY(editor, 9)) + 12
  await drag(page, { x: (await boxOf(stem(editor, 'queue'))).x, y: below }, { x: gui.x, y: below })
  await page.mouse.up()
  await page.getByTestId('canvas-type-chooser').getByTestId('chooser-option').filter({ hasText: 'Destroy' }).click()
  await expect(changes(page)).toHaveText('1 change')
  await expect(editor.locator('g.message')).toHaveCount(10)

  const author = await boxOf(stem(editor, 'author'))
  await drag(page, { x: author.x, y: (await lineY(editor, 1)) + 10 },
    { x: (await boxOf(stem(editor, 'gui'))).x, y: (await lineY(editor, 10)) + 14 })
  await expect(tag(page)).toHaveText('GUI (SSE) is destroyed above; nothing follows a destroy')
  await page.screenshot({ path: 'test-results/canvas-sequence-after-destroy.png' })
  await page.mouse.up()
  await expect(page.getByTestId('canvas-type-chooser')).toHaveCount(0)
  await expect(changes(page)).toHaveText('1 change')
})

test('Note over… from a stem lets the lifelines be chosen (SQ-25)', async ({ page }) => {
  const editor = await openEditor(page)
  const line = await boxOf(stem(editor, 'verifier'))
  await page.mouse.click(line.x + line.width / 2, ((await lineY(editor, 4)) + (await lineY(editor, 5))) / 2,
    { button: 'right' })
  await page.getByRole('menuitem', { name: 'Note over…' }).click()

  const form = page.getByTestId('canvas-parts-choice')
  await expect(form.getByRole('checkbox', { name: 'Model Verifier' })).toBeChecked()
  await expect(form.getByRole('checkbox', { name: 'Write Request Queue' })).not.toBeChecked()
  await form.getByRole('checkbox', { name: 'Staged Write Transaction Manager' }).check()
  await page.screenshot({ path: 'test-results/canvas-sequence-note-over.png' })
  await form.getByRole('button', { name: /Keep/ }).click()
  await expect(changes(page)).toHaveText('1 change')
  await expect(editor.locator('svg')).toContainText('Note')
})

test('neighbouring heads are boxed, and a head is not moved out of the box’s middle (SQ-27)', async ({ page }) => {
  const editor = await openEditor(page)
  await head(editor, 'verifier').click()
  await head(editor, 'publisher').click({ modifiers: ['Shift'] })
  const at = await centre(head(editor, 'publisher'))
  await page.mouse.click(at.x, at.y, { button: 'right' })
  await page.getByTestId('canvas-add-menu').getByRole('menuitem', { name: 'Box lifelines…' }).click()
  const naming = page.getByTestId('canvas-in-place-name').getByRole('textbox')
  await expect(naming).toBeFocused({ timeout: 15_000 })
  await expect(naming).toHaveValue('Box')
  await page.screenshot({ path: 'test-results/canvas-sequence-box-named.png' })
  await naming.fill('Write path')
  await naming.press('Enter')
  await expect(changes(page)).toHaveText('1 change')
  await expect(editor.locator('svg')).toContainText('Write path')

  await drag(page, await centre(head(editor, 'verifier')), await centre(head(editor, 'author')))
  await expect(tag(page)).toHaveText('Model Verifier is in the box Write path; moving it there would split the box')
  await page.screenshot({ path: 'test-results/canvas-sequence-box-refused.png' })
  await page.mouse.up()
  await expect(changes(page)).toHaveText('1 change')

  const verifier = await centre(head(editor, 'verifier'))
  await page.mouse.click(verifier.x, verifier.y, { button: 'right' })
  await expect(page.getByRole('menuitem', { name: 'Take it out of Write path' })).toBeVisible()
})
