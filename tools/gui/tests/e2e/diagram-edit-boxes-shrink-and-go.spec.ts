/**
 * A box on the edit canvas follows what it holds (B223 #62, #66): it is drawn round what is left when an
 * element is taken off the diagram, it can then be made smaller by hand, and one left holding nothing is
 * deleted by the key that deletes everything else.
 *
 * The box kept the room of the element that left as if it were margin, and a stated size only ever widens a
 * box beyond what it needs — so it neither shrank nor could be shrunk. The Delete key took elements off the
 * diagram and passed a box over, which on an empty box is nothing at all.
 *
 * On a diagram of its own, with one box of its own round three elements.
 */
import { expect, test, type Page } from '@playwright/test'
import { ownedDiagram } from './ownedDiagram'

const IN_THE_BOX = ['FNC_6PI0kV', 'FNC_tRAV0x', 'FNC_g3H3mK']
const diagram = ownedDiagram({
  diagram_type: 'archimate-layered',
  name: 'Boxes shrink and go',
  entity_ids: [
    'PRC@1777399926.gtgYvQ.execute-staged-write-transaction', 'FNC@1777399926.DrKMhV.resolve-operation-idempotency',
    'FNC@1777399927.hbgFU3.create-staging-repository', 'FNC@1777399927.g3H3mK.apply-operations-to-staging',
    'FNC@1777399927.6PI0kV.verify-staged-repository', 'FNC@1777399928.tRAV0x.commit-staged-repository',
    'EVT@1777399929.BKj6NZ.staged-repository-committed', 'DOB@1777399929.hhYsiw.staged-repository',
  ],
  connection_ids: [],
  authored_groupings: [{
    label: 'Review',
    'entity-ids': [
      'FNC@1777399927.6PI0kV.verify-staged-repository', 'FNC@1777399928.tRAV0x.commit-staged-repository',
      'FNC@1777399927.g3H3mK.apply-operations-to-staging',
    ],
  }],
})
const SHOTS = process.env.B221_SHOTS

const canvas = (page: Page) => page.getByTestId('layout-lab-canvas')
const element = (page: Page, alias: string) => canvas(page).locator(`g.lab-element[data-alias="${alias}"] .lab-grip`)
/** The diagram's own box: the one box the renderer did not compute from a layer or a type. */
const ownBox = (page: Page) => canvas(page).locator('g.lab-box[data-alias^="GRPA_"], g.lab-box[data-alias^="GRPE_"]')
const widthOfBox = async (page: Page) => (await ownBox(page).locator('.lab-body').boundingBox())!.width

const edit = async (page: Page) => {
  await page.goto(`/diagrams/${encodeURIComponent(diagram.id())}`)
  await page.getByTestId('diagram-edit').click()
  await expect(element(page, IN_THE_BOX[0])).toBeVisible({ timeout: 30_000 })
}
const takeOff = async (page: Page, alias: string) => {
  await element(page, alias).click()
  await page.keyboard.press('Delete')
  await expect(element(page, alias)).toHaveCount(0)
}
/** Select the box by its header, near its left end: a selected box's top handle lies over the middle. */
const selectBox = async (page: Page) => {
  await ownBox(page).locator('> .lab-grip').click({ position: { x: 14, y: 3 } })
  await expect(ownBox(page)).toHaveAttribute('data-selected', '')
}
/** Drag the handle on the box's right edge by *dx* on screen. */
const dragRightEdge = async (page: Page, dx: number) => {
  await selectBox(page)
  const handle = (await canvas(page).locator('[data-handle="e"]').boundingBox())!
  const [x, y] = [handle.x + handle.width / 2, handle.y + handle.height / 2]
  await page.mouse.move(x, y)
  await page.mouse.down()
  await page.mouse.move(x + dx, y, { steps: 8 })
  await page.mouse.up()
}

