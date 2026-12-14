/**
 * @verifies REQ@1795725227.WvUvbkX  arrange a diagram by hand
 *
 * Check layout outlines a shape that breaks a rule, and the outline says what is wrong and what to do: on hover
 * over the outline itself, beside the shape once it is selected, and announced when the keyboard reaches it. The
 * outlines were drawn red with nothing to say, the words only on a one-pixel dashed stroke few pointers find.
 *
 * On a diagram of its own: two connected elements stated one over the other, which no route can join.
 */
import { expect, test, type Page } from '@playwright/test'
import { ownedDiagram } from './ownedDiagram'

const diagram = ownedDiagram({
  diagram_type: 'archimate-layered',
  name: 'Check layout says why',
  entity_ids: ['FNC@1777399927.g3H3mK.apply-operations-to-staging', 'FNC@1777399927.6PI0kV.verify-staged-repository'],
  connection_ids: ['FNC@1777399927.g3H3mK---FNC@1777399927.6PI0kV@@archimate-triggering'],
  layout: { elements: { 'FNC@1777399927.g3H3mK': { x: 120, y: 100 }, 'FNC@1777399927.6PI0kV': { x: 150, y: 115 } } },
})
const SHOTS = process.env.U25_SHOTS
const FINDING = /joins two elements drawn over each other\. Move one of the two elements off the other\./

const canvas = (page: Page) => page.getByTestId('layout-lab-canvas')

const checking = async (page: Page) => {
  await page.goto(`/diagrams/${encodeURIComponent(diagram.id())}`)
  await page.getByTestId('diagram-edit').click()
  await expect(canvas(page).locator('g.lab-element').first()).toBeVisible({ timeout: 30_000 })
  await page.getByTestId('edit-check-layout').click()
  await expect(canvas(page).locator('.lab-breach-mark[data-rule="ends-overlap"]').first()).toBeAttached()
}

test('an outline says what is wrong and what to do where the pointer rests on it', async ({ page }) => {
  await checking(page)
  const frame = (await canvas(page).locator('.lab-breach-frame').first().boundingBox())!
  // Three pixels off the dashes, outside the shape: on the outline, as a pointer finds it.
  const said = await page.evaluate(([x, y]) => {
    const mark = document.elementFromPoint(x, y)?.closest('.lab-breach-mark')
    return mark?.querySelector('title')?.textContent ?? null
  }, [frame.x + frame.width / 2, frame.y - 3])
  expect(said).toMatch(FINDING)
})

test('a selected outlined shape has its findings beside it', async ({ page }) => {
  await checking(page)
  await canvas(page).locator('g.lab-element[data-alias="FNC_g3H3mK"] .lab-grip').click({ position: { x: 8, y: 8 } })
  const note = canvas(page).locator('[data-testid="layout-findings"][data-alias="FNC_g3H3mK"]')
  await expect(note).toBeVisible()
  await expect(note).toHaveAttribute('aria-label', FINDING)
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/3-findings-beside-a-selected-shape.png` })
})

test('the keyboard reaches an outlined shape and is told its findings', async ({ page }) => {
  await checking(page)
  await page.locator('.content-canvas').focus()
  await page.keyboard.press('Enter')
  await expect(page.getByTestId('selection-announcement')).toContainText(FINDING)
  await expect(canvas(page).locator('[data-testid="layout-findings"]')).toHaveCount(1)
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/3-findings-reached-by-the-keyboard.png` })
})

// Owner walk 3, item 10: on a large diagram, seen whole, an outline round a shape or a band along a short stretch
// was a few pixels across and could not be found without zooming deep. Every mark is now drawn at least as large
// on screen as a pointer's target, whatever the zoom.
test('every mark stays large enough to find on screen, however far the picture is zoomed out', async ({ page }) => {
  await checking(page)
  for (let step = 0; step < 12; step += 1) await page.getByTestId('zoom-out').click()
  const marks = canvas(page).locator('.lab-breach-mark')
  expect(await marks.count()).toBeGreaterThan(0)
  const small = await marks.evaluateAll((all) => all.flatMap((mark) => {
    const box = mark.getBoundingClientRect()
    return box.width < 23.5 || box.height < 23.5 ? [`${mark.getAttribute('data-rule')}: ${box.width.toFixed(1)}x${box.height.toFixed(1)}`] : []
  }))
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/item4-marks-zoomed-out.png` })
  expect(small).toEqual([])
})
