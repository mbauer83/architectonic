/**
 * @verifies REQ@1795678685.0iGUiHR  edit a diagram on its canvas
 *
 * Canvas stage 4c, activity, part 2 (ACCEPTANCE-0.13.0-canvas AC-2, AC-10, AC-11, AC-12, AC-15, AC-16, AC-19,
 * CC-B8, CC-B14, AC-26, AC-18): a decision's condition and arm labels are typed in one strip; a decision may be made a
 * switch; an end's kind is chosen as it is made; a lane's name goes on to the next lane's with Tab; an object node
 * placed off the flow is tagged; the stored diagram's W050 is amber on open and never blocks Save; a "+" is in the Tab
 * order after its step; a deletion's loose ends are marked and hold Save until Connect to reconnects them.
 *
 * Nothing here saves: every session is left with nothing written.
 */
import { expect, test } from '@playwright/test'
import { drawn, label, menu, openEditor, rightClick, settled } from './activityCanvas'

test('a decision is named in one strip — condition, then, else — and may be made a switch (AC-11, AC-12)', async ({
  page,
}) => {
  const editor = await openEditor(page)

  await rightClick(page, label(editor, /^permit$/))
  await expect(menu(page).getByRole('menuitem')).toContainText([/Add branch/, /Make it a switch/,
    /Edit condition and labels/, /Note on/, /Move to lane/, /Delete/])
  await page.screenshot({ path: 'test-results/ac-12-menu.png' })
  await menu(page).getByRole('menuitem', { name: /Edit condition and labels/ }).click()

  const strip = page.getByTestId('canvas-in-place-name')
  await expect(strip.getByLabel('Condition')).toHaveValue('Does the meta-ontology permit this pair?')
  // The strip is kept on the screen, every field within reach, wherever the decision is drawn (AC-11).
  const shown = await strip.boundingBox()
  const room = page.viewportSize()
  expect(shown && room && shown.x >= 0 && shown.y >= 0 && shown.x + shown.width <= room.width
    && shown.y + shown.height <= room.height).toBe(true)
  await expect(strip.getByLabel('then')).toHaveValue('permitted')
  await expect(strip.getByLabel('else')).toHaveValue('refused')
  await strip.getByLabel('Condition').press('Tab')
  await expect(strip.getByLabel('then')).toBeFocused()
  await strip.getByLabel('then').fill('allowed')
  await page.screenshot({ path: 'test-results/ac-11-strip.png' })
  await strip.getByLabel('then').press('Enter')
  await expect(drawn(editor, /^allowed$/)).toBeVisible({ timeout: 20_000 })

  await rightClick(page, label(editor, /^permit$/))
  await menu(page).getByRole('menuitem', { name: /Make it a switch/ }).click()
  await expect(editor.getByText(/^3 changes/)).toBeVisible({ timeout: 20_000 })
  await settled(editor)
  // "+ case" stands beside the switch, as its menu offers it (AC-13).
  await expect(editor.getByTestId('canvas-notice-act').filter({ hasText: '+ case' })).toBeVisible()
  await rightClick(page, label(editor, /^permit$/))
  await expect(menu(page).getByRole('menuitem')).toContainText([/\+ case/])
  await page.keyboard.press('Escape')
  await expect(drawn(editor, /^allowed$/)).toBeVisible()
  await page.screenshot({ path: 'test-results/ac-12-switch.png' })
})

test('a fork shows "+ branch" beside it, and with two branches offers removing the fork instead (AC-14)', async ({
  page,
}) => {
  const editor = await openEditor(page)
  await label(editor, /^Drag$/).click()
  await page.keyboard.press('n')
  await menu(page).getByRole('menuitem', { name: /^Fork/ }).click()
  const grow = editor.getByTestId('canvas-notice-act').filter({ hasText: '+ branch' })
  await expect(grow).toBeVisible({ timeout: 20_000 })
  await settled(editor)
  await page.screenshot({ path: 'test-results/ac-14-fork.png' })

  // The fork's bar is drawn just left of its button.
  const button = await grow.boundingBox()
  if (!button) throw new Error('not drawn')
  await page.mouse.click(button.x - 14, button.y + 3, { button: 'right' })
  await menu(page).getByRole('menuitem', { name: /Remove a branch/ }).click()
  await expect(menu(page)).toContainText('A fork keeps at least two branches (A10)')
  await expect(menu(page).getByRole('menuitem')).toHaveText([/Remove the fork instead/])
  await page.screenshot({ path: 'test-results/ac-14-forkmin.png' })
  await page.keyboard.press('Escape')

  await grow.click()
  await expect(editor.getByText(/^2 changes/)).toBeVisible({ timeout: 20_000 })
})

