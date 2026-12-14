/**
 * @verifies REQ@1795725227.WvUvbkX  arrange a diagram by hand
 *
 * Check layout bands the stretch of a line that breaks a rule, and the line says what is wrong and what to do: below
 * the band while the pointer rests on the line, and while the line is selected, when it is also announced. The band
 * was drawn and said nothing.
 *
 * On a diagram of its own: a line whose stated bends run it through a third element.
 */
import { expect, test, type Page } from '@playwright/test'
import { ownedDiagram } from './ownedDiagram'

const LINE = 'FNC@1777399927.g3H3mK---FNC@1777399927.6PI0kV@@archimate-triggering'
const diagram = ownedDiagram({
  diagram_type: 'archimate-layered',
  name: 'Check layout line says why',
  entity_ids: [
    'FNC@1777399927.g3H3mK.apply-operations-to-staging', 'FNC@1777399927.6PI0kV.verify-staged-repository',
    'FNC@1777399928.tRAV0x.commit-staged-repository',
  ],
  connection_ids: [LINE],
  layout: {
    elements: {
      'FNC@1777399927.g3H3mK': { x: 100, y: 100 }, 'FNC@1777399927.6PI0kV': { x: 600, y: 100 },
      'FNC@1777399928.tRAV0x': { x: 330, y: 270 },
    },
    relations: {
      [LINE]: { from: { side: 'bottom', at: 0.5 }, to: { side: 'bottom', at: 0.5 }, via: [[160, 300], [660, 300]] },
    },
  },
})
const SHOTS = process.env.E2E_SHOTS
const FINDING = /crosses|runs through|through/i

const canvas = (page: Page) => page.getByTestId('layout-lab-canvas')

const checking = async (page: Page) => {
  await page.goto(`/diagrams/${encodeURIComponent(diagram.id())}`)
  await page.getByTestId('diagram-edit').click()
  await expect(canvas(page).locator('g.lab-element').first()).toBeVisible({ timeout: 30_000 })
  await page.getByTestId('edit-check-layout').click()
  const band = canvas(page).locator('.lab-breach-mark[data-rule="crosses-an-element"] .lab-breach-band').first()
  await expect(band).toBeAttached()
  await band.scrollIntoViewIfNeeded()
  // On the band's longest stretch, at its middle, on screen: a point on the line it marks.
  return band.evaluate((polyline) => {
    const points = (polyline.getAttribute('points') ?? '').split(' ').filter(Boolean).map((pair) => pair.split(',').map(Number))
    const [a, b] = points.slice(1).map((end, index) => [points[index], end] as const)
      .reduce((best, one) => (Math.hypot(one[1][0] - one[0][0], one[1][1] - one[0][1])
        > Math.hypot(best[1][0] - best[0][0], best[1][1] - best[0][1]) ? one : best))
    const ctm = ((polyline as SVGPolylineElement).ownerSVGElement as SVGSVGElement).getScreenCTM()!
    const at = new DOMPoint((a[0] + b[0]) / 2, (a[1] + b[1]) / 2).matrixTransform(ctm)
    return { x: at.x, y: at.y }
  })
}

const note = (page: Page) => canvas(page).locator('[data-testid="layout-findings"][data-line]')

test('a banded line says what it breaks while the pointer rests on it', async ({ page }) => {
  const at = await checking(page)
  await expect(note(page)).toHaveCount(0)
  await page.mouse.move(at.x, at.y)
  await expect(note(page)).toBeVisible()
  await expect(note(page)).toHaveAttribute('aria-label', FINDING)
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/line-findings-on-hover.png` })
  await page.mouse.move(at.x, at.y + 200)
  await expect(note(page)).toHaveCount(0)
})

test('a selected banded line keeps its findings beside it and announces them', async ({ page }) => {
  const at = await checking(page)
  await page.mouse.click(at.x, at.y)
  await expect(canvas(page).locator('.lab-line-handles')).toBeVisible()
  await page.mouse.move(at.x, at.y + 200)
  await expect(note(page)).toBeVisible()
  await expect(page.getByTestId('selection-announcement')).toContainText(FINDING)
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/line-findings-when-selected.png` })
})