test('a box is drawn round what is left when an element is taken off the diagram', async ({ page }) => {
  await edit(page)
  const before = await widthOfBox(page)
  const gone = (await element(page, IN_THE_BOX[2]).boundingBox())!.width

  await takeOff(page, IN_THE_BOX[2])
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/4-box-shrunk.png` })
  // Narrower by about the element that left, the space beside it included.
  await expect.poll(() => widthOfBox(page)).toBeLessThan(before - gone * 0.8)
})

test('a box made wider by hand can be made narrower again, down to what it holds', async ({ page }) => {
  await edit(page)
  const withThree = await widthOfBox(page)
  await takeOff(page, IN_THE_BOX[2])
  const fitted = await widthOfBox(page)
  expect(fitted).toBeLessThan(withThree - 40)

  await dragRightEdge(page, 120)
  await expect.poll(() => widthOfBox(page)).toBeGreaterThan(fitted + 100)
  await dragRightEdge(page, -80)
  const narrowed = await widthOfBox(page)
  expect(narrowed).toBeGreaterThan(fitted + 20)
  expect(narrowed).toBeLessThan(fitted + 60)
  // And never narrower than what it holds.
  await dragRightEdge(page, -400)
  await expect.poll(() => widthOfBox(page)).toBeCloseTo(fitted, -1)
})

// The handle in the middle of a selected box's top edge stood half inside its header, so a second press there
// resized the box. It stands above the edge, and the header is the box's along its whole width.
test('a selected box is moved by a press on the middle of its header', async ({ page }) => {
  await edit(page)
  await selectBox(page)
  const before = (await ownBox(page).locator('.lab-body').boundingBox())!
  const header = (await ownBox(page).locator('> .lab-grip').boundingBox())!
  const [x, y] = [header.x + header.width / 2, header.y + 3]

  await page.mouse.move(x, y)
  await page.mouse.down()
  await page.mouse.move(x + 60, y, { steps: 8 })
  await page.mouse.up()

  if (SHOTS) await page.screenshot({ path: `${SHOTS}/box-moved-by-its-header.png` })
  await expect.poll(async () => (await ownBox(page).locator('.lab-body').boundingBox())!.x).toBeGreaterThan(before.x + 30)
  const after = (await ownBox(page).locator('.lab-body').boundingBox())!
  expect(Math.abs(after.width - before.width)).toBeLessThan(2)
  expect(Math.abs(after.height - before.height)).toBeLessThan(2)
})

test('a box that holds something is not deleted by the Delete key', async ({ page }) => {
  await edit(page)
  await selectBox(page)
  await page.keyboard.press('Delete')
  await expect(ownBox(page)).toHaveCount(1)
  for (const alias of IN_THE_BOX) await expect(element(page, alias)).toHaveCount(1)
})

// Last: it saves, and the tests before it start from the diagram as it was made.
test('a box left holding nothing is deleted by the Delete key', async ({ page }) => {
  await edit(page)
  for (const alias of IN_THE_BOX) await takeOff(page, alias)
  await expect(ownBox(page)).toHaveCount(1)

  await selectBox(page)
  await page.keyboard.press('Delete')
  await expect(ownBox(page)).toHaveCount(0)
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/4-empty-box-gone.png` })
  await page.getByTestId('change-count').click()
  await expect(page.getByTestId('change-list')).toContainText('Review')

  const saved = page.waitForResponse((response) => response.request().method() === 'PUT')
  await page.getByTestId('edit-save').click()
  const confirm = page.getByRole('button', { name: 'Confirm and save' })
  await expect(confirm.or(page.getByTestId('save-outcome'))).toBeVisible({ timeout: 30_000 })
  if (await confirm.isVisible()) await confirm.click()
  expect((await saved).ok()).toBe(true)
  await expect(page.getByTestId('change-count')).toHaveText('No changes', { timeout: 30_000 })
  const stored = await (await page.request.get(`/api/diagrams/${encodeURIComponent(diagram.id())}`)).json()
  expect(JSON.stringify(stored.authored_groupings ?? [])).not.toContain('Review')
})
