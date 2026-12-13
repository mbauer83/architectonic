/**
 * @verifies REQ@1795725227.WvUvbkX  arrange a diagram by hand
 *
 * What the editor saves is what the layout block accepts: every position, size and bend a whole number,
 * whatever the zoom and wherever the pointer fell. A box dragged at a zoom other than 100 % lands on the
 * grid from PlantUML's fractional extent, and the stated bends of the line it carries moved by the same
 * fraction: the save was refused (`… via[0][1] is 268.7; a position or size is a whole number`), and every
 * later save of that session with it.
 *
 * On a diagram of its own: two connected elements in a box, the line between them stated bend by bend.
 */
import { expect, test, type Page } from '@playwright/test'
import { ownedDiagram } from './ownedDiagram'

const LINE = 'FNC@1777399927.6PI0kV---FNC@1777399928.tRAV0x@@archimate-triggering'
const diagram = ownedDiagram({
  diagram_type: 'archimate-layered',
  name: 'Saves whole numbers',
  entity_ids: [
    'FNC@1777399927.g3H3mK.apply-operations-to-staging', 'FNC@1777399927.6PI0kV.verify-staged-repository',
    'FNC@1777399928.tRAV0x.commit-staged-repository', 'DOB@1777399930.hExrX3.operation-record',
  ],
  connection_ids: ['FNC@1777399927.g3H3mK---FNC@1777399927.6PI0kV@@archimate-triggering', LINE],
  authored_groupings: [{
    label: 'Review',
    'entity-ids': ['FNC@1777399927.6PI0kV.verify-staged-repository', 'FNC@1777399928.tRAV0x.commit-staged-repository'],
  }],
  layout: {
    elements: {
      'FNC@1777399927.g3H3mK': { x: 180, y: 84 }, 'FNC@1777399927.6PI0kV': { x: 296, y: 233 },
      'FNC@1777399928.tRAV0x': { x: 547, y: 233 }, 'DOB@1777399930.hExrX3': { x: 76, y: 240 },
    },
    relations: { [LINE]: { from: { side: 'right', at: 0.5 }, to: { side: 'left', at: 0.7 }, via: [[516, 259], [516, 269]] } },
  },
})
const SHOTS = process.env.U25_SHOTS

const canvas = (page: Page) => page.getByTestId('layout-lab-canvas')
const ownBox = (page: Page) => canvas(page).locator('g.lab-box[data-alias^="GRPA_"], g.lab-box[data-alias^="GRPE_"]')

/** Every number in *value* that is not whole, with where it is. */
const fractions = (value: unknown, at = ''): string[] => {
  if (typeof value === 'number') return Number.isInteger(value) ? [] : [`${at} = ${value}`]
  if (Array.isArray(value)) return value.flatMap((one, index) => fractions(one, `${at}[${index}]`))
  if (value && typeof value === 'object') {
    return Object.entries(value).flatMap(([key, one]) => (key === 'at' ? [] : fractions(one, `${at}.${key}`)))
  }
  return []
}

/** Open the editor, zoom two notches out — where one screen pixel is no whole number of the picture's units —
 * and drag the box by its header a fractional distance. */
const dragTheBox = async (page: Page) => {
  await page.goto(`/diagrams/${encodeURIComponent(diagram.id())}`)
  await page.getByTestId('diagram-edit').click()
  await expect(ownBox(page)).toBeVisible({ timeout: 30_000 })
  await page.getByTestId('zoom-out').click()
  await page.getByTestId('zoom-out').click()
  await expect(page.getByTestId('zoom-percent')).not.toHaveText('100%')

  const header = (await ownBox(page).locator('> .lab-grip').boundingBox())!
  const [x, y] = [header.x + 14.3, header.y + 3.6]
  await page.mouse.move(x, y)
  await page.mouse.down()
  await page.mouse.move(x + 23.7, y + 41.3, { steps: 9 })
  await page.mouse.up()
  await expect(page.getByTestId('automatic-arrange')).not.toBeChecked()
}

test('a box dragged at a zoom of its own is saved, its line\'s bends whole numbers', async ({ page }) => {
  await dragTheBox(page)

  const written = page.waitForRequest((request) => request.method() === 'PATCH')
  const answered = page.waitForResponse((response) => response.request().method() === 'PATCH')
  await page.getByRole('button', { name: 'Save', exact: true }).click()
  const body = (await written).postDataJSON() as { patch: unknown }
  const answer = await (await answered).json() as { wrote?: boolean; errors?: string[] }
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/1-box-dragged-and-saved.png` })

  expect(fractions(body.patch)).toEqual([])
  expect(answer.errors ?? []).toEqual([])
  const stored = await (await page.request.get(`/api/diagrams/${encodeURIComponent(diagram.id())}`)).json() as
    { layout: { relations: Record<string, { via: [number, number][] }> } }
  expect(stored.layout.relations[LINE].via).not.toEqual([[516, 259], [516, 269]])
})

test('after such a drag, an element dragged from Shapes is drawn where it was dropped', async ({ page }) => {
  await dragTheBox(page)
  await page.getByTestId('shapes-toggle').click()
  const entry = page.getByTestId('shapes-panel').locator('.shapes__kind').first()
  const host = (await page.getByTestId('diagram-canvas-host').boundingBox())!
  const from = (await entry.boundingBox())!
  await page.mouse.move(from.x + 20, from.y + from.height / 2)
  await page.mouse.down()
  await page.mouse.move(host.x + host.width - 150.4, host.y + host.height - 140.6, { steps: 8 })
  await page.mouse.up()
  await expect(page.getByRole('heading', { name: 'New element' })).toBeVisible()
  await page.getByLabel('Name').fill('Dropped After A Fractional Drag')
  const previewed = page.waitForResponse((response) => response.request().method() === 'POST'
    && new URL(response.url()).pathname.endsWith('/geometry/preview'))
  await page.keyboard.press('Enter')
  expect((await previewed).status()).toBe(200)

  await expect(canvas(page).locator('g.lab-element').filter({ hasText: 'Dropped After A Fractional Drag' }))
    .toBeVisible()
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/1-dropped-after-a-fractional-drag.png` })
  await page.getByRole('button', { name: /Done/ }).click()
})
