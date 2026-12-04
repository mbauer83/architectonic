import { test, expect } from './coverage-fixture'

/**
 * A free exploration draws the explored entity's relations, and those between its neighbours only
 * when the reader asks for them. The same on the assurance graph explorer.
 *
 * The graph still loads every model relation among the nodes it holds; what the checkbox changes is
 * the picture. Asserted against the rule rather than a count, because the neighbourhood is live model
 * content: with the box clear, every drawn relation has the root at one end.
 *
 * The switch's position is the view's, kept in its address: a reload shows what was chosen.
 */

const ROOT = 'GOL@1780220699.FCfDuc.sustain-unity-of-effort-at-agentic-velocity'
const GRAPH = `/entities/${encodeURIComponent(ROOT)}/graph`

const drawnEnds = (page: import('@playwright/test').Page) =>
  page.locator('svg g.graph-edge').evaluateAll((edges) =>
    edges.map((edge) => [edge.getAttribute('data-source'), edge.getAttribute('data-target')]))

test('relations between neighbours are off by default and drawn on request', async ({ page }) => {
  await page.goto(GRAPH)
  await expect.poll(async () => page.locator('svg g.graph-edge').count()).toBeGreaterThan(0)

  const toggle = page.getByTestId('neighbour-relations-toggle')
  await expect(toggle).not.toBeChecked()

  // `evaluateAll` samples one frame, so the rule is polled rather than read once.
  await expect.poll(async () =>
    (await drawnEnds(page)).every(([source, target]) => source === ROOT || target === ROOT)).toBe(true)
  const starCount = await page.locator('svg g.graph-edge').count()

  await toggle.check()

  // This root's neighbourhood is the dense one `graph-filter.spec.ts` was written against: its
  // neighbours are related among themselves, which is what makes the default worth having.
  await expect.poll(async () =>
    (await drawnEnds(page)).filter(([source, target]) => source !== ROOT && target !== ROOT).length,
  ).toBeGreaterThan(0)

  // In the address, so the choice outlasts the page.
  await expect(page).toHaveURL(/[?&]neighbours=shown(&|$)/)
  await page.reload()
  await expect(page.getByTestId('neighbour-relations-toggle')).toBeChecked()
  await expect.poll(async () =>
    (await drawnEnds(page)).filter(([source, target]) => source !== ROOT && target !== ROOT).length,
  ).toBeGreaterThan(0)

  await page.getByTestId('neighbour-relations-toggle').uncheck()
  await expect(page).not.toHaveURL(/neighbours=/)
  await expect.poll(async () => page.locator('svg g.graph-edge').count()).toBe(starCount)
})

// A control-structure node whose neighbours act on each other: the relations between them are what
// the switch is for.
const ASSURANCE_ROOT = 'CSN@1795791945.9dbq.7705de'

test('the assurance graph explorer leaves the relations between neighbours out until asked', async ({ page }) => {
  await page.goto(`/assurance/nodes/${encodeURIComponent(ASSURANCE_ROOT)}/graph`)
  await expect.poll(async () => page.locator('svg g.graph-edge').count(), { timeout: 20_000 }).toBeGreaterThan(0)

  const toggle = page.getByTestId('neighbour-relations-toggle')
  await expect(toggle).not.toBeChecked()
  const betweenNeighbours = async () =>
    (await drawnEnds(page)).filter(([source, target]) => source !== ASSURANCE_ROOT && target !== ASSURANCE_ROOT).length
  await expect.poll(betweenNeighbours).toBe(0)
  const starCount = await page.locator('svg g.graph-edge').count()

  await toggle.check()
  await expect.poll(betweenNeighbours, { timeout: 15_000 }).toBeGreaterThan(0)
  await expect(page).toHaveURL(/[?&]neighbours=shown(&|$)/)

  await page.reload()
  await expect(page.getByTestId('neighbour-relations-toggle')).toBeChecked()
  await expect.poll(betweenNeighbours, { timeout: 20_000 }).toBeGreaterThan(0)

  await page.getByTestId('neighbour-relations-toggle').uncheck()
  await expect.poll(async () => page.locator('svg g.graph-edge').count()).toBe(starCount)
})
