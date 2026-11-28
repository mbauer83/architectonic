/**
 * @verifies REQ@1795678685.0iGUiHR  edit a diagram on its canvas
 *
 * Canvas stage 4c, activity, the drags (ACCEPTANCE-0.13.0-canvas AC-5, AC-9, AC-21, AC-26): a lane header dragged
 * onto another lane's column reorders the lanes, its steps with it; a kind dragged from the Shapes panel drops on a "+"
 * and is named in place; a step dragged onto another "+" moves there in the flow, where it left joined; a loose end's
 * stub dragged onto a step reconnects it. Each drag says what it does while it is under way, and is one change.
 *
 * Nothing here saves: every session is left with nothing written.
 */
import { expect, test, type Locator, type Page } from '@playwright/test'
import { label, menu, openEditor, rightClick, settled } from './activityCanvas'

// Tall enough that the picture is drawn whole: a drag's ends are measured before it starts, and a scroll between
// measuring one and the other would move the first.
test.use({ viewport: { width: 1280, height: 1600 } })

const centre = async (target: Locator) => {
  await target.scrollIntoViewIfNeeded()
  const box = await target.boundingBox()
  if (!box) throw new Error('not drawn')
  return { x: box.x + box.width / 2, y: box.y + box.height / 2 }
}

/** Press at `from`, travel to `to` in steps, and leave the button down: the drag's tag is then on the screen. */
const dragTo = async (page: Page, from: { x: number; y: number }, to: { x: number; y: number }) => {
  await page.mouse.move(from.x, from.y)
  await page.mouse.down()
  await page.mouse.move(from.x + 8, from.y + 8, { steps: 2 })
  await page.mouse.move(to.x, to.y, { steps: 12 })
}

/** The "+" the picture draws just below a step, shown by hovering there. */
const plusBelow = async (page: Page, editor: Locator, step: Locator) => {
  await step.scrollIntoViewIfNeeded()
  const shape = step.locator('xpath=preceding-sibling::*[1]')
  const box = await shape.boundingBox()
  if (!box) throw new Error('not drawn')
  await page.mouse.move(box.x + box.width / 2, box.y + box.height + 4)
  const plus = editor.getByTestId('insertion-plus').first()
  await expect(plus).toBeVisible()
  return centre(plus)
}

test('a lane header dragged onto another column reorders the lanes, its steps with it (AC-5)', async ({ page }) => {
  const editor = await openEditor(page)
  const you = editor.locator('.svg-wrap svg a text').filter({ hasText: /^You$/ }).first()
  const other = await centre(editor.locator('.svg-wrap svg a text').filter({ hasText: /^Architectonic$/ }).first())

  await dragTo(page, await centre(you), { x: other.x, y: other.y + 200 })
  await expect(page.getByText(/You → column 2 \(was 1\); its \d+ steps move with it, the flow is unchanged/))
    .toBeVisible()
  await page.screenshot({ path: 'test-results/ac-5-drag.png' })
  await page.mouse.up()

  await expect(editor.getByText(/^1 change\b/)).toBeVisible({ timeout: 20_000 })
  await settled(editor)
  const [first, second] = await Promise.all([centre(label(editor, /^Architectonic$/)), centre(label(editor, /^You$/))])
  expect(first.x).toBeLessThan(second.x)
  await page.getByTestId('structure-changes').click()
  await expect(page.getByTestId('change-list')).toContainText('You → column 2 (was 1)')
})

test('a kind dragged from the Shapes panel drops on a "+" and is named in place (AC-9)', async ({ page }) => {
  const editor = await openEditor(page)
  await page.keyboard.press('Shift+P')
  const action = page.getByTestId('shapes-panel').getByText('Action', { exact: true })
  const plus = editor.getByTestId('insertion-plus')

  const from = await centre(action)
  await page.mouse.move(from.x, from.y)
  await page.mouse.down()
  await page.mouse.move(from.x + 200, from.y + 100, { steps: 5 })
  await expect.poll(async () => plus.count()).toBeGreaterThan(3)
  const target = await centre(plus.nth(2))
  await page.mouse.move(target.x, target.y, { steps: 8 })
  await page.screenshot({ path: 'test-results/ac-9-over.png' })
  await page.mouse.up()

  const naming = page.getByTestId('canvas-in-place-name').getByRole('textbox')
  await expect(naming).toBeFocused({ timeout: 20_000 })
  await naming.fill('Dropped from the panel')
  await naming.press('Enter')
  await expect(label(editor, /^panel$/)).toBeVisible({ timeout: 20_000 })
  await expect(editor.getByText(/^1 change\b/)).toBeVisible()
  await page.screenshot({ path: 'test-results/ac-9-dropped.png' })
})

test('a step dragged onto another "+" moves there in the flow, where it left joined (AC-21)', async ({ page }) => {
  const editor = await openEditor(page)
  const target = await plusBelow(page, editor, label(editor, /^Check$/))

  await dragTo(page, await centre(label(editor, /^Optionally$/)), target)
  const says = /‘Optionally.*’ moves here, in .*, after ‘Check that pair.*’; where it left, .* flows on to/
  await expect(page.getByText(says)).toBeVisible()
  await page.screenshot({ path: 'test-results/ac-21-flow.png' })
  await page.mouse.up()

  await expect(editor.getByText(/^1 change\b/)).toBeVisible({ timeout: 20_000 })
  await settled(editor)
  const [check, moved] = await Promise.all([centre(label(editor, /^Check$/)), centre(label(editor, /^Optionally$/))])
  expect(moved.y).toBeGreaterThan(check.y)
  await page.screenshot({ path: 'test-results/ac-21-moved.png' })
})

test('a loose end\'s stub dragged onto a step reconnects it (AC-26)', async ({ page }) => {
  const editor = await openEditor(page)
  // A second way into "Report what…" makes it a join, so deleting it leaves loose ends rather than a chain.
  await rightClick(page, label(editor, /^Reverse$/))
  await menu(page).getByRole('menuitem', { name: /Connect to/ }).click()
  await menu(page).getByRole('menuitem', { name: /Report what/ }).click()
  await settled(editor)
  await rightClick(page, label(editor, /^Report$/))
  await menu(page).getByRole('menuitem', { name: /Delete/ }).click()
  const stubs = editor.getByTestId('loose-end')
  await expect(stubs.first()).toBeVisible({ timeout: 20_000 })
  const before = await stubs.count()

  // A step that lost its way on — here the decision that lost an arm; "Write it…" lost its way in — dropped on
  // "Write it…" flows on to it.
  const lostWayOn = editor.locator('[data-loose-end]:not([data-loose-end="a_write"])').first()
  await dragTo(page, await centre(lostWayOn), await centre(label(editor, /^transaction,$/)))
  await expect(page.getByText(/flows on to ‘Write it/)).toBeVisible()
  await page.screenshot({ path: 'test-results/ac-26-stub-drag.png' })
  await page.mouse.up()

  // The decision grows back its arm, which also gives "Write it…" its way in again: both stubs go.
  await expect.poll(async () => stubs.count(), { timeout: 20_000 }).toBeLessThan(before)
  await page.screenshot({ path: 'test-results/ac-26-stub-reconnected.png' })
})