test('an end\'s kind is chosen as it is made (AC-15)', async ({ page }) => {
  const editor = await openEditor(page)

  await label(editor, /^transaction,$/).click()
  await page.keyboard.press('n')
  await expect(menu(page).getByRole('menuitem', { name: /End…/ })).toBeVisible()
  await menu(page).getByRole('menuitem', { name: /End…/ }).click()
  await expect(menu(page).getByRole('menuitem')).toHaveText([/Stop/, /Kill/, /Detach/])
  await page.screenshot({ path: 'test-results/ac-15-end.png' })
  await menu(page).getByRole('menuitem', { name: /Kill/ }).click()
  await expect(editor.getByText(/^1 change/)).toBeVisible({ timeout: 20_000 })
})

test('Tab goes on from a lane\'s name to the next lane\'s (AC-2)', async ({ page }) => {
  const editor = await openEditor(page)

  await label(editor, /^You$/).click()
  await page.keyboard.press('F2')
  const naming = page.getByTestId('canvas-in-place-name').getByRole('textbox')
  await expect(naming).toHaveValue('You')
  await naming.press('Tab')
  await expect(page.getByTestId('canvas-in-place-name').getByRole('textbox')).toHaveValue('Architectonic')
  await page.screenshot({ path: 'test-results/ac-2-tab.png' })
})

test('an object node placed off the flow is tagged until a flow joins it (AC-16)', async ({ page }) => {
  const editor = await openEditor(page)
  const picture = editor.getByTestId('structure-canvas-picture')

  // A new lane, empty: the tag is the only thing drawn beside the object node.
  await rightClick(page, picture, 0.5, 0.01)
  await menu(page).getByRole('menuitem', { name: /Lane at the right end/ }).click()
  await page.getByTestId('canvas-in-place-name').getByRole('textbox').press('Enter')
  await expect(label(editor, /Lane/)).toBeVisible({ timeout: 20_000 })
  await rightClick(page, picture, 0.97, 0.5)
  await menu(page).getByRole('menuitem', { name: /Object node here/ }).click()
  const naming = page.getByTestId('canvas-in-place-name').getByRole('textbox')
  await naming.fill('Draft')
  await naming.press('Enter')
  await expect(editor.getByText('not in the flow — connect it')).toBeVisible({ timeout: 20_000 })
  await page.screenshot({ path: 'test-results/ac-16-object.png' })
})

test('a right-click in a lane holding steps, away from its flows, opens the lane\'s own menu', async ({ page }) => {
  const editor = await openEditor(page)
  // The rule between the first two lanes: just right of it is the second lane, away from its steps' "+"s.
  const rules = await editor.locator('.svg-wrap svg line[style*="stroke-width:1.5"]').evaluateAll((lines) =>
    lines.map((line) => line.getBoundingClientRect()).filter((box) => box.height > 200)
      .map((box) => ({ x: box.x, y: box.y, height: box.height })).sort((a, b) => a.x - b.x))
  const rule = rules[1]
  if (!rule) throw new Error('no lanes drawn')

  const y = Math.min(rule.y + rule.height * 0.55, (page.viewportSize()?.height ?? 720) - 40)
  await page.mouse.click(rule.x + 6, y, { button: 'right' })

  await expect(menu(page)).toContainText(/^In /)
  await expect(menu(page).getByRole('menuitem', { name: /here, not yet on a flow/ })).toBeVisible()
  await page.screenshot({ path: 'test-results/ac-16-lane-reach.png' })
})

test('re-pointing an arm dims the targets whose loop cannot be drawn, saying W049 (AC-17)', async ({ page }) => {
  const editor = await openEditor(page)

  await rightClick(page, label(editor, /^permit$/))
  await menu(page).getByRole('menuitem', { name: /Point an arm elsewhere/ }).click()
  await menu(page).getByRole('menuitem', { name: /the ‘refused’ arm/ }).click()
  await expect(menu(page)).toContainText('Point the ‘refused’ arm to')

  const dimmed = menu(page).locator('.canvas-menu__entry--dimmed')
  await expect(dimmed.filter({ hasText: /W049/ }).first()).toBeVisible({ timeout: 20_000 })
  const all = await menu(page).getByRole('menuitem').count()
  expect(await dimmed.count()).toBeLessThan(all)
  await page.screenshot({ path: 'test-results/ac-17-repoint.png' })
})

