/**
 * @verifies REQ@1795725227.WvUvbkX  arrange a diagram by hand
 *
 * A relation drawn over boxes (owner, 2026-12-15). The boxes the renderer computes — a layer's, a type's — help the
 * reader find their way and are no model element: never an end, never marked, and the pointer passes through them to
 * the elements they hold. A box the diagram states, which may not be joined either, is still marked as refusing, but
 * outlined and tinted rather than filled, so the elements inside it stay in sight; and an element inside it is the
 * end wherever the pointer is on it. The refusing mark filled the whole box opaque red, and its words named the box
 * by its generated alias.
 *
 * On a diagram of its own: an actor to draw from, two application components in a computed layer box and type box,
 * and a requirement in a box the diagram states.
 */
import { expect, test, type Page } from '@playwright/test'

const DEVELOPER = 'ACT@1712870400.Pp8Qq8.developer'
const BOXED = 'REQ@1796315253.A7OpqmJ.serve-several-engagements-from-one-deployment'
const MEMBERS = [DEVELOPER, 'APP@1776149382.lmO0mp.gui-authoring-tool', 'APP@1780783991.v6AXNw.ai-agent-host', BOXED]
const SHOTS = process.env.U31_SHOTS
/** An alias the renderer makes up for a box: a layer's, a type's, a stated one's. */
const ALIAS = /\b(DOM|GRP[A-Z]?)_/
let own = ''

test.beforeAll(async ({ request }) => {
  const made = await request.post('/api/diagrams', { data: {
    diagram_type: 'archimate-layered', name: 'Connect over boxes', entity_ids: MEMBERS, connection_ids: [],
    authored_groupings: [{ label: 'Review', 'entity-ids': [BOXED] }],
    rendering_options: { type_boxes: 'automatic' }, dry_run: false,
  } })
  expect(made.ok(), await made.text()).toBe(true)
  own = (await made.json()).artifact_id
})

test.afterAll(async ({ request }) => {
  if (own) await request.delete(`/api/diagrams/${encodeURIComponent(own)}?dry_run=false`)
})

type Box = { x: number; y: number; width: number; height: number }
const canvas = (page: Page) => page.getByTestId('layout-lab-canvas')
const shapeBox = async (page: Page, alias: string): Promise<Box> =>
  (await canvas(page).locator(`[data-alias="${alias}"]`).first().boundingBox())!
/** The box drawn round the target, less the 3 pixels it stands off the shape on each side. */
const targetBox = async (page: Page): Promise<Box> => {
  const box = (await page.getByTestId('connect-target').boundingBox())!
  return { x: box.x + 3, y: box.y + 3, width: box.width - 6, height: box.height - 6 }
}
const near = (one: Box, other: Box) => {
  for (const key of ['x', 'y', 'width', 'height'] as const) expect(Math.abs(one[key] - other[key])).toBeLessThan(2)
}
/** The alias of the first box of *prefix* round the shape *alias*: a layer's `DOM_`, the diagram's own `GRPA_`. */
const boxRound = (page: Page, prefix: string, alias: string) => canvas(page).evaluate((host, [start, inner]) => {
  const of = (one: string) => host.querySelector(`[data-alias="${one}"]`)!.getBoundingClientRect()
  const held = of(inner)
  return [...host.querySelectorAll<SVGGElement>(`.lab-box[data-alias^="${start}"]`)].map((box) => box.dataset.alias!)
    .find((one) => {
      const round = of(one)
      return round.left <= held.left && round.right >= held.right && round.top <= held.top && round.bottom >= held.bottom
    })!
}, [prefix, alias] as const)

/** Press on the Developer's right edge band, where a drag draws a relation, and start drawing. */
const drawFromDeveloper = async (page: Page) => {
  await page.goto(`/diagrams/${encodeURIComponent(own)}`)
  await page.getByTestId('diagram-edit').click()
  await expect(canvas(page).locator('g.lab-element[data-alias="ACT_Pp8Qq8"]')).toBeVisible({ timeout: 30_000 })
  const from = await shapeBox(page, 'ACT_Pp8Qq8')
  const [x, y] = [from.x + from.width - 2, from.y + from.height / 2]
  await page.mouse.move(x, y)
  await expect(page.getByTestId('edge-side')).toBeVisible()
  await page.mouse.down()
  await page.mouse.move(x + 20, y + 20, { steps: 4 })
  await expect(page.getByTestId('connect-band')).toBeAttached()
}

test('an automatic box is never an end: the pointer passes through it to the element it holds', async ({ page }) => {
  await drawFromDeveloper(page)
  const layer = await shapeBox(page, await boxRound(page, 'DOM_', 'APP_lmO0mp'))
  const inner = await shapeBox(page, 'APP_lmO0mp')
  // Inside the layer box, below and left of everything it holds.
  await page.mouse.move(layer.x + 6, layer.y + layer.height - 6, { steps: 6 })
  await expect(page.getByTestId('connect-band')).toBeAttached()
  await expect(page.getByTestId('connect-target')).toHaveCount(0)
  await expect(page.getByTestId('connect-target-words')).toHaveCount(0)
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/item2-over-an-automatic-box.png` })

  await page.mouse.move(inner.x + inner.width / 2, inner.y + inner.height / 2, { steps: 6 })
  await expect(page.getByTestId('connect-target')).toBeVisible()
  near(await targetBox(page), inner)
  await expect(page.getByTestId('connect-target-words')).toContainText('GUI Authoring Tool')
  await expect(page.getByTestId('connect-target-words')).not.toHaveText(ALIAS)
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/item2-on-an-element-in-an-automatic-box.png` })
  await page.mouse.up()
  // Let go on it, the relation is drafted between the two.
  await expect(page.locator('.canvas-pop')).toBeVisible()
  await expect(page.locator('.canvas-pop')).toContainText('GUI Authoring Tool')
})

test('a box the diagram states is marked refusing but see-through, and an element inside it is the end', async ({ page }) => {
  await drawFromDeveloper(page)
  const grouping = await shapeBox(page, await boxRound(page, 'GRPA_', 'REQ_A7OpqmJ'))
  const inner = await shapeBox(page, 'REQ_A7OpqmJ')
  // In the box, above the requirement it holds.
  await page.mouse.move(grouping.x + 8, inner.y - 6, { steps: 6 })
  const target = page.getByTestId('connect-target')
  await expect(target).toHaveAttribute('data-verdict', 'refuses')
  near(await targetBox(page), grouping)
  const fill = await target.evaluate((mark) => getComputedStyle(mark).backgroundColor)
  const alpha = Number(/rgba\([^)]*,\s*([\d.]+)\)/.exec(fill)?.[1] ?? '1')
  expect(alpha, fill).toBeLessThan(0.2)
  // Named as the reader sees it, never by the alias the renderer gave the box.
  const words = page.getByTestId('connect-target-words')
  await expect(words).toHaveText('No relationship from Developer to Review')
  await expect(words).not.toHaveText(ALIAS)
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/item2-over-a-stated-box.png` })

  await page.mouse.move(inner.x + inner.width / 2, inner.y + inner.height / 2, { steps: 6 })
  await expect(target).toBeVisible()
  near(await targetBox(page), inner)
  await expect(target).not.toHaveAttribute('data-verdict', 'asking')
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/item2-on-an-element-in-a-stated-box.png` })
  await page.keyboard.press('Escape')
  await page.mouse.up()
})
