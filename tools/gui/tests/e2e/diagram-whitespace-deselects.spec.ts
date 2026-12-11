/**
 * A click on empty canvas deselects (B221 b), wherever the emptiness is: the viewport beside a picture that does
 * not fill it, as well as a box drawn behind the elements.
 *
 * The picture of a small diagram is fitted to its window and leaves the window's own surface on both sides. The
 * deselecting click was heard on the picture alone, so there it did nothing, and only a click on a layer or type
 * box — which is part of the picture and selects nothing — put the selection away.
 */
import { expect, test, type Page } from '@playwright/test'
import { ownedDiagram } from './ownedDiagram'

const diagram = ownedDiagram({
  diagram_type: 'archimate-layered',
  name: 'Whitespace deselects',
  entity_ids: [
    'ACT@1712870400.Pp8Qq8.developer', 'APP@1776149382.lmO0mp.gui-authoring-tool',
    'APP@1780783991.v6AXNw.ai-agent-host', 'REQ@1796315253.A7OpqmJ.serve-several-engagements-from-one-deployment',
  ],
})
const SHOTS = process.env.B221_SHOTS

const selected = (page: Page) => page.locator('.svg-wrap .svg-selected')

/** Opens the diagram and selects its first element, by a click on the element's own top edge. */
const openAndSelect = async (page: Page) => {
  await page.goto(`/diagrams/${encodeURIComponent(diagram.id())}`)
  const element = page.locator('.svg-wrap [data-entity-id]').first()
  await expect(element).toBeVisible({ timeout: 30_000 })
  const box = (await element.boundingBox())!
  await page.mouse.click(box.x + box.width / 2, box.y + 6)
  await expect(selected(page).first()).toBeVisible()
  await expect(page.locator('.sidebar')).toBeVisible()
}

/** A point of the viewport beside the picture: inside the window, left of everything drawn. */
const besideThePicture = async (page: Page): Promise<{ x: number; y: number }> => {
  const viewport = (await page.getByTestId('diagram-canvas-host').boundingBox())!
  const picture = (await page.locator('.svg-wrap svg').boundingBox())!
  // The fixture is four elements: its picture is far narrower than the window it is fitted into.
  expect(picture.x - viewport.x).toBeGreaterThan(40)
  return { x: viewport.x + (picture.x - viewport.x) / 2, y: viewport.y + viewport.height / 2 }
}

test('a click on the viewport beside the picture deselects', async ({ page }) => {
  await openAndSelect(page)
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/1-selected.png` })

  const empty = await besideThePicture(page)
  await page.mouse.click(empty.x, empty.y)

  await expect(selected(page)).toHaveCount(0)
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/1-deselected.png` })
})

test('a drag over the same empty viewport moves the picture and keeps the selection', async ({ page }) => {
  await openAndSelect(page)
  const framing = () => page.locator('.pan-canvas').getAttribute('style')
  const before = await framing()

  const empty = await besideThePicture(page)
  await page.mouse.move(empty.x, empty.y)
  await page.mouse.down()
  await page.mouse.move(empty.x + 60, empty.y + 40, { steps: 10 })
  await page.mouse.up()

  expect(await framing()).not.toBe(before)
  await expect(selected(page).first()).toBeVisible()
})

test('a click on a control laid over the picture keeps the selection', async ({ page }) => {
  await openAndSelect(page)

  await page.getByRole('button', { name: 'View fullscreen' }).click()
  await expect(page.getByRole('button', { name: 'Exit fullscreen' })).toBeVisible()
  // In fullscreen the sidebar is inside the viewport: reading it is not a click on the background.
  await page.locator('.sidebar').click({ position: { x: 20, y: 20 } })

  await expect(selected(page).first()).toBeVisible()
  await page.getByRole('button', { name: 'Exit fullscreen' }).click()
})