test('dragging an arm\'s end onto another step points the arm there (AC-17, the deferred gesture)', async ({
  page,
}) => {
  const editor = await openEditor(page)
  // The step the ‘refused’ arm arrives at, and where it arrives: the middle of the top of its shape, which is the
  // outline drawn just before its label (each word of a label is a link of its own).
  const remedy = label(editor, /^Reverse$/)
  await remedy.scrollIntoViewIfNeeded()
  const shape = await remedy.evaluate((link) => {
    const outline = link.previousElementSibling
    const box = outline?.getBoundingClientRect()
    return box ? { x: box.x, y: box.y, width: box.width } : null
  })
  if (!shape) throw new Error('the step has no shape')
  const end = { x: shape.x + shape.width / 2, y: shape.y + 1 }
  const onto = await label(editor, /^Report$/).boundingBox()
  if (!onto) throw new Error('no target')

  await page.mouse.move(end.x, end.y)
  await page.mouse.down()
  await page.mouse.move(end.x + 10, end.y + 6, { steps: 3 })
  await page.mouse.move(onto.x + onto.width / 2, onto.y + onto.height / 2, { steps: 10 })
  await expect(page.getByText(/^refused → ‘Report what would be/)).toBeVisible()
  await page.screenshot({ path: 'test-results/ac-17-drag.png' })
  await page.mouse.up()

  await expect(editor.getByText(/^\d+ changes?/)).toBeVisible({ timeout: 20_000 })
  await expect(page.getByRole('button', { name: /^Undo/ })).toBeEnabled()
})

test('a module rule\'s finding is an amber tag on its step and never blocks Save (CC-B7, CC-B8)', async ({ page }) => {
  const editor = await openEditor(page)

  await rightClick(page, label(editor, /^bound$/))
  await menu(page).getByRole('menuitem', { name: /Connect to/ }).click()
  await menu(page).getByRole('menuitem', { name: /Where does it come/ }).click()
  await expect(editor.getByTestId('finding-mark-W049').first()).toBeVisible({ timeout: 20_000 })
  await expect(page.getByRole('button', { name: /^Save/ })).toBeEnabled()
  await page.screenshot({ path: 'test-results/cc-b7-w049.png' })
})

test('a "+" is in the Tab order after its step, and Enter on it opens its menu (AC-10)', async ({ page }) => {
  const editor = await openEditor(page)

  await label(editor, /^Drag$/).click()
  await page.keyboard.press('Tab')
  const reached = editor.locator('[data-testid="insertion-plus"][data-reached]')
  await expect(reached).toBeVisible()
  await page.screenshot({ path: 'test-results/ac-10-reached.png' })
  await page.keyboard.press('Enter')
  await expect(menu(page)).toContainText(/after ‘Drag a link/i)
  await expect(menu(page).getByRole('menuitem').first()).toContainText('Action')
})

test('a deletion that leaves loose ends marks them, holds Save, and Connect to reconnects (AC-26, CC-B14, AC-18)',
  async ({ page }) => {
    const editor = await openEditor(page)
    const connect = async (from: RegExp, to: RegExp) => {
      await rightClick(page, label(editor, from))
      await menu(page).getByRole('menuitem', { name: /Connect to/ }).click()
      await menu(page).getByRole('menuitem', { name: to }).click()
      await settled(editor)
    }

    // A second way into "Report what…" makes it a join, so deleting it leaves loose ends rather than a chain.
    await connect(/^Reverse$/, /Report what/)
    await rightClick(page, label(editor, /^Report$/))
    await menu(page).getByRole('menuitem', { name: /Delete/ }).click()
    await expect(page.getByTestId('save-hold')).toContainText(/loose ends? — reconnect them or undo/,
      { timeout: 20_000 })
    await expect(editor.getByTestId('loose-end').first()).toBeVisible()
    await expect(page.getByRole('button', { name: /^Save/ })).toBeDisabled()
    await page.getByTestId('structure-changes').click()
    await expect(page.getByTestId('change-group-blocking')).toBeVisible()
    // A deleted step is named as it was, not by its id.
    await expect(page.getByTestId('change-list')).toContainText('Delete Report what')
    await page.screenshot({ path: 'test-results/ac-26-loose.png' })
    await page.getByTestId('structure-changes').click()

    const stubs = await editor.getByTestId('loose-end').count()
    await connect(/^Reverse$/, /Write it/)
    await expect(editor.getByTestId('loose-end')).not.toHaveCount(stubs, { timeout: 20_000 })
    await page.screenshot({ path: 'test-results/ac-26-reconnected.png' })
  })
