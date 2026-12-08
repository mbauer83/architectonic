/**
 * @verifies REQ@1795678685.0iGUiHR  edit a diagram on its canvas
 *
 * Canvas stage 4b, sequence, selection and keyboard (ACCEPTANCE-0.13.0-canvas SQ-2, SQ-7, SQ-8, SQ-16, SQ-20, SQ-22,
 * SQ-29, CC-K1, CC-K4, CC-K5, CC-K7, CC-K8, CC-L4, CC-L8): a new lifeline is named where it is drawn, its kinds listed under
 * the name; a click selects and the Properties panel follows; `Tab` reads heads then messages; `Alt`+arrows reorder
 * and say where; `F2` names; consecutive messages are grouped from their menu, the guard typed in place.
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
/** A message's label, by its place in time (1-based): what a click on the message lands on. */
const arrow = (editor: Locator, nth: number) => editor.locator('g.message').nth(nth - 1).locator('text').first()
const changes = (page: Page) => page.getByTestId('structure-changes')

test('a new lifeline is named where it is drawn, its kinds listed under the name, in one step (SQ-2)', async ({ page }) => {
  const editor = await openEditor(page)
  const between = await centre(head(editor, 'queue'))
  const right = await centre(head(editor, 'verifier'))

  await page.mouse.move((between.x + right.x) / 2, between.y)
  await page.getByTestId('insertion-plus').click()
  await page.getByRole('menuitem', { name: /Lifeline here/ }).click()
  const naming = page.getByTestId('canvas-in-place-name')
  await expect(naming.getByRole('textbox', { name: 'Name' })).toHaveValue(/^Lifeline \d+$/, { timeout: 15_000 })
  await expect(naming.getByRole('option')).toHaveText(['participant', 'actor', 'boundary', 'control', 'entity',
    'database', 'queue'])
  await page.keyboard.type('Index Builder')
  await page.keyboard.press('ArrowDown')
  await page.keyboard.press('ArrowDown')
  await page.keyboard.press('ArrowDown')
  await page.screenshot({ path: 'test-results/canvas-sequence-name-in-place.png' })
  await page.keyboard.press('Enter')

  await expect(naming).toHaveCount(0)
  await expect(editor.locator('g.participant-head', { hasText: 'Index Builder' })).toHaveCount(1)
  await expect(changes(page)).toHaveText('1 change')
  await expect(page.getByTestId('canvas-properties-heading')).toHaveText('Index Builder')
  await expect(page.getByTestId('canvas-properties').locator('[data-field="participant_type"] select'))
    .toHaveValue('control')
  await page.getByRole('button', { name: 'Undo' }).click()
  await expect(changes(page)).toHaveText('No changes')
  await expect(editor.locator('g.participant-head', { hasText: 'Index Builder' })).toHaveCount(0)
})

test('a click selects a head and the Properties panel follows it; the paper clears it (SQ-8, CC-L8)', async ({ page }) => {
  const editor = await openEditor(page)
  const panel = page.getByTestId('canvas-properties')
  await expect(panel).toContainText('Nothing selected.')

  await head(editor, 'verifier').click()
  await expect(page.getByTestId('canvas-properties-heading')).toHaveText('Model Verifier')
  await expect(page.getByTestId('canvas-properties-kind')).toHaveText('lifeline')
  await expect(panel.locator('[data-field="label"] input')).toHaveValue('Model Verifier')
  await expect(panel.locator('[data-field="participant_type"] select')).toHaveValue('control')
  await expect(panel.locator('[data-field="entity_id"]')).toContainText('Represents')
  await expect(editor.getByTestId('canvas-selected').first()).toHaveAttribute('data-node', 'verifier')
  await page.screenshot({ path: 'test-results/canvas-sequence-properties.png' })

  await panel.locator('[data-field="participant_type"] select').selectOption('entity')
  await expect(changes(page)).toHaveText('1 change')

  const box = await editor.getByTestId('structure-canvas-picture').boundingBox()
  await page.mouse.click((box?.x ?? 0) + 3, (box?.y ?? 0) + 3)
  await expect(panel).toContainText('Nothing selected.')
})

test('Tab reads heads then messages, Alt+arrows reorder and say where, F2 names (SQ-29, SQ-7, SQ-16, CC-K5, CC-K7)', async ({ page }) => {
  const editor = await openEditor(page)
  await editor.getByTestId('structure-canvas-picture').focus()

  await page.keyboard.press('Tab')
  await expect(page.getByTestId('canvas-properties-heading')).toHaveText('Author or AI Agent')
  await page.keyboard.press('ArrowRight')
  await expect(page.getByTestId('canvas-properties-heading')).toHaveText('MCP / REST Write Surface')
  await page.keyboard.press('Alt+ArrowRight')
  await expect(page.getByTestId('canvas-said')).toHaveText('MCP / REST Write Surface → position 3 (was 2)')
  await expect(changes(page)).toHaveText('1 change')

  for (let i = 0; i < 6; i += 1) await page.keyboard.press('Tab')
  await expect(page.getByTestId('canvas-properties-heading')).toHaveText('create / edit artifact')
  await page.keyboard.press('ArrowDown')
  await page.keyboard.press('Alt+ArrowUp')
  await expect(page.getByTestId('canvas-said')).toContainText('→ 1 (was 2): before ‘create / edit artifact’')
  await expect(changes(page)).toHaveText('2 changes')
  await page.screenshot({ path: 'test-results/canvas-sequence-keyboard-move.png' })

  await page.keyboard.press('F2')
  await expect(page.getByTestId('canvas-in-place-name').getByRole('textbox')).toBeFocused()
  await page.keyboard.press('Escape')
  await expect(page.getByTestId('canvas-in-place-name')).toHaveCount(0)
})

