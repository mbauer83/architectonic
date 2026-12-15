/**
 * @verifies REQ@1795725227.WvUvbkX  arrange a diagram by hand
 *
 * While a press is held on the edit canvas the view does not change scale, and the shape dragged stays drawn under
 * the pointer: a box resized toward the corner of the window, or moved toward it and held there for a few seconds,
 * is drawn where the pointer holds it at the scale the press began at, and is where the pointer left it after the
 * release. The picture's extent grows to take it in once the press is released, at the same scale.
 *
 * On a diagram of its own, with one box of its own.
 */
import { expect, test, type Locator, type Page } from '@playwright/test'
import { ownedDiagram } from './ownedDiagram'

const diagram = ownedDiagram({
  diagram_type: 'archimate-layered',
  name: 'A press holds the view',
  entity_ids: [
    'PRC@1777399926.gtgYvQ.execute-staged-write-transaction', 'FNC@1777399926.DrKMhV.resolve-operation-idempotency',
    'FNC@1777399927.hbgFU3.create-staging-repository', 'FNC@1777399927.g3H3mK.apply-operations-to-staging',
    'DOB@1777399930.hExrX3.operation-record',
  ],
  authored_groupings: [{
    label: 'Staging',
    'entity-ids': ['FNC@1777399927.hbgFU3.create-staging-repository', 'FNC@1777399927.g3H3mK.apply-operations-to-staging'],
  }],
})
const SHOTS = process.env.U33_SHOTS
test.use({ viewport: { width: 1600, height: 1000 } })

const canvas = (page: Page) => page.getByTestId('layout-lab-canvas')
const host = (page: Page) => page.getByTestId('diagram-canvas-host')
const ownBox = (page: Page) => canvas(page).locator('g.lab-box').filter({ hasText: /Staging/ }).first()
const element = (page: Page, alias: string) => canvas(page).locator(`g.lab-element[data-alias="${alias}"] .lab-grip`)
const boxOf = async (shape: Locator) => (await shape.boundingBox())!

/** Pixels on screen per unit of the picture: the scale the picture is drawn at. */
const scaleOf = (page: Page) => canvas(page).evaluate((svg) => {
  const own = (svg as SVGSVGElement).viewBox.baseVal.width
  return own > 0 ? svg.getBoundingClientRect().width / own : 0
})

const edit = async (page: Page) => {
  await page.goto(`/diagrams/${encodeURIComponent(diagram.id())}`)
  await page.getByTestId('diagram-edit').click()
  await expect(ownBox(page)).toBeVisible({ timeout: 30_000 })
  // Arranged by hand before anything is measured: taking an automatic picture over is a move of its own.
  await element(page, 'DOB_hExrX3').click()
  await page.keyboard.press('ArrowRight')
  await expect(page.getByTestId('change-count')).not.toHaveText('No changes')
}

/**
 * Whether the box is drawn where it is, in the window: a point of it the pointer holds — just inside its title band
 * at the left, or just inside its bottom-right corner — is inside the canvas's window and painted by the box itself.
 * A shape beyond the picture's extent is not drawn at all.
 */
const shownInWindow = async (page: Page, held: 'header' | 'corner'): Promise<boolean> => {
  const [band, whole, window] = [
    await boxOf(ownBox(page).locator('.lab-grip')), await boxOf(ownBox(page)), await boxOf(host(page)),
  ]
  const at = held === 'header' ? { x: band.x + 10, y: band.y + band.height / 2 }
    : { x: whole.x + whole.width - 10, y: whole.y + whole.height - 10 }
  const inWindow = at.x > window.x && at.x < window.x + window.width && at.y > window.y && at.y < window.y + window.height
  return inWindow && ownBox(page).evaluate((one, point) => {
    const hit = document.elementFromPoint(point.x, point.y)
    return hit !== null && one.contains(hit)
  }, at)
}

/**
 * Hold the press for a few seconds with the pointer at *to*, moving a little as a hand does, and check at each
 * step that the scale is the one the press began at and that the box is drawn in the window.
 */
const holdAt = async (
  page: Page, to: { x: number; y: number }, held: 'header' | 'corner', scale: number, shot: string,
) => {
  for (let step = 0; step < 12; step += 1) {
    await page.mouse.move(to.x + (step % 2 === 0 ? 4 : -4), to.y + (step % 3) * 3, { steps: 2 })
    await page.waitForTimeout(250)
    expect(await scaleOf(page), `the scale at step ${step}`).toBeCloseTo(scale, 3)
    expect(await shownInWindow(page, held), `the box drawn in the window at step ${step}`).toBe(true)
    if (step === 6 && SHOTS) await page.screenshot({ path: `${SHOTS}/${shot}-during.png` })
  }
}

test('a box resized toward the corner of the window keeps the scale while the press is held', async ({ page }) => {
  await edit(page)
  await ownBox(page).locator('.lab-grip').click()
  const handle = canvas(page).locator('.lab-handles__handle--se')
  const scale = await scaleOf(page)
  const at = await boxOf(handle)
  const window = await boxOf(host(page))
  await page.mouse.move(at.x + at.width / 2, at.y + at.height / 2)
  await page.mouse.down()
  const to = { x: window.x + window.width - 60, y: window.y + window.height - 60 }
  await page.mouse.move(to.x, to.y, { steps: 20 })
  await holdAt(page, to, 'corner', scale, 'item4-resize')
  await page.mouse.up()
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/item4-resize-after.png` })

  expect(await scaleOf(page)).toBeCloseTo(scale, 3)
  expect(await shownInWindow(page, 'corner')).toBe(true)
  // Its corner is where the pointer left it.
  await expect.poll(async () => {
    const box = await boxOf(ownBox(page))
    return Math.max(Math.abs(box.x + box.width - to.x), Math.abs(box.y + box.height - to.y))
  }).toBeLessThan(16)
})

test('a box moved toward the side of the window and held there stays under the pointer', async ({ page }) => {
  await edit(page)
  const header = ownBox(page).locator('.lab-grip')
  const scale = await scaleOf(page)
  const at = await boxOf(header)
  const window = await boxOf(host(page))
  const grabbed = { x: at.x + 20, y: at.y + at.height / 2 }
  await page.mouse.move(grabbed.x, grabbed.y)
  await page.mouse.down()
  const to = { x: window.x + window.width - 60, y: window.y + window.height - 60 }
  await page.mouse.move(to.x, to.y, { steps: 20 })
  await holdAt(page, to, 'header', scale, 'item4-move')
  await page.mouse.up()
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/item4-move-after.png` })

  expect(await scaleOf(page)).toBeCloseTo(scale, 3)
  expect(await shownInWindow(page, 'header')).toBe(true)
  // The header is where the pointer left it: grabbed 20 pixels in from its left.
  await expect.poll(async () => Math.abs((await boxOf(header)).x + 20 - to.x)).toBeLessThan(16)
})
