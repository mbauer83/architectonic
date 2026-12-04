import { test, expect } from './coverage-fixture'

/**
 * The reading's flow in the graph explorers: with the toggle on, a path runs along each relation the
 * selected node reaches, on the course the relation itself is drawn on, and with it off there is none.
 *
 * The neighbourhoods are live model content, so nothing here counts them: every flow is held to the
 * rule (it belongs to an edge that is drawn, and at one step that edge has the selected node at an end).
 */

const ROOT = 'GOL@1780220699.FCfDuc.sustain-unity-of-effort-at-agentic-velocity'
const HAZARD = 'HAZ@1784721764.wra3.48aefe'

type Page = import('@playwright/test').Page

/** Each drawn edge and each flow as `source>target` with the course it runs along. */
const courses = (page: Page, selector: string) =>
  page.locator(selector).evaluateAll((drawn) => drawn.map((one) => {
    const path = one instanceof SVGPathElement ? one : one.querySelector('path')
    return `${one.getAttribute('data-source')}>${one.getAttribute('data-target')}|${path?.getAttribute('d')}`
  }))

const flowsRunAlongDrawnEdges = async (page: Page, root: string) => {
  const flows = await courses(page, 'svg path.reading-flow')
  const edges = new Set(await courses(page, 'svg g.graph-edge'))
  return flows.length > 0
    && flows.every((flow) => edges.has(flow))
    && flows.every((flow) => flow.split('|')[0].split('>').includes(root))
}

for (const [surface, address, root] of [
  ['the graph explorer', `/entities/${encodeURIComponent(ROOT)}/graph`, ROOT],
  ['the assurance graph explorer', `/assurance/nodes/${encodeURIComponent(HAZARD)}/graph`, HAZARD],
] as const) {
  test(`${surface} shows the flow along what the selected node reaches`, async ({ page, context }) => {
    await context.addInitScript(() => { localStorage.setItem('arch_diagram_reading_flow', '0') })
    await page.goto(address)
    await expect.poll(async () => page.locator('svg g.graph-edge').count(), { timeout: 20_000 }).toBeGreaterThan(0)

    // The explored node is selected on arrival, so the controls are there; the flow is off until asked for.
    const controls = page.getByTestId('graph-reading')
    const toggle = controls.getByTestId('reader-flow')
    await expect(toggle).toHaveAttribute('aria-pressed', 'false')
    await expect(page.locator('svg path.reading-flow')).toHaveCount(0)
    await expect(controls.locator('[data-reach]')).toHaveCount(0)

    await toggle.click()
    await expect(toggle).toHaveAttribute('aria-pressed', 'true')
    // `evaluateAll` samples one frame, so the rule is polled rather than read once.
    await expect.poll(async () => flowsRunAlongDrawnEdges(page, root), { timeout: 15_000 }).toBe(true)
    await expect(page.locator('svg path.reading-flow').first()).toHaveCSS('animation-name', /reading-(flow|pulse)/)

    // The reach is offered with the flow. None each way reaches nothing, so nothing flows.
    await controls.locator('[data-reach="incoming:0"]').click()
    await controls.locator('[data-reach="outgoing:0"]').click()
    await expect(page.locator('svg path.reading-flow')).toHaveCount(0)
    await controls.locator('[data-reach="incoming:1"]').click()
    await expect.poll(async () => page.locator('svg path.reading-flow').count()).toBeGreaterThan(0)

    await toggle.click()
    await expect(page.locator('svg path.reading-flow')).toHaveCount(0)
  })
}
