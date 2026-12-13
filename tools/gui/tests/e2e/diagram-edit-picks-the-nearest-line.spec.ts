/**
 * @verifies REQ@1795725227.WvUvbkX  arrange a diagram by hand
 *
 * A press on a line picks the line that runs nearest the press. A line's band is wider than its stroke, so a line
 * drawn a few units beside another lay under the band of whichever was painted later, and no press on it, however
 * exact, selected it or let it be moved: the press went to the other line.
 *
 * On a diagram of its own: two lines whose stated bends run them four units apart for a stretch.
 */
import { expect, test, type Page } from '@playwright/test'
import { ownedDiagram } from './ownedDiagram'

const FIRST = 'FNC@1777399927.g3H3mK---FNC@1777399927.6PI0kV@@archimate-triggering'
const SECOND = 'FNC@1777399927.6PI0kV---FNC@1777399928.tRAV0x@@archimate-triggering'
const diagram = ownedDiagram({
  diagram_type: 'archimate-layered',
  name: 'Picks the nearest line',
  entity_ids: [
    'FNC@1777399927.g3H3mK.apply-operations-to-staging', 'FNC@1777399927.6PI0kV.verify-staged-repository',
    'FNC@1777399928.tRAV0x.commit-staged-repository',
  ],
  connection_ids: [FIRST, SECOND],
  layout: {
    elements: {
      'FNC@1777399927.g3H3mK': { x: 100, y: 100 }, 'FNC@1777399927.6PI0kV': { x: 600, y: 100 },
      'FNC@1777399928.tRAV0x': { x: 100, y: 420 },
    },
    relations: {
      [FIRST]: { from: { side: 'bottom', at: 0.5 }, to: { side: 'bottom', at: 0.5 }, via: [[160, 300], [660, 300]] },
      [SECOND]: { from: { side: 'bottom', at: 0.2 }, to: { side: 'right', at: 0.5 }, via: [[624, 304], [400, 304], [400, 447]] },
    },
  },
})
const SHOTS = process.env.U25_SHOTS

const canvas = (page: Page) => page.getByTestId('layout-lab-canvas')

/** A point on the course of the line under the other's band, on screen, and which line is painted over it there. */
const underTheOther = (page: Page) => canvas(page).evaluate((svg) => {
  const lines = [...svg.querySelectorAll<SVGGElement>('g.lab-line')]
  const ctm = (svg as SVGSVGElement).getScreenCTM()!
  for (const line of lines) {
    const points = (line.querySelector('.lab-line-hit')?.getAttribute('points') ?? '').split(' ').filter(Boolean)
      .map((pair) => pair.split(',').map(Number))
    for (let index = 1; index < points.length; index++) {
      const [a, b] = [points[index - 1], points[index]]
      for (let share = 0.1; share < 0.9; share += 0.05) {
        const at = new DOMPoint(a[0] + (b[0] - a[0]) * share, a[1] + (b[1] - a[1]) * share).matrixTransform(ctm)
        const owner = document.elementFromPoint(at.x, at.y)?.closest('g.lab-line')
        if (owner && owner !== line) {
          return { x: at.x, y: at.y, line: line.dataset.relation ?? '', over: owner.getAttribute('data-relation') ?? '' }
        }
      }
    }
  }
  return null
})

test('a press on a line under another\'s band selects the line pressed', async ({ page }) => {
  await page.goto(`/diagrams/${encodeURIComponent(diagram.id())}`)
  await page.getByTestId('diagram-edit').click()
  await expect(canvas(page).locator('g.lab-line')).toHaveCount(2, { timeout: 30_000 })

  const covered = await underTheOther(page)
  expect(covered, 'the two lines run within a band of each other').not.toBeNull()
  await page.mouse.click(covered!.x, covered!.y)
  await expect(canvas(page).locator('.lab-line-handles')).toHaveAttribute('data-selected-line', covered!.line)
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/2-line-under-a-band-selected.png` })

  // And it is moved by the handle of the stretch that lay under the other line.
  const before = await canvas(page).locator(`g.lab-line[data-relation="${covered!.line}"] .lab-line-hit`).getAttribute('points')
  const handles = await canvas(page).locator('.lab-line-handles__segment').evaluateAll((all) =>
    all.map((one) => { const box = one.getBoundingClientRect(); return { x: box.x + box.width / 2, y: box.y + box.height / 2 } }))
  const handle = handles.sort((a, b) =>
    Math.abs(a.y - covered!.y) + Math.abs(a.x - covered!.x) / 1000 - Math.abs(b.y - covered!.y) - Math.abs(b.x - covered!.x) / 1000)[0]
  await page.mouse.move(handle.x, handle.y)
  await page.mouse.down()
  await page.mouse.move(handle.x, handle.y + 40, { steps: 6 })
  await page.mouse.up()
  await expect(canvas(page).locator(`g.lab-line[data-relation="${covered!.line}"] .lab-line-hit`))
    .not.toHaveAttribute('points', before ?? '')
  await expect(canvas(page).locator('.lab-line-handles')).toHaveAttribute('data-selected-line', covered!.line)
})
