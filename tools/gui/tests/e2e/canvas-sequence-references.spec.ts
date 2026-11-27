/**
 * @verifies REQ@1795678685.0iGUiHR  edit a diagram on its canvas
 *
 * Canvas stage 4b, sequence references (ACCEPTANCE-0.13.0-canvas SQ-26, SQ-ref1 – SQ-ref4, owner OD-ref):
 * "Reference over…" checks the pointer's lifeline and its neighbours and finds the diagram it refers to by typing;
 * the reference drawn is selected with a click, its panel reads Refers to, Covers, After, and it opens only on
 * Open ↗ or Alt+Enter — asking first while anything is unsaved, never discarding without the word Discard — and
 * Back comes back to edit mode where nothing was left unsaved.
 *
 * In view mode (SQ-ref1) the reference's name is a link — a click opens it, `Ctrl`/`Cmd`-click a new tab, its tooltip
 * says so — and Back restores the selection and the zoom.
 *
 * The repository holds one sequence diagram, so the list of stored sequence diagrams is given a second on its way
 * to the page. Only the view-mode test saves, since view mode draws what is stored, and it deletes the reference
 * and saves again before it ends.
 */
import { expect, test, type Locator, type Page } from '@playwright/test'

const sequence = 'SEQ@1781338373.XPtsGv.from-a-write-to-a-consistent-broadcast-state'
const other = { artifact_id: 'SEQ@1781338374.Stage0.stage-and-commit-a-change', name: 'Stage and Commit a Change' }

const openEditor = async (page: Page): Promise<Locator> => {
  await page.route('**/api/diagrams?*', async (route) => {
    const response = await route.fetch()
    const json = await response.json() as { total: number; items: Record<string, unknown>[] }
    const like = json.items[0] ?? {}
    await route.fulfill({ response, json: { ...json, total: json.total + 1,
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

/** Whether a page address shows the diagram `id`, however the id is escaped and whatever query follows. */
const showing = (id: string) => (url: URL) => decodeURIComponent(url.pathname) === `/diagrams/${id}`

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

test('in view mode a reference’s name is a link; Back restores the selection and the zoom (SQ-ref1, SQ-ref4)', async ({ page, context }) => {
  const editor = await openEditor(page)
  await addReference(page, editor)
  await editor.getByRole('button', { name: 'Save', exact: true }).click()
  await expect(page.getByTestId('structure-canvas-editor')).toHaveCount(0, { timeout: 30_000 })

  const link = page.locator('.svg-wrap svg a[data-diagram-link]')
  await expect(link).toHaveAttribute('href', `/diagrams/${encodeURIComponent(other.artifact_id)}`)
  await expect(link.locator('title'))
    .toHaveText('Open Stage and Commit a Change · Ctrl/Cmd-click or middle click: new tab')
  const verifier = page.locator('.svg-wrap g.participant-head[data-qualified-name="verifier"]').first()
  await verifier.click()
  await expect(verifier).toHaveClass(/svg-selected/)
  await page.getByTestId('zoom-in').click()
  const zoom = await page.getByTestId('zoom-percent').textContent()
  await link.hover()
  await page.screenshot({ path: 'test-results/canvas-sequence-reference-view.png' })

  const [opened] = await Promise.all([context.waitForEvent('page'), link.click({ modifiers: ['ControlOrMeta'] })])
  await expect(opened).toHaveURL(showing(other.artifact_id))
  await opened.close()
  await expect(page).toHaveURL(showing(sequence))

  await link.click()
  await expect(page).toHaveURL(showing(other.artifact_id))
  await page.goBack()
  await expect(page.locator('.svg-wrap g.participant-head[data-qualified-name="verifier"]').first())
    .toHaveClass(/svg-selected/, { timeout: 30_000 })
  await expect(page.getByTestId('zoom-percent')).toHaveText(zoom ?? '')

  // Leave the diagram as it was: the reference goes again.
  await page.getByTestId('diagram-edit').click()
  const again = page.getByTestId('structure-canvas-editor')
  await expect(again).toHaveAttribute('data-ready', 'true', { timeout: 30_000 })
  const tab = await centre(again.locator('svg text', { hasText: /^ref$/ }))
  await page.mouse.click(tab.x, tab.y)
  await page.keyboard.press('Delete')
  await again.getByRole('button', { name: 'Save', exact: true }).click()
  await expect(page.getByTestId('structure-canvas-editor')).toHaveCount(0, { timeout: 30_000 })
  await expect(page.locator('.svg-wrap svg a[data-diagram-link]')).toHaveCount(0)
})
