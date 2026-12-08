/**
 * @verifies REQ@1795678685.0iGUiHR  edit a diagram on its canvas
 *
 * The structure canvas's two panels at 1440 px (ACCEPTANCE-0.13.0-canvas CC-L5, CC-L8; coordinator decision on part
 * 2's question 2): with the Shapes and Properties panels both open, or the Properties panel folded, the picture fits
 * beside them without scrolling sideways; the Properties panel folds and stays folded in this browser. Fit stays the
 * default, and the view mode's zoom cluster enlarges the picture in edit mode too (coordinator decision on part 3's
 * question 1), where a click still selects what is under it.
 *
 * Nothing here saves.
 */
import { expect, test, type Locator, type Page } from '@playwright/test'
import { writeToBroadcast } from './fixtures/sequenceWriteToBroadcast'
import { ownedDiagram } from './ownedDiagram'

// A copy the spec owns, so enriching the self-model's diagram cannot move what the tests click.
const owned = ownedDiagram(writeToBroadcast)

test.use({ viewport: { width: 1440, height: 900 } })

const openEditor = async (page: Page): Promise<Locator> => {
  await page.goto(`/diagrams/${encodeURIComponent(owned.id())}`)
  await expect(page.locator('.svg-wrap svg')).toBeVisible({ timeout: 30_000 })
  await page.getByTestId('diagram-edit').click()
  const editor = page.getByTestId('structure-canvas-editor')
  await expect(editor).toHaveAttribute('data-ready', 'true', { timeout: 30_000 })
  await expect(editor.locator('.svg-wrap svg')).toBeVisible()
  return editor
}
/** How far the picture would scroll sideways, and how far the page would. */
const sideways = async (page: Page, editor: Locator) => ({
  picture: await editor.getByTestId('structure-canvas-picture')
    .evaluate((element) => element.scrollWidth - element.clientWidth),
  page: await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth),
})

test('the picture fits beside both panels at 1440 px, and the Properties panel folds and stays folded', async ({ page }) => {
  const editor = await openEditor(page)
  await page.getByTestId('shapes-toggle').click()
  await expect(page.getByTestId('canvas-properties')).toBeVisible()
  expect(await sideways(page, editor)).toEqual({ picture: 0, page: 0 })
  await page.screenshot({ path: 'test-results/canvas-panels-both-open.png' })

  await page.getByTestId('canvas-properties-fold').click()
  await expect(page.getByTestId('canvas-properties')).toHaveCount(0)
  await expect(page.getByTestId('canvas-properties-open')).toBeVisible()
  expect(await sideways(page, editor)).toEqual({ picture: 0, page: 0 })
  await page.screenshot({ path: 'test-results/canvas-panels-properties-folded.png' })

  const again = await openEditor(page)
  await expect(page.getByTestId('canvas-properties-open')).toBeVisible()
  await page.getByTestId('canvas-properties-open').click()
  await expect(page.getByTestId('canvas-properties')).toBeVisible()
  expect(await sideways(page, again)).toEqual({ picture: 0, page: 0 })
})

test('with both panels open at 1440 px the view mode’s zoom enlarges the picture in edit mode, and ⊙ fits it again', async ({ page }) => {
  const editor = await openEditor(page)
  await page.getByTestId('shapes-toggle').click()
  await expect(page.getByTestId('canvas-properties')).toBeVisible()
  const cluster = editor.getByTestId('zoom-cluster')
  await expect(cluster).toBeVisible()
  const percent = async () => Number((await cluster.getByTestId('zoom-percent').textContent())?.replace('%', ''))
  const width = async () => (await editor.locator('.svg-wrap svg').boundingBox())?.width ?? 0
  // The Shapes panel narrows the window as it opens: the fit is read once the picture fills the narrowed width.
  const room = () => editor.getByTestId('structure-canvas-picture').evaluate((element) => element.clientWidth - 16)
  await expect.poll(async () => Math.abs((await width()) - (await room()))).toBeLessThan(2)
  const fitted = await percent()
  const fittedWidth = await width()
  expect(fitted).toBeLessThan(100)

  await cluster.getByTestId('zoom-in').click()
  await cluster.getByTestId('zoom-in').click()
  await expect.poll(percent).toBeGreaterThan(fitted)
  await expect.poll(width).toBeGreaterThan(fittedWidth * 1.4)
  expect((await sideways(page, editor)).page).toBe(0)
  const head = editor.locator('g.participant-head[data-qualified-name="verifier"]').first()
  await head.scrollIntoViewIfNeeded()
  await head.click()
  await expect(page.getByTestId('canvas-properties-heading')).toHaveText('Model Verifier')
  // The outline is placed on the picture as zoomed: it is around the head, not where the head was before.
  const outline = await editor.getByTestId('canvas-selected').first().boundingBox()
  const drawn = await head.boundingBox()
  expect(outline && drawn && outline.x <= drawn.x + drawn.width / 2 && outline.x + outline.width >= drawn.x
    + drawn.width / 2 && outline.y <= drawn.y + drawn.height / 2).toBe(true)
  await page.screenshot({ path: 'test-results/canvas-zoomed-in-edit-mode.png' })

  await cluster.getByTestId('zoom-fit').click()
  await expect.poll(percent).toBe(fitted)
  expect(await sideways(page, editor)).toEqual({ picture: 0, page: 0 })
})
