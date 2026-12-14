/**
 * @verifies REQ@1795678685.0iGUiHR  edit a diagram on its canvas
 *
 * A diagram's page is a work area: it takes the window's whole width, the sidebar keeps its own width, and the
 * canvas takes the rest — in view mode and in edit mode, on the arranging canvas and on a structure canvas. The page
 * was held to the reading column's 1200 pixels, leaving a wide window's sides empty beside a cramped canvas.
 */
import { expect, test, type Page } from '@playwright/test'
import { ownedDiagram } from './ownedDiagram'
import { writeToBroadcast } from './fixtures/sequenceWriteToBroadcast'

const SHOTS = process.env.E2E_SHOTS
const archimate = ownedDiagram({
  diagram_type: 'archimate-layered',
  name: 'Diagram page is a work area',
  entity_ids: ['FNC@1777399927.g3H3mK.apply-operations-to-staging', 'FNC@1777399927.6PI0kV.verify-staged-repository'],
})
const sequence = ownedDiagram(writeToBroadcast)

/** The page's own margin on either side of the work area, and the splitter between canvas and sidebar. */
const MARGIN = 24
const SPLITTER = 12
const SLACK = 2

const box = async (page: Page, testId: string) => (await page.getByTestId(testId).first().boundingBox())!

for (const width of [1440, 1920]) {
  test.describe(`at ${width} wide`, () => {
    test.use({ viewport: { width, height: 1000 } })

    test('the arranging canvas reaches the window\'s edge less the sidebar, viewed and edited', async ({ page }) => {
      await page.goto(`/diagrams/${encodeURIComponent(archimate.id())}`)
      await expect(page.locator('.svg-wrap svg').first()).toBeVisible({ timeout: 30_000 })
      for (const mode of ['view', 'edit'] as const) {
        if (mode === 'edit') {
          await page.getByTestId('diagram-edit').click()
          await expect(page.getByTestId('layout-lab-canvas').locator('g.lab-element').first()).toBeVisible({ timeout: 30_000 })
        }
        const canvas = await box(page, 'diagram-canvas-host')
        const grid = (await page.locator('.main-grid').first().boundingBox())!
        expect(canvas.x).toBeLessThanOrEqual(MARGIN + SLACK)
        expect(grid.x + grid.width).toBeGreaterThanOrEqual(width - MARGIN - SLACK)
        const splitter = page.getByTestId('splitter')
        if (await splitter.count()) {
          // The canvas runs to the splitter; the sidebar beyond it keeps its own width, to the page's margin.
          const between = (await splitter.boundingBox())!
          expect(canvas.x + canvas.width).toBeGreaterThanOrEqual(between.x - SLACK)
          expect(grid.x + grid.width - (between.x + SPLITTER)).toBeLessThan(width / 3)
        } else {
          expect(canvas.x + canvas.width).toBeGreaterThanOrEqual(width - MARGIN - SLACK)
        }
        if (SHOTS) await page.screenshot({ path: `${SHOTS}/archimate-${mode}-${width}.png` })
      }
    })

    test('a structure canvas takes the window\'s width in edit mode', async ({ page }) => {
      await page.goto(`/diagrams/${encodeURIComponent(sequence.id())}`)
      await expect(page.locator('.svg-wrap svg').first()).toBeVisible({ timeout: 30_000 })
      await page.getByTestId('diagram-edit').click()
      const editor = page.getByTestId('structure-canvas-editor')
      await expect(editor).toHaveAttribute('data-ready', 'true', { timeout: 30_000 })
      const area = (await editor.boundingBox())!
      expect(area.x).toBeLessThanOrEqual(MARGIN + SLACK)
      expect(area.x + area.width).toBeGreaterThanOrEqual(width - MARGIN - SLACK)
      if (SHOTS) await page.screenshot({ path: `${SHOTS}/sequence-edit-${width}.png` })
    })
  })
}
