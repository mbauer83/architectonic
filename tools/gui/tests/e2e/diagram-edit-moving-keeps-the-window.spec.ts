/**
 * Moving a shape or a line on the edit canvas leaves the window alone (B223 #63, #64): the zoom stays what it
 * reads, nothing else changes size or place on screen, and a box goes on being moved by its header.
 *
 * The canvas grows the picture's own extent to take in whatever is moved beyond its edge. The window kept the
 * picture's size in pixels over the larger extent, so each such move drew the whole picture smaller while the
 * zoom read the same; and the overview — shown once the window's reckoning said the picture no longer fitted —
 * appeared over the corner of a picture that was all in view, where a press meant for a box header moved the
 * window instead, far and fast.
 *
 * On a diagram of its own, with one box of its own.
 */
import { expect, test, type Locator, type Page } from '@playwright/test'
import { ownedDiagram } from './ownedDiagram'

const STAYS = 'FNC_DrKMhV'
const MOVED = 'DOB_hhYsiw'
const diagram = ownedDiagram({
  diagram_type: 'archimate-layered',
  name: 'Moving keeps the window',
  entity_ids: [
    'PRC@1777399926.gtgYvQ.execute-staged-write-transaction', 'FNC@1777399926.DrKMhV.resolve-operation-idempotency',
    'FNC@1777399927.hbgFU3.create-staging-repository', 'FNC@1777399927.g3H3mK.apply-operations-to-staging',
    'FNC@1777399927.6PI0kV.verify-staged-repository', 'FNC@1777399928.tRAV0x.commit-staged-repository',
    'EVT@1777399929.BKj6NZ.staged-repository-committed', 'DOB@1777399929.hhYsiw.staged-repository',
  ],
  connection_ids: [
    'FNC@1777399926.DrKMhV---FNC@1777399927.hbgFU3@@archimate-triggering',
    'FNC@1777399927.hbgFU3---FNC@1777399927.g3H3mK@@archimate-triggering',
  ],
  authored_groupings: [{
    label: 'Review',
    'entity-ids': ['FNC@1777399927.6PI0kV.verify-staged-repository', 'FNC@1777399928.tRAV0x.commit-staged-repository'],
  }],
})
const SHOTS = process.env.B221_SHOTS

const canvas = (page: Page) => page.getByTestId('layout-lab-canvas')
const grip = (page: Page, alias: string) => canvas(page).locator(`g.lab-element[data-alias="${alias}"] .lab-grip`)
const ownBoxGrip = (page: Page) => canvas(page).locator('g.lab-box:not([data-alias^="DOM_"]) > .lab-grip').first()
const boxOf = async (shape: Locator) => (await shape.boundingBox())!
/** Whether *shape* is, on screen, the size and at the place *was* says: what a window left alone shows. */
const expectStill = async (shape: Locator, was: { x: number; y: number; width: number }, when: string) => {
  const now = await boxOf(shape)
  expect(now.width, when).toBeCloseTo(was.width, 0)
  expect(Math.abs(now.x - was.x), when).toBeLessThan(1.5)
  expect(Math.abs(now.y - was.y), when).toBeLessThan(1.5)
}

const edit = async (page: Page) => {
  await page.goto(`/diagrams/${encodeURIComponent(diagram.id())}`)
  await page.getByTestId('diagram-edit').click()
  await expect(canvas(page).locator('g.lab-element').first()).toBeVisible({ timeout: 30_000 })
  // Arranged by hand before anything is measured: taking an automatic picture over puts its shapes on the
  // grid, which is a move of its own, and a line is shaped only on a picture that is.
  await grip(page, MOVED).click()
  await page.keyboard.press('ArrowRight')
  await expect(page.getByTestId('change-count')).not.toHaveText('No changes')
}

/** Press *from*'s middle and drag by (dx, dy), in steps a hand would make; released by the caller. */
const dragBy = async (page: Page, from: Locator, dx: number, dy: number) => {
  const at = await boxOf(from)
  const [x, y] = [at.x + at.width / 2, at.y + at.height / 2]
  await page.mouse.move(x, y)
  await page.mouse.down()
  await page.mouse.move(x + dx, y + dy, { steps: 12 })
}

