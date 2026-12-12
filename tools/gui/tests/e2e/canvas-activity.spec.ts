/**
 * @verifies REQ@1795678685.0iGUiHR  edit a diagram on its canvas
 *
 * Canvas stage 4c, activity (ACCEPTANCE-0.13.0-canvas AC-0, AC-3, AC-4, AC-7, AC-8, AC-9, AC-20, AC-22, AC-23, AC-24,
 * AC-25, AC-28, AC-29, CC-B13, CC-L5, CC-L11): *Edit* opens the canvas in place with *Done* in the header; above the
 * lanes only a lane is offered; a "+" on a flow offers the step kinds and inserts in its own lane, naming the new step in place; a step's
 * menu offers what may be added at it, then a move and Delete; deleting a step in a plain chain goes at once with
 * Undo; a lane holding steps asks where they move; a lane's panel shows its name and binding; consecutive steps group
 * in a partition; a region asks where an interruption goes; `Alt`+arrows move a step into the next lane and along
 * its flow. An insert is one row of the change list. The picture redraws from the server after every step.
 *
 * Nothing here saves: every session is left with nothing written.
 */
import { expect, test } from '@playwright/test'
import { label, menu, openEditor, rightClick, settled } from './activityCanvas'

test('Edit opens the canvas in place, with Done in the header and the activity hint (AC-0, CC-L11)', async ({
  page,
}) => {
  const editor = await openEditor(page)

  await expect(page.getByRole('button', { name: /Done/ })).toBeVisible()
  await expect(editor).toHaveAttribute('data-arrangement', 'banded-flow')
  await expect(page.getByTestId('structure-canvas-hint')).toContainText('Drop on a ⊕ to insert into the flow')
  await expect(editor.getByText('Automatic layout')).toHaveCount(0)
  await page.screenshot({ path: 'test-results/ac-0-edit.png' })

  await page.getByRole('button', { name: /Done/ }).click()
  await expect(editor).toHaveCount(0)
})

test('above the lanes only a lane is offered (AC-4)', async ({ page }) => {
  const editor = await openEditor(page)
  const picture = editor.getByTestId('structure-canvas-picture')

  await rightClick(page, picture, 0.5, 0.01)

  await expect(menu(page)).toContainText('Above the lanes')
  // What may be added there is a lane and nothing else; a new diagram is not added to this one (B212).
  await expect(menu(page).getByRole('menuitem')).toHaveText([/Lane at the right end/, /New diagram…/])
  await page.screenshot({ path: 'test-results/ac-4-above.png' })
})

test('a "+" on a flow offers the step kinds and inserts in its own lane, named in place (AC-3, AC-8)', async ({
  page,
}) => {
  const editor = await openEditor(page)
  const first = label(editor, /Drag/).locator('xpath=preceding-sibling::*[1]')
  const box = await first.boundingBox()
  if (!box) throw new Error('not drawn')

  await page.mouse.move(box.x + box.width / 2, box.y + box.height + 4)
  const plus = editor.getByTestId('insertion-plus').first()
  await expect(plus).toBeVisible()
  await plus.click()
  await expect(menu(page)).toContainText(/In .*, after ‘Drag a link/i)
  // The "+" opens the menu every opener shows: the kinds that fit there, then a new diagram (B212).
  await expect(menu(page).getByRole('menuitem')).toHaveText([/Action/, /Decision/, /Switch/, /Fork/, /Object node/,
    /Note on/, /New diagram…/])
  await page.screenshot({ path: 'test-results/ac-3-plus.png' })

  await menu(page).getByRole('menuitem', { name: /Action/ }).click()
  const naming = page.getByRole('textbox').last()
  await expect(naming).toBeFocused()
  await naming.fill('Check the area')
  await naming.press('Enter')
  await expect(label(editor, /^area$/)).toBeVisible({ timeout: 20_000 })
  // One row for the insert, though it lets the flow go first (CC-B13).
  await expect(editor.getByText(/^1 change\b/)).toBeVisible()
  await page.screenshot({ path: 'test-results/ac-8-named.png' })
})

test('a step\'s menu offers what may be added at it, then a move and Delete; Delete joins a plain chain (AC-24, AC-25)',
  async ({ page }) => {
    const editor = await openEditor(page)
    const target = label(editor, /Drag/)

    await rightClick(page, target)
    await expect(menu(page).getByRole('menuitem')).toContainText([/Rename/, /Note on/, /Insert after/,
      /Move to lane/, /Delete/])
    await page.screenshot({ path: 'test-results/ac-24-menu.png' })
    await menu(page).getByRole('menuitem', { name: /Delete/ }).click()

    await expect(page.getByText(/deleted\./)).toBeVisible()
    await expect(page.getByRole('button', { name: 'Undo' }).last()).toBeVisible()
    await expect(label(editor, /Drag/)).toHaveCount(0, { timeout: 20_000 })
    await page.screenshot({ path: 'test-results/ac-25-chain.png' })
  })