test('[ says once that order is the meaning; Shift+A says why nothing closes; A opens, Delete counts (CC-K4, SQ-18, SQ-20, SQ-28)', async ({ page }) => {
  const editor = await openEditor(page)
  await arrow(editor, 1).click()
  await expect(page.getByTestId('canvas-properties-heading')).toHaveText('create / edit artifact')

  await page.keyboard.press('[')
  await expect(page.getByTestId('canvas-said')).toHaveText('Order is the meaning here: Alt+arrows move along it')
  await page.keyboard.press('Shift+A')
  await expect(page.getByTestId('canvas-said')).toHaveText('Author or AI Agent has nothing open to close')
  await expect(page.getByTestId('canvas-properties').locator('[data-field="deactivate_source"]'))
    .toContainText('Author or AI Agent has no open activation here')
  await page.keyboard.press('a')
  await expect(changes(page)).toHaveText('1 change')
  await expect(page.getByTestId('canvas-properties').locator('[data-field="activate_target"] input')).toBeChecked()
  await expect(editor.getByTestId('canvas-notice')).toHaveText(['open — closes on a message MCP / REST Write Surface sends'])
  await page.screenshot({ path: 'test-results/canvas-sequence-open-activation.png' })

  await page.keyboard.press('Delete')
  const deletion = page.getByTestId('canvas-counted-deletion')
  await expect(deletion).toContainText('The activation of MCP / REST Write Surface it opens goes')
  await page.keyboard.press('Escape')
  await expect(changes(page)).toHaveText('1 change')
})

test('consecutive messages are grouped from their menu, the guard typed in place (SQ-22, SQ-23)', async ({ page }) => {
  const editor = await openEditor(page)
  await arrow(editor, 3).click()
  await arrow(editor, 4).click({ modifiers: ['Shift'] })
  await expect(page.getByTestId('canvas-properties')).toContainText('2 selected')

  const at = await centre(arrow(editor, 4))
  await page.mouse.click(at.x, at.y, { button: 'right' })
  const menu = page.getByTestId('canvas-add-menu')
  await expect(menu.locator('.canvas-menu__heading')).toContainText('2 messages')
  await expect(menu.getByRole('menuitem', { name: 'Delete 2 messages' })).toBeVisible()
  await page.screenshot({ path: 'test-results/canvas-sequence-group-menu.png' })
  await menu.getByRole('menuitem', { name: 'Group as alt' }).click()

  const naming = page.getByTestId('canvas-in-place-name')
  await expect(naming.getByRole('textbox')).toBeFocused({ timeout: 15_000 })
  await page.keyboard.type('schema valid')
  await page.keyboard.press('Enter')
  await expect(changes(page)).toHaveText('1 change')
  await expect(editor.locator('svg')).toContainText('[schema valid]')

  const tab = await centre(editor.locator('svg text', { hasText: /^alt$/ }))
  await page.mouse.click(tab.x, tab.y, { button: 'right' })
  const fragment = page.getByTestId('canvas-add-menu')
  await expect(fragment.locator('.canvas-menu__heading')).toHaveText('alt [schema valid]')
  for (const name of ['Add operand (else) after…', 'Change operator ▸', 'Ungroup',
    'Delete fragment and its 2 messages']) await expect(fragment.getByRole('menuitem', { name })).toBeVisible()
  await page.screenshot({ path: 'test-results/canvas-sequence-fragment.png' })
  await fragment.getByRole('menuitem', { name: 'Ungroup' }).click()
  await expect(changes(page)).toHaveText('2 changes')
  await expect(editor.locator('svg')).not.toContainText('[schema valid]')
})

test('a body written by hand is not offered the canvas, and the page says why (CC-L4)', async ({ page }) => {
  // The repository holds no hand-written sequence diagram: the read is marked so on its way to the page.
  await page.route('**/api/diagrams/*/context*', async (route) => {
    const response = await route.fetch()
    const json = await response.json() as { diagram: { extra?: Record<string, unknown> } }
    json.diagram.extra = { ...json.diagram.extra, 'manual-layout': true }
    await route.fulfill({ response, json })
  })
  await page.goto(`/diagrams/${encodeURIComponent(owned.id())}`)
  await expect(page.locator('.svg-wrap svg')).toBeVisible({ timeout: 30_000 })

  await expect(page.getByTestId('canvas-withheld')).toContainText(
    'This diagram\'s body was written by hand. The canvas would replace it, so it is not offered here.')
  await expect(page.getByTestId('diagram-lay-out')).toBeVisible()
  await expect(page.getByTestId('diagram-edit')).toHaveCount(0)
  await expect(page.getByRole('link', { name: 'Edit', exact: true })).toHaveCount(0)
  await page.screenshot({ path: 'test-results/canvas-sequence-withheld.png' })
})
