/**
 * @verifies REQ@1795678685.0iGUiHR  edit a diagram on its canvas
 *
 * Canvas stage 4b, sequence (ACCEPTANCE-0.13.0-canvas SQ-0, SQ-3 – SQ-6, SQ-11, SQ-28, CC-B5, CC-B6, CC-B10,
 * CC-B18): *Edit* opens the canvas in place with *Done* in the header; the menu at the pointer offers what fits on a
 * stem, on a message, between two heads; the hover "+" shows the nearest insertion point only; a new message is
 * made through the sort chooser, whose impossible sorts are collapsed at the bottom; deleting a lifeline counts the
 * messages that go with it first. The picture redraws from the server after every step.
 *
 * Nothing here saves: every session is left with nothing written.
 */
import { expect, test, type Locator, type Page } from '@playwright/test'
import { writeToBroadcast } from './fixtures/sequenceWriteToBroadcast'
import { ownedDiagram } from './ownedDiagram'

// A copy the spec owns, so enriching the self-model's diagram cannot move what the tests click.
const owned = ownedDiagram(writeToBroadcast)

const openEditor = async (page: Page): Promise<Locator> => {
  await page.addInitScript(() => window.localStorage.removeItem('arch.canvas.shapes-panel'))
  await page.goto(`/diagrams/${encodeURIComponent(owned.id())}`)
  await expect(page.locator('.svg-wrap svg')).toBeVisible({ timeout: 30_000 })
  await page.getByTestId('diagram-edit').click()
  const editor = page.getByTestId('structure-canvas-editor')
  await expect(editor).toHaveAttribute('data-ready', 'true', { timeout: 30_000 })
  await expect(editor.locator('.svg-wrap svg')).toBeVisible()
  return editor
}

/** The centre of an SVG element of the canvas picture, on the screen. */
const centre = async (element: Locator) => {
  const box = await element.boundingBox()
  if (!box) throw new Error('not drawn')
  return { x: box.x + box.width / 2, y: box.y + box.height / 2 }
}

const stemOf = (editor: Locator, alias: string) =>
  editor.locator(`g.participant-lifeline[data-qualified-name="${alias}"] line`).first()

test('Edit opens the canvas in place, with Done in the header and the type\'s hint under it (SQ-0)', async ({ page }) => {
  const editor = await openEditor(page)

  await expect(page.getByRole('button', { name: /Done/ })).toBeVisible()
  await expect(page.getByTestId('structure-canvas-hint')).toContainText('Drag from a lifeline to another to draw a message')
  await expect(page.getByTestId('layout-state')).toHaveCount(0)
  await expect(editor).toHaveAttribute('data-arrangement', 'ordinal')

  await page.getByRole('button', { name: /Done/ }).click()
  await expect(editor).toHaveCount(0)
})

test('a stem between two messages offers what may happen on that lifeline then (SQ-5)', async ({ page }) => {
  const editor = await openEditor(page)
  const stem = await centre(stemOf(editor, 'verifier'))

  await page.mouse.click(stem.x, stem.y, { button: 'right' })
  const menu = page.getByTestId('canvas-add-menu')
  await expect(menu.locator('.canvas-menu__heading')).toContainText('Model Verifier, after')
  for (const name of ['Message from Model Verifier to…', 'Self message', 'Lost message',
    'Note right of Model Verifier', 'Lifeline to the right of Model Verifier']) {
    await expect(menu.getByRole('menuitem', { name })).toBeVisible()
  }
  await expect(menu.getByText(/Not here/)).toHaveCount(0)
  await page.screenshot({ path: 'test-results/canvas-sequence-stem-menu.png' })

  await menu.getByRole('menuitem', { name: 'Self message' }).click()
  await expect(page.getByTestId('structure-changes')).toHaveText('1 change')
  await page.getByRole('button', { name: 'Undo' }).click()
  await expect(page.getByTestId('structure-changes')).toHaveText('No changes')
})

test('a new message is made through the sort chooser, impossible sorts collapsed at the bottom (SQ-11)', async ({ page }) => {
  const editor = await openEditor(page)
  const before = await editor.locator('g.message').count()
  const stem = await centre(stemOf(editor, 'verifier'))

  await page.mouse.click(stem.x, stem.y, { button: 'right' })
  await page.getByRole('menuitem', { name: 'Message from Model Verifier to…' }).click()
  await page.getByRole('menuitem', { name: 'To Git Repository' }).click()
  const chooser = page.getByTestId('canvas-type-chooser')
  await expect(chooser).toContainText('Model Verifier → Git Repository · message')
  await expect(chooser.getByTestId('chooser-option').first()).toContainText('Synchronous call')
  await expect(chooser.getByTestId('chooser-refused')).toContainText('Not possible here')
  await page.screenshot({ path: 'test-results/canvas-sequence-sort-chooser.png' })

  await chooser.getByTestId('chooser-option').filter({ hasText: 'Asynchronous' }).click()
  await expect(page.getByTestId('structure-changes')).toHaveText('1 change')
  await expect(editor.locator('g.message')).toHaveCount(before + 1)
})

test('the hover "+" shows only the nearest insertion point, and opens the menu there (CC-B5)', async ({ page }) => {
  const editor = await openEditor(page)
  const stem = await centre(stemOf(editor, 'verifier'))

  await page.mouse.move(stem.x - 30, stem.y)
  await page.mouse.move(stem.x, stem.y, { steps: 4 })
  await expect(page.getByTestId('insertion-plus')).toHaveCount(1)
  await page.screenshot({ path: 'test-results/canvas-sequence-hover-plus.png' })
  await page.getByTestId('insertion-plus').click()
  await expect(page.getByTestId('canvas-add-menu').locator('.canvas-menu__heading')).toContainText('Model Verifier')
})

test('deleting a lifeline counts the messages that go with it first (SQ-28, CC-B10)', async ({ page }) => {
  const editor = await openEditor(page)
  const head = await centre(editor.locator('g.participant-head[data-qualified-name="verifier"]'))

  await page.mouse.click(head.x, head.y, { button: 'right' })
  await page.getByRole('menuitem', { name: /Delete Model Verifier/ }).click()
  const dialog = page.getByTestId('canvas-counted-deletion')
  await expect(dialog).toContainText(/messages? go/)
  await expect(dialog.getByTestId('counted-deletion-confirm')).toContainText('Delete lifeline and')
  await page.screenshot({ path: 'test-results/canvas-sequence-counted-deletion.png' })
  await page.keyboard.press('Escape')
  await expect(dialog).toHaveCount(0)
  await expect(page.getByTestId('structure-changes')).toHaveText('No changes')
})

test('a Shapes drag says why beside the pointer where it cannot drop (CC-B6)', async ({ page }) => {
  const editor = await openEditor(page)
  await page.getByTestId('shapes-toggle').click()
  const entry = page.getByTestId('shapes-panel').locator('[data-kind="grouping"]')
  const from = await centre(entry)
  const stem = await centre(stemOf(editor, 'mcp'))

  await page.mouse.move(from.x, from.y)
  await page.mouse.down()
  await page.mouse.move(stem.x, stem.y, { steps: 8 })
  await expect(page.getByTestId('shapes-drag-preview')).toHaveClass(/refused/)
  await expect(page.getByTestId('shapes-drag-reason')).toContainText('fragment groups messages')
  await page.screenshot({ path: 'test-results/canvas-sequence-refused-drag.png' })
  await page.mouse.up()
  await expect(page.getByTestId('structure-changes')).toHaveText('No changes')
})