test('a lane header offers a lane either side and Delete, which asks where its steps move (AC-6, AC-28)', async ({
  page,
}) => {
  const editor = await openEditor(page)
  const header = editor.locator('.svg-wrap svg a text').filter({ hasText: /^You$/ }).first()

  await rightClick(page, header)
  await expect(menu(page).getByRole('menuitem')).toContainText([/Add lane to the left/, /Add lane to the right/,
    /Delete/])
  await menu(page).getByRole('menuitem', { name: /Delete/ }).click()

  const dialog = page.getByTestId('canvas-choice-prompt')
  await expect(dialog).toContainText('Where do its steps move?')
  await expect(dialog.getByRole('button', { name: /Move .* steps and delete/ })).toBeVisible()
  await page.screenshot({ path: 'test-results/ac-28-lane.png' })
})

test('a lane selected shows its name and what it represents (AC-7)', async ({ page }) => {
  const editor = await openEditor(page)
  const header = editor.locator('.svg-wrap svg a text').filter({ hasText: /^You$/ }).first()

  await header.click()

  const panel = page.getByTestId('canvas-properties')
  await expect(panel).toContainText('lane')
  await expect(panel.locator('input').first()).toHaveValue('You')
  await expect(panel).toContainText('Represents')
  await page.screenshot({ path: 'test-results/ac-7-panel.png' })
})

test('the Shapes panel groups the activity kinds, and a drag shows every "+" (CC-L5, AC-9)', async ({ page }) => {
  const editor = await openEditor(page)

  await page.keyboard.press('Shift+P')
  const shapes = page.getByTestId('shapes-panel')
  await expect(shapes).toContainText('In a lane')
  await expect(shapes).toContainText('Around steps')
  const action = shapes.getByText('Action', { exact: true })
  const box = await action.boundingBox()
  if (!box) throw new Error('not drawn')
  await page.mouse.move(box.x + 5, box.y + 5)
  await page.mouse.down()
  await page.mouse.move(box.x + 200, box.y + 100, { steps: 5 })

  await expect.poll(async () => editor.getByTestId('insertion-plus').count()).toBeGreaterThan(3)
  await page.screenshot({ path: 'test-results/ac-9-handles.png' })
  await page.mouse.up()
})

test('consecutive steps group in a partition (AC-22, finding 8)', async ({ page }) => {
  const editor = await openEditor(page)

  await label(editor, /Optionally/).click()
  await label(editor, /Drag/).click({ modifiers: ['Shift'] })
  await rightClick(page, label(editor, /Drag/))

  await expect(menu(page)).toContainText('2 steps')
  await expect(menu(page).getByRole('menuitem')).toContainText([/Group in partition/, /Make interruptible region/,
    /Delete 2 steps/])
  await page.screenshot({ path: 'test-results/ac-22-group.png' })
  await menu(page).getByRole('menuitem', { name: /Group in partition/ }).click()
  const naming = page.getByRole('textbox').last()
  await expect(naming).toBeFocused()
  await naming.fill('Linking')
  await naming.press('Enter')
  await expect(label(editor, /^Linking$/)).toBeVisible({ timeout: 20_000 })
  await page.screenshot({ path: 'test-results/ac-22-grouped.png' })
})

test('a region asks where the flow goes when interrupted, offering only steps outside it (AC-23)', async ({ page }) => {
  const editor = await openEditor(page)

  await label(editor, /Optionally/).click()
  await label(editor, /Drag/).click({ modifiers: ['Shift'] })
  await rightClick(page, label(editor, /Drag/))
  await menu(page).getByRole('menuitem', { name: /Make interruptible region/ }).click()
  await expect(menu(page)).toContainText('Where does the flow go when this is interrupted?')
  await expect(menu(page).getByRole('menuitem', { name: /Drag a link/ })).toHaveCount(0)
  await page.screenshot({ path: 'test-results/ac-23-region.png' })
  await menu(page).getByRole('menuitem', { name: /Report what/ }).click()
  await expect(editor.getByText(/^1 change\b/)).toBeVisible({ timeout: 20_000 })
})

test('Alt+arrows move a step: sideways into the next lane, down along its flow (AC-20, AC-29)', async ({ page }) => {
  const editor = await openEditor(page)

  await label(editor, /Optionally/).click()
  await page.keyboard.press('Alt+ArrowRight')
  await expect(page.getByText('into Architectonic — same place in the flow')).toBeVisible()
  await expect(editor.getByText(/^1 change\b/)).toBeVisible({ timeout: 20_000 })
  await settled(editor)
  await page.keyboard.press('Alt+ArrowDown')
  await expect(page.getByText(/after ‘Drag a link.*’ — the flow is joined where it left/)).toBeVisible()
  // Three flows let go and three made are one step, and one row in its own words (AC-29).
  await expect(editor.getByText(/^2 changes/)).toBeVisible({ timeout: 20_000 })
  await page.getByTestId('structure-changes').click()
  await expect(page.getByTestId('change-list'))
    .toContainText(/‘Optionally.*’ after ‘Drag a link.*’ — the flow is joined where it left/)
  await page.screenshot({ path: 'test-results/ac-29-moved.png' })
})
