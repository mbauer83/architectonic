/**
 * @verifies REQ@1795725227.WvUvbkX  arrange a diagram by hand
 *
 * What a drag on the canvas is about to do is drawn while it is done. A relation drawn from an element's edge runs
 * a line from where it was pressed to the pointer, and the element under the pointer is outlined with words saying
 * whether it may be joined. A kind dragged from the Shapes panel is drawn as a shape under the pointer, in a
 * window and with the canvas filling the screen alike.
 *
 * On a diagram of its own: two functions the ontology lets one trigger the other.
 */
import { expect, test, type Page } from '@playwright/test'
import { ownedDiagram } from './ownedDiagram'

const diagram = ownedDiagram({
  diagram_type: 'archimate-layered',
  name: 'Drag cues',
  entity_ids: ['FNC@1777399927.g3H3mK.apply-operations-to-staging', 'FNC@1777399927.6PI0kV.verify-staged-repository'],
  connection_ids: [],
  layout: { elements: { 'FNC@1777399927.g3H3mK': { x: 120, y: 120 }, 'FNC@1777399927.6PI0kV': { x: 480, y: 300 } } },
})
const SHOTS = process.env.U25_SHOTS

const canvas = (page: Page) => page.getByTestId('layout-lab-canvas')
const shape = (page: Page, alias: string) => canvas(page).locator(`g.lab-element[data-alias="${alias}"] .lab-grip`)

const editing = async (page: Page) => {
  await page.goto(`/diagrams/${encodeURIComponent(diagram.id())}`)
  await page.getByTestId('diagram-edit').click()
  await expect(shape(page, 'FNC_6PI0kV')).toBeVisible({ timeout: 30_000 })
}

test('a relation being drawn follows the pointer and says it may join the element under it', async ({ page }) => {
  await editing(page)
  const from = (await shape(page, 'FNC_g3H3mK').boundingBox())!
  const to = (await shape(page, 'FNC_6PI0kV').boundingBox())!
  // On the source's right edge band, where a drag draws a relation.
  const [x, y] = [from.x + from.width - 2, from.y + from.height / 2]
  await page.mouse.move(x, y)
  await expect(page.getByTestId('edge-side')).toBeVisible()
  await page.mouse.down()
  await page.mouse.move(x + 60, y + 20, { steps: 6 })

  const band = page.getByTestId('connect-band')
  await expect(band).toBeAttached()
  expect(Number(await band.getAttribute('x2'))).toBeCloseTo(x + 60, 0)
  await expect(page.getByTestId('connect-target')).toHaveCount(0)

  await page.mouse.move(to.x + to.width / 2, to.y + to.height / 2, { steps: 8 })
  await expect(page.getByTestId('connect-target')).toHaveAttribute('data-verdict', 'joins')
  await expect(page.getByTestId('connect-target-words')).toHaveText(/^Connect to /)
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/4-relation-being-drawn.png` })

  await page.mouse.up()
  await expect(band).toHaveCount(0)
})

for (const screen of ['in a window', 'filling the screen'] as const) {
  test(`a kind dragged from Shapes is drawn as a shape under the pointer, ${screen}`, async ({ page }) => {
    await editing(page)
    // Shapes first: its toggle is on the edit bar, which a canvas filling the screen leaves behind.
    if (!(await page.locator('.shapes__kind').first().isVisible())) await page.getByTestId('shapes-toggle').click()
    if (screen === 'filling the screen') {
      await page.getByRole('button', { name: 'View fullscreen' }).click()
      await expect.poll(() => page.evaluate(() => document.fullscreenElement !== null)).toBe(true)
    }
    const kind = (await page.locator('.shapes__kind').first().boundingBox())!
    const host = (await canvas(page).boundingBox())!
    await page.mouse.move(kind.x + kind.width / 2, kind.y + kind.height / 2)
    await page.mouse.down()
    const [x, y] = [host.x + host.width - 200, host.y + host.height - 180]
    await page.mouse.move(x, y, { steps: 10 })

    const ghost = page.getByTestId('shapes-drag-preview')
    await expect(ghost).toBeVisible()
    const drawn = (await ghost.boundingBox())!
    expect(Math.abs(drawn.x + drawn.width / 2 - x)).toBeLessThanOrEqual(1)
    expect(Math.abs(drawn.y + drawn.height / 2 - y)).toBeLessThanOrEqual(1)
    // Painted where the browser paints: inside the element that has the screen, while one does.
    expect(await page.evaluate(() => {
      const ghost = document.querySelector('[data-testid="shapes-drag-preview"]')
      return document.fullscreenElement === null || document.fullscreenElement.contains(ghost)
    })).toBe(true)
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/4-shape-dragged-${screen.replaceAll(' ', '-')}.png` })
    await page.keyboard.press('Escape')
    await page.mouse.up()
  })
}
