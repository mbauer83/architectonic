/**
 * @verifies REQ@1795678685.0iGUiHR  edit a diagram on its canvas
 *
 * The structure canvas's two panels at 1440 px (ACCEPTANCE-0.13.0-canvas CC-L5, CC-L8; coordinator decision on part
 * 2's question 2): with the Shapes and Properties panels both open, or the Properties panel folded, the picture fits
 * beside them without scrolling sideways; the Properties panel folds and stays folded in this browser.
 *
 * Nothing here saves.
 */
import { expect, test, type Locator, type Page } from '@playwright/test'

const sequence = 'SEQ@1781338373.XPtsGv.from-a-write-to-a-consistent-broadcast-state'

test.use({ viewport: { width: 1440, height: 900 } })

const openEditor = async (page: Page): Promise<Locator> => {
  await page.goto(`/diagrams/${encodeURIComponent(sequence)}`)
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