test('an element moved beyond the picture leaves everything else the size and place it was', async ({ page }) => {
  await edit(page)
  const [still, moved] = [await boxOf(grip(page, STAYS)), await boxOf(grip(page, MOVED))]
  const zoom = await page.getByTestId('zoom-percent').innerText()

  await dragBy(page, grip(page, MOVED), 180, 40)
  await page.mouse.up()
  // The canvas takes the drop in a frame of its own: the picture's extent grows after the release.
  await expect.poll(async () => (await boxOf(grip(page, MOVED))).x).toBeGreaterThan(moved.x + 150)
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/3-element-moved.png` })

  expect((await boxOf(grip(page, MOVED))).width).toBeCloseTo(moved.width, 0)
  await expectStill(grip(page, STAYS), still, 'after the drop')
  await expect(page.getByTestId('zoom-percent')).toHaveText(zoom)
})

test('after such a move a box is still moved by its header, and the window stays', async ({ page }) => {
  await edit(page)
  const moved = await boxOf(grip(page, MOVED))
  await dragBy(page, grip(page, MOVED), 180, 40)
  await page.mouse.up()
  await expect.poll(async () => (await boxOf(grip(page, MOVED))).x).toBeGreaterThan(moved.x + 150)
  // The whole picture is in the window: there is nothing for an overview to reach, and none is laid over it.
  await expect(page.locator('.diagram-overview')).toBeHidden()

  const header = ownBoxGrip(page)
  const [before, still] = [await boxOf(header), await boxOf(grip(page, STAYS))]
  const zoom = await page.getByTestId('zoom-percent').innerText()
  await dragBy(page, header, -90, -40)
  const during = await boxOf(header)
  await expectStill(grip(page, STAYS), still, 'while the box is dragged')
  // The header follows the pointer, to within the grid a drop lands on.
  expect(Math.abs(during.x - (before.x - 90))).toBeLessThan(12)
  expect(Math.abs(during.y - (before.y - 40))).toBeLessThan(12)
  await page.mouse.up()
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/3-box-moved.png` })

  await expectStill(grip(page, STAYS), still, 'after the box is dropped')
  await expect(page.getByTestId('zoom-percent')).toHaveText(zoom)
  expect(Math.abs((await boxOf(header)).x - (before.x - 90))).toBeLessThan(12)
})

test('a line dragged beyond the picture does not change the size of anything while it is dragged', async ({ page }) => {
  await edit(page)
  const still = await boxOf(grip(page, STAYS))
  const line = canvas(page).locator('g.lab-line .lab-line-hit').first()
  const at = await boxOf(line)

  await page.mouse.move(at.x + at.width / 2, at.y + at.height / 2)
  await page.mouse.down()
  for (const reach of [120, 260, 400]) {
    await page.mouse.move(at.x + at.width / 2 - reach, at.y + at.height / 2, { steps: 6 })
    await expectStill(grip(page, STAYS), still, `with the line ${reach} px out`)
  }
  await page.mouse.up()
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/3-line-moved.png` })
  await expectStill(grip(page, STAYS), still, 'after the line is dropped')
})

test('a box is moved by its header however thin the zoom draws it', async ({ page }) => {
  await edit(page)
  const header = ownBoxGrip(page)
  const host = (await page.getByTestId('diagram-canvas-host').boundingBox())!
  await page.mouse.move(host.x + host.width / 2, host.y + 200)
  // Out until the header is thinner than twice the band along an element's edge that draws a relation.
  await expect.poll(async () => {
    await page.mouse.wheel(0, 300)
    return (await boxOf(header)).height
  }).toBeLessThan(8)

  const before = await boxOf(header)
  await dragBy(page, header, 60, 50)
  await page.mouse.up()
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/3-thin-header.png` })

  await expect(canvas(page).locator('g.lab-box[data-selected]')).toHaveCount(1)
  await expect.poll(async () => (await boxOf(header)).y - before.y).toBeGreaterThan(35)
  expect((await boxOf(header)).x - before.x).toBeGreaterThan(40)
})
