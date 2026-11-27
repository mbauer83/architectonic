/**
 * @verifies REQ@1795678685.0iGUiHR  edit a diagram on its canvas
 *
 * Canvas stage 4b, sequence references (ACCEPTANCE-0.13.0-canvas SQ-26, SQ-ref2, SQ-ref3, SQ-ref4, owner OD-ref):
 * "Reference over…" checks the pointer's lifeline and its neighbours and finds the diagram it refers to by typing;
 * the reference drawn is selected with a click, its panel reads Refers to, Covers, After, and it opens only on
 * Open ↗ or Alt+Enter — asking first while anything is unsaved, never discarding without the word Discard — and
 * Back comes back to edit mode where nothing was left unsaved.
 *
 * The repository holds one sequence diagram, so the list of stored sequence diagrams is given a second on its way
 * to the page. Nothing here saves.
 */
import { expect, test, type Locator, type Page } from '@playwright/test'

const sequence = 'SEQ@1781338373.XPtsGv.from-a-write-to-a-consistent-broadcast-state'
const other = { artifact_id: 'SEQ@1781338374.Stage0.stage-and-commit-a-change', name: 'Stage and Commit a Change' }

const openEditor = async (page: Page): Promise<Locator> => {
  await page.route('**/api/diagrams?*', async (route) => {
    const response = await route.fetch()
    const json = await response.json() as { total: number; items: Record<string, unknown>[] }
    const like = json.items[0] ?? {}
    await route.fulfill({ response, json: { total: json.total + 1,
      items: [...json.items, { ...like, ...other, path: `${String(like['path'] ?? '')}-other` }] } })
  })
  await page.goto(`/diagrams/${encodeURIComponent(sequence)}`)
  await expect(page.locator('.svg-wrap svg')).toBeVisible({ timeout: 30_000 })
  await page.getByTestId('diagram-edit').click()
  const editor = page.getByTestId('structure-canvas-editor')
  await expect(editor).toHaveAttribute('data-ready', 'true', { timeout: 30_000 })
  return editor
}
const centre = async (element: Locator) => {
  const box = await element.boundingBox()
  if (!box) throw new Error('not drawn')
  return { x: box.x + box.width / 2, y: box.y + box.height / 2 }
}

const addReference = async (page: Page, editor: Locator) => {
  const stem = await centre(editor.locator('g.participant-lifeline[data-qualified-name="verifier"] line').first())
  await page.mouse.click(stem.x, stem.y, { button: 'right' })
  await page.getByRole('menuitem', { name: 'Reference over…' }).click()
  const form = page.getByTestId('canvas-diagram-link')
  await expect(form.getByRole('checkbox', { name: 'Model Verifier' })).toBeChecked()
  await expect(form.getByRole('checkbox', { name: 'Write Request Queue' })).toBeChecked()
  await expect(form.getByRole('checkbox', { name: 'Author or AI Agent' })).not.toBeChecked()
  await page.keyboard.type('Stage')
  await expect(form.getByTestId('diagram-link-match')).toHaveText(['Stage and Commit a Change'])
  await page.screenshot({ path: 'test-results/canvas-sequence-reference-form.png' })
  await page.keyboard.press('Enter')
  await page.keyboard.press('Enter')
  await expect(page.getByTestId('structure-changes')).toHaveText('1 change')
  await expect(editor.locator('svg')).toContainText('Stage and Commit a Change')
}

test('a reference is made over the pointer’s lifelines and selected to read and open (SQ-26, SQ-ref2)', async ({ page }) => {
  const editor = await openEditor(page)
  await addReference(page, editor)

  const tab = await centre(editor.locator('svg text', { hasText: /^ref$/ }))
  await page.mouse.click(tab.x, tab.y)
  const panel = page.getByTestId('canvas-properties')
  await expect(page.getByTestId('canvas-properties-heading')).toHaveText('Stage and Commit a Change')
  await expect(panel.locator('[data-field="refers_to"]')).toContainText('Stage and Commit a Change')
  await expect(panel.locator('[data-field="lifeline_ids"]')).toContainText('(3)')
  await expect(page.getByTestId('canvas-open-link')).toBeVisible()
  await page.screenshot({ path: 'test-results/canvas-sequence-reference-selected.png' })
})

test('opening a reference with unsaved changes asks, and discards only on Discard; Back returns to edit mode (SQ-ref3, SQ-ref4)', async ({ page }) => {
  const editor = await openEditor(page)
  await addReference(page, editor)
  const tab = await centre(editor.locator('svg text', { hasText: /^ref$/ }))
  await page.mouse.click(tab.x, tab.y)

  await page.getByTestId('canvas-open-link').click()
  const question = page.getByTestId('open-choice')
  await expect(question).toContainText('Open “Stage and Commit a Change”?')
  await expect(question.getByTestId('open-in-new-tab')).toBeFocused()
  await expect(question.getByRole('button')).toHaveText(['Open in a new tab', 'Save and open', 'Discard and open',
    /Cancel/])
  await page.screenshot({ path: 'test-results/canvas-sequence-reference-ask.png' })
  await question.getByTestId('open-cancel').click()
  await expect(question).toHaveCount(0)
  await expect(page.getByTestId('structure-changes')).toHaveText('1 change')

  await page.mouse.click(tab.x, tab.y)
  await page.keyboard.press('Alt+Enter')
  await page.getByTestId('discard-and-open').click()
  await expect(page).toHaveURL(new RegExp(encodeURIComponent(other.artifact_id)))

  await page.goBack()
  await expect(page.getByTestId('structure-canvas-editor')).toHaveAttribute('data-ready', 'true', { timeout: 30_000 })
  await expect(page.getByTestId('structure-changes')).toHaveText('No changes')
})
