/**
 * @verifies REQ@1795725227.WvUvbkX  arrange a diagram by hand
 *
 * The overview in a corner of a diagram's window gives way to the part of the picture beneath it: with the pointer
 * on it over an element, it fades and a right-click reaches the element, whose menu opens. Over open paper it stays
 * the map, and a press there moves the window.
 *
 * On a diagram of its own, zoomed in, with an element panned under the overview.
 */
import { expect, test, type Page } from '@playwright/test'
import { ownedDiagram } from './ownedDiagram'

const UNDER = 'FNC@1777399928.tRAV0x'
const diagram = ownedDiagram({
  diagram_type: 'archimate-layered',
  name: 'Overview gives way',
  entity_ids: [
    'FNC@1777399927.g3H3mK.apply-operations-to-staging', 'FNC@1777399927.6PI0kV.verify-staged-repository',
    'FNC@1777399928.tRAV0x.commit-staged-repository',
  ],
  layout: {
    elements: {
      'FNC@1777399927.g3H3mK': { x: 100, y: 100 }, 'FNC@1777399927.6PI0kV': { x: 600, y: 100 },
      [UNDER]: { x: 330, y: 400 },
    },
  },
})
const SHOTS = process.env.E2E_SHOTS
// The same three, two of them in a box of the diagram's own: the box is drawn large in the overview's copy too.
const boxed = ownedDiagram({
  diagram_type: 'archimate-layered',
  name: 'Overview gives way to a box',
  entity_ids: [
    'FNC@1777399927.g3H3mK.apply-operations-to-staging', 'FNC@1777399927.6PI0kV.verify-staged-repository',
    'FNC@1777399928.tRAV0x.commit-staged-repository',
  ],
  authored_groupings: [{
    label: 'Review',
    'entity-ids': ['FNC@1777399927.6PI0kV.verify-staged-repository', 'FNC@1777399928.tRAV0x.commit-staged-repository'],
  }],
})

const overview = (page: Page) => page.getByTestId('diagram-overview')
const element = (page: Page) =>
  page.getByTestId('layout-lab-canvas').locator('g.lab-element', { hasText: 'Commit Staged Repository' }).first()

/** Edit the diagram, zoom in, and pan the element under the overview; where on screen it then is. */
const underTheOverview = async (page: Page) => {
  await page.goto(`/diagrams/${encodeURIComponent(diagram.id())}`)
  await page.getByTestId('diagram-edit').click()
  const canvas = page.getByTestId('layout-lab-canvas')
  await expect(canvas.locator('g.lab-element').first()).toBeVisible({ timeout: 30_000 })
  const host = (await page.getByTestId('diagram-canvas-host').boundingBox())!
  await page.mouse.move(host.x + host.width / 2, host.y + host.height / 2)
  for (let step = 0; step < 3; step += 1) await page.mouse.wheel(0, -300)
  await expect(overview(page)).toBeVisible()
  const map = (await overview(page).boundingBox())!
  const target = element(page)
  const box = (await target.boundingBox())!
  // Pan with the middle button from open paper by the distance between the element and the overview's middle.
  const from = { x: host.x + 20, y: host.y + 60 }
  const by = { x: map.x + map.width / 2 - (box.x + box.width / 2), y: map.y + map.height / 2 - (box.y + box.height / 2) }
  await page.mouse.move(from.x, from.y)
  await page.mouse.down({ button: 'middle' })
  await page.mouse.move(from.x + by.x, from.y + by.y, { steps: 8 })
  await page.mouse.up({ button: 'middle' })
  const moved = (await target.boundingBox())!
  return { x: moved.x + moved.width / 2, y: moved.y + moved.height / 2, map: (await overview(page).boundingBox())! }
}

test('over an element, the overview fades and a right-click reaches the element', async ({ page }) => {
  const at = await underTheOverview(page)
  expect(at.x).toBeGreaterThan(at.map.x)
  expect(at.x).toBeLessThan(at.map.x + at.map.width)
  expect(at.y).toBeGreaterThan(at.map.y)
  expect(at.y).toBeLessThan(at.map.y + at.map.height)
  await page.mouse.move(at.x - 5, at.y)
  await page.mouse.move(at.x, at.y)
  await expect(overview(page)).toHaveAttribute('data-giving-way', 'true')
  await expect(overview(page)).toHaveCSS('opacity', '0.15')
  await page.mouse.click(at.x, at.y, { button: 'right' })
  await expect(page.getByRole('menu')).toContainText('Rename')
  await expect(page.getByRole('menu')).toContainText('Commit Staged Repository')
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/right-click-under-the-overview.png` })
})

test('over open paper, the overview stays the map and a press there moves the window', async ({ page }) => {
  const { map } = await underTheOverview(page)
  // The overview's top-left corner: the picture's top-left margin, where nothing is drawn at this zoom.
  const corner = { x: map.x + 4, y: map.y + 4 }
  await page.mouse.move(corner.x, corner.y)
  await expect(overview(page)).not.toHaveAttribute('data-giving-way', 'true')
  await expect(overview(page)).toHaveCSS('opacity', '1')
  const before = await page.getByTestId('overview-window').boundingBox()
  await page.mouse.click(corner.x, corner.y)
  await expect.poll(async () => (await page.getByTestId('overview-window').boundingBox())?.x).not.toBe(before?.x)
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/overview-stays-the-map.png` })
})

