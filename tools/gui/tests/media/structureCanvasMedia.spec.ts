import { expect, test, type Locator, type Page } from '@playwright/test'
import { capture, watch, type CaptureProvenance } from './mediaHelpers'

/**
 * The documentation's pictures of edit mode on the three diagram types that hold content of their own: a
 * sequence diagram with the menu at the pointer open, an activity diagram with an insertion point on a flow,
 * and a data-type diagram with a card held mid-drag.
 *
 * Nothing here writes. A menu is opened and left, a pointer is held over a flow, and the one drag is given up
 * with the session discarded, so each diagram is as it was before the shot.
 */
const SEQUENCE = 'SEQ@1781338373.XPtsGv.from-a-write-to-a-consistent-broadcast-state'
/** The lifeline whose stem the menu is opened on. */
const LIFELINE = 'verifier'
const ACTIVITY = 'ACT@1786234873.w_H9LsR.working-in-a-scratchpad-area'
/** A word of the step whose outgoing flow shows the insertion point. */
const STEP = /Drag/
const DATATYPE = 'DATATY@1782085920.9Nrbqf.artifact-persistence-model'
/** The card that is dragged. */
const CARD = '_CLF_1782085920_GKQcVR_frontmatter'

const provenance = (testName: string, diagram: string): CaptureProvenance => ({
  test_name: testName,
  artifact_ids: [diagram],
  synthetic_augmentation: false,
})

const edit = async (page: Page, diagram: string): Promise<Locator> => {
  await page.goto(`/diagrams/${encodeURIComponent(diagram)}`, { waitUntil: 'load' })
  await expect(page.locator('.svg-wrap svg')).toBeVisible({ timeout: 30_000 })
  await page.getByTestId('diagram-edit').click()
  const editor = page.getByTestId('structure-canvas-editor')
  await expect(editor).toHaveAttribute('data-ready', 'true', { timeout: 30_000 })
  await expect(editor.locator('.svg-wrap svg')).toBeVisible()
  return editor
}

const boxOf = async (shape: Locator): Promise<{ x: number; y: number; width: number; height: number }> => {
  const box = await shape.boundingBox()
  if (!box) throw new Error('not drawn')
  return box
}

const leaveWithoutSaving = async (page: Page): Promise<void> => {
  await page.getByRole('button', { name: /Done/ }).click()
  const discard = page.getByTestId('discard-and-exit')
  if (await discard.count()) await discard.click()
  await expect(page.getByTestId('structure-canvas-editor')).toHaveCount(0)
}

test.beforeEach(async ({ context }) => {
  // The shapes panel as a first visit has it, whatever an earlier session left open.
  await context.addInitScript(() => { localStorage.removeItem('arch.canvas.shapes-panel') })
})

test('a sequence diagram in edit mode, with the menu at the pointer', async ({ page }) => {
  const problems = watch(page)
  const editor = await edit(page, SEQUENCE)
  const stem = await boxOf(editor.locator(`g.participant-lifeline[data-qualified-name="${LIFELINE}"] line`).first())

  await page.mouse.click(stem.x + stem.width / 2, stem.y + stem.height / 2, { button: 'right' })
  const menu = page.getByTestId('canvas-add-menu')
  await expect(menu.getByRole('menuitem').first()).toBeVisible()
  await capture(page, 'diagram-edit-sequence-menu.png',
    provenance('a sequence diagram in edit mode, with the menu at the pointer', SEQUENCE))

  await page.keyboard.press('Escape')
  await expect(menu).toHaveCount(0)
  await leaveWithoutSaving(page)
  expect(problems, 'runtime problems while capturing diagram-edit-sequence-menu.png').toEqual([])
})

test('an activity diagram in edit mode, with an insertion point on a flow', async ({ page }) => {
  const problems = watch(page)
  const editor = await edit(page, ACTIVITY)
  const step = await boxOf(
    editor.locator('.svg-wrap svg a').filter({ hasText: STEP }).first().locator('xpath=preceding-sibling::*[1]'),
  )

  await page.mouse.move(step.x + step.width / 2, step.y + step.height + 4)
  await expect(editor.getByTestId('insertion-plus').first()).toBeVisible()
  await capture(page, 'diagram-edit-activity-insert.png',
    provenance('an activity diagram in edit mode, with an insertion point on a flow', ACTIVITY))

  await leaveWithoutSaving(page)
  expect(problems, 'runtime problems while capturing diagram-edit-activity-insert.png').toEqual([])
})

test('a data-type diagram in edit mode, with a card held mid-drag', async ({ page }) => {
  const problems = watch(page)
  const editor = await edit(page, DATATYPE)
  const card = await boxOf(editor.locator(`g.entity[data-qualified-name$="${CARD}"] rect`).first())
  const held = { x: card.x + card.width / 2, y: card.y + card.height * 0.15 }

  await page.mouse.move(held.x, held.y)
  await page.mouse.down()
  await page.mouse.move(held.x + 12, held.y + 6, { steps: 3 })
  await page.mouse.move(held.x + 70, held.y + 36, { steps: 10 })
  await expect(page.getByText(/^Move /)).toBeVisible()
  await capture(page, 'diagram-edit-datatype-drag.png',
    provenance('a data-type diagram in edit mode, with a card held mid-drag', DATATYPE))

  await page.mouse.up()
  await leaveWithoutSaving(page)
  expect(problems, 'runtime problems while capturing diagram-edit-datatype-drag.png').toEqual([])
})
