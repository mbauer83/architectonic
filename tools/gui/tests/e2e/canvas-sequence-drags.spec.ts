/**
 * @verifies REQ@1795678685.0iGUiHR  edit a diagram on its canvas
 *
 * Canvas stage 4b, sequence, the drags (ACCEPTANCE-0.13.0-canvas SQ-7, SQ-9, SQ-11, SQ-15, SQ-16, OD-refused-drop):
 * a head dragged sideways reorders, a drag from a stem to another draws a message through the sort chooser, a drag
 * into the paper beyond the outer lifelines offers a lost message, a message dragged up moves in time — each saying
 * where it goes in a tag that follows the pointer.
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
const centre = async (element: Locator) => {
  const box = await element.boundingBox()
  if (!box) throw new Error('not drawn')
  return { x: box.x + box.width / 2, y: box.y + box.height / 2 }
}
const head = (editor: Locator, alias: string) =>
  editor.locator(`g.participant-head[data-qualified-name="${alias}"]`).first()
const stem = (editor: Locator, alias: string) =>
  editor.locator(`g.participant-lifeline[data-qualified-name="${alias}"] line`).first()
const tag = (page: Page) => page.getByTestId('shapes-drag-reason')
const changes = (page: Page) => page.getByTestId('structure-changes')

const drag = async (page: Page, from: { x: number; y: number }, to: { x: number; y: number }) => {
  await page.mouse.move(from.x, from.y)
  await page.mouse.down()
  await page.mouse.move(to.x, to.y, { steps: 10 })
}

test('a head dragged sideways reorders the lifelines and says where (SQ-7)', async ({ page }) => {
  const editor = await openEditor(page)
  const verifier = await centre(head(editor, 'verifier'))
  const queue = await centre(head(editor, 'queue'))

  await drag(page, verifier, { x: queue.x - 40, y: verifier.y })
  await expect(tag(page)).toHaveText('Model Verifier → position 3 (was 4)')
  await expect(editor.getByTestId('canvas-gesture-mark').and(editor.locator('[data-tone="slot"]'))).toHaveCount(1)
  await page.screenshot({ path: 'test-results/canvas-sequence-head-drag.png' })
  await page.mouse.up()

  await expect(changes(page)).toHaveText('1 change')
  await expect.poll(async () => {
    const order = await editor.locator('g.participant-head').evaluateAll((heads) =>
      heads.map((one) => one.getAttribute('data-qualified-name')))
    return order.indexOf('verifier') < order.indexOf('queue')
  }).toBe(true)
})

test('a drag from a stem to another draws a message at its height through the sort chooser (SQ-9, SQ-11)', async ({ page }) => {
  const editor = await openEditor(page)
  const before = await editor.locator('g.message').count()
  const mcp = await centre(stem(editor, 'mcp'))
  const verifier = await centre(stem(editor, 'verifier'))

  await drag(page, mcp, verifier)
  await expect(tag(page)).toContainText(/^new message \d+ of 10 — after ‘/)
  await page.screenshot({ path: 'test-results/canvas-sequence-message-drag.png' })
  await page.mouse.up()

  const chooser = page.getByTestId('canvas-type-chooser')
  await expect(chooser).toContainText('MCP / REST Write Surface → Model Verifier · message')
  await chooser.getByTestId('chooser-option').filter({ hasText: 'Asynchronous' }).click()
  await expect(changes(page)).toHaveText('1 change')
  await expect(editor.locator('g.message')).toHaveCount(before + 1)
})

test('a drag into the paper beyond the outer lifelines offers only a lost message and Cancel (SQ-15)', async ({ page }) => {
  const editor = await openEditor(page)
  await editor.getByTestId('structure-canvas-picture').evaluate((element) => { element.scrollLeft = 10_000 })
  const gui = await centre(stem(editor, 'gui'))
  const right = await editor.getByTestId('structure-canvas-picture').boundingBox()

  await drag(page, gui, { x: (right?.x ?? 0) + (right?.width ?? 0) - 12, y: gui.y })
  await expect(tag(page)).toContainText('lost message')
  await expect(editor.locator('[data-tone="zone"]')).toHaveCount(2)
  await page.mouse.up()

  const menu = page.getByTestId('canvas-add-menu')
  await expect(menu.getByRole('menuitem')).toHaveText([/Lost message from GUI \(SSE\)/, /Cancel/])
  await menu.getByRole('menuitem', { name: /Lost message/ }).click()
  await expect(changes(page)).toHaveText('1 change')
})

test('a message dragged up moves in time, keeping its lifelines (SQ-16)', async ({ page }) => {
  const editor = await openEditor(page)
  const second = await centre(editor.locator('g.message').nth(1).locator('text').first())
  const first = await centre(editor.locator('g.message').nth(0).locator('text').first())

  await drag(page, second, { x: second.x, y: first.y - 12 })
  await expect(tag(page)).toContainText('→ 1 (was 2): before ‘create / edit artifact’')
  await page.mouse.up()
  await expect(changes(page)).toHaveText('1 change')
  await expect(page.getByTestId('canvas-properties')).toContainText('Nothing selected.')
})