// Owner walk 3, item 11: the overview faded over an element, but a left-click did not reach it. Only a right-click
// was asked of it.
test('over an element, a left-click under the faded overview selects the element', async ({ page }) => {
  const at = await underTheOverview(page)
  await page.mouse.move(at.x - 5, at.y)
  await page.mouse.move(at.x, at.y)
  await expect(overview(page)).toHaveAttribute('data-giving-way', 'true')
  const window = await page.getByTestId('overview-window').boundingBox()
  await page.mouse.click(at.x, at.y)
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/left-click-under-the-overview.png` })
  await expect(element(page)).toHaveAttribute('data-selected', '')
  // The click went to the element, not to the map: the window did not move.
  expect(await page.getByTestId('overview-window').boundingBox()).toEqual(window)
})

test('reading the diagram, a left-click under the faded overview selects the element', async ({ page }) => {
  await page.goto(`/diagrams/${encodeURIComponent(diagram.id())}`)
  const picture = page.locator('.svg-wrap svg')
  await expect(picture).toBeVisible({ timeout: 30_000 })
  const host = (await page.getByTestId('diagram-canvas-host').boundingBox())!
  await page.mouse.move(host.x + host.width / 2, host.y + host.height / 2)
  for (let step = 0; step < 3; step += 1) await page.mouse.wheel(0, -300)
  await expect(overview(page)).toBeVisible()
  const map = (await overview(page).boundingBox())!
  const target = page.locator('.svg-wrap svg [data-entity-id^="FNC@1777399928.tRAV0x"]').first()
  const box = (await target.boundingBox())!
  const from = { x: host.x + 20, y: host.y + 60 }
  const by = { x: map.x + map.width / 2 - (box.x + box.width / 2), y: map.y + map.height / 2 - (box.y + box.height / 2) }
  await page.mouse.move(from.x, from.y)
  await page.mouse.down()
  await page.mouse.move(from.x + by.x, from.y + by.y, { steps: 8 })
  await page.mouse.up()
  const moved = (await target.boundingBox())!
  const at = { x: moved.x + moved.width / 2, y: moved.y + moved.height / 2 }
  await page.mouse.move(at.x - 5, at.y)
  await page.mouse.move(at.x, at.y)
  await expect(overview(page)).toHaveAttribute('data-giving-way', 'true')
  await page.mouse.click(at.x, at.y)
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/left-click-under-the-overview-reading.png` })
  await expect(page.getByTestId('reader-subject')).toHaveText('Commit Staged Repository')
})

// The overview's copy of an edit canvas kept the canvas's classes, and with them its rule that a shape's grip and a
// box's body take presses: faded, the overview still caught a press wherever its small copy drew one, and the
// release went to the map. A box, drawn large, covered most of it.
test('over a box, a left-click under the faded overview selects the box', async ({ page }) => {
  await page.goto(`/diagrams/${encodeURIComponent(boxed.id())}`)
  await page.getByTestId('diagram-edit').click()
  const canvas = page.getByTestId('layout-lab-canvas')
  await expect(canvas.locator('g.lab-element').first()).toBeVisible({ timeout: 30_000 })
  const box = canvas.locator('g.lab-box[data-alias^="GRPA_"], g.lab-box[data-alias^="GRPE_"]')
  const host = (await page.getByTestId('diagram-canvas-host').boundingBox())!
  await page.mouse.move(host.x + host.width / 2, host.y + host.height / 2)
  for (let step = 0; step < 3; step += 1) await page.mouse.wheel(0, -300)
  await expect(overview(page)).toBeVisible()
  const map = (await overview(page).boundingBox())!
  const body = (await box.locator('.lab-body').boundingBox())!
  const spot = { x: body.x + 10, y: body.y + body.height - 10 }
  const by = { x: map.x + map.width / 2 - spot.x, y: map.y + map.height / 2 - spot.y }
  const from = { x: host.x + 20, y: host.y + 60 }
  await page.mouse.move(from.x, from.y)
  await page.mouse.down({ button: 'middle' })
  await page.mouse.move(from.x + by.x, from.y + by.y, { steps: 8 })
  await page.mouse.up({ button: 'middle' })
  const at = { x: map.x + map.width / 2, y: map.y + map.height / 2 }
  await page.mouse.move(at.x - 5, at.y)
  await page.mouse.move(at.x, at.y)
  await expect(overview(page)).toHaveAttribute('data-giving-way', 'true')
  // Nothing of the overview is under the pointer while it gives way.
  expect(await page.evaluate(({ x, y }) => document.elementFromPoint(x, y)?.closest('[data-testid="diagram-overview"]')
    === null, at)).toBe(true)
  await page.mouse.click(at.x, at.y)
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/left-click-on-a-box-under-the-overview.png` })
  await expect(box).toHaveAttribute('data-selected', '')
})
