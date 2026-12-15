/**
 * @verifies REQ@1795725227.WvUvbkX  arrange a diagram by hand
 *
 * A relation is a fact in the model; a line between two elements and one element nested in another are two drawings
 * of it. An element made on the canvas in one of the diagram's own boxes, and made part of another element in that
 * box by composition, is drawn inside it: the container grows round it with its label at the top, no line is drawn
 * for the relation, and Check layout finds nothing. The box listing the part outranked the nesting, though both were
 * in it: the composition was drawn as a line between two elements on top of each other.
 *
 * Moved into another box (Nest in…), the part is drawn there and the relation as a line. Dropped back on its container it is
 * nested again with nothing asked and nothing refused: the relation exists, so the drop only draws it. A failed read
 * of the ontology had been kept as its answer, refusing the drop with "the ontology permits no part-of relationship".
 *
 * On a diagram of its own: the parent in the own box "Platform", another element in the own box "Elsewhere".
 * Nothing is saved.
 */
import { expect, test, type Locator, type Page } from '@playwright/test'
import { ownedDiagram } from './ownedDiagram'

const PARENT = 'APP@1777293133.OYEmP1.architecture-backend'
const OTHER = 'APP@1776149382.lmO0mp.gui-authoring-tool'
const diagram = ownedDiagram({
  diagram_type: 'archimate-layered', name: 'Nesting draws the relation', entity_ids: [PARENT, OTHER],
  authored_groupings: [{ label: 'Platform', 'entity-ids': [PARENT] }, { label: 'Elsewhere', 'entity-ids': [OTHER] }],
  layout: { elements: { 'APP@1777293133.OYEmP1': { x: 60, y: 80 }, 'APP@1776149382.lmO0mp': { x: 600, y: 80 } } },
})
const SHOTS = process.env.U33_SHOTS
// Tall enough that the whole picture, and what is made in it, is in view without scrolling the canvas.
test.use({ viewport: { width: 1600, height: 1300 } })

const canvas = (page: Page) => page.getByTestId('layout-lab-canvas')
const shape = (page: Page, name: RegExp) => canvas(page).locator('g.lab-element, g.lab-box').filter({ hasText: name })
  .first()
const parent = (page: Page) => shape(page, /Architecture\s*Backend/)
const child = (page: Page) => canvas(page).locator('g.lab-element').filter({ hasText: /Nested\s*On\s*The\s*Canvas/ })
const ownBox = (page: Page, label: RegExp) => canvas(page).locator('g.lab-box').filter({ hasText: label }).first()
const lines = (page: Page) => canvas(page).locator('g.lab-line')
const previewed = (page: Page) => page.waitForResponse((response) => response.request().method() === 'POST'
  && new URL(response.url()).pathname.endsWith('/geometry/preview'))

type Box = { x: number; y: number; width: number; height: number }
const box = async (one: Locator): Promise<Box> => (await one.boundingBox())!
const encloses = (outer: Box, inner: Box) => outer.x <= inner.x && outer.y <= inner.y
  && outer.x + outer.width >= inner.x + inner.width && outer.y + outer.height >= inner.y + inner.height

/** Drag from the middle of *from* until the pointer is at *to*, in steps, and let go. */
const drag = async (page: Page, from: Box, to: { x: number; y: number }) => {
  await page.mouse.move(from.x + from.width / 2, from.y + from.height / 2)
  await page.mouse.down()
  await page.mouse.move(to.x, to.y, { steps: 12 })
  await page.mouse.up()
}

/** The child inside the parent, the parent's label above it at the top, no line, and nothing for Check layout to say
 * about the two: *alone*, nothing at all. */
const drawnAsPart = async (page: Page, alone: boolean) => {
  await expect(lines(page)).toHaveCount(0)
  await expect.poll(async () => encloses(await box(parent(page)), await box(child(page)))).toBe(true)
  const [outer, inner] = [await box(parent(page)), await box(child(page))]
  const words = (await parent(page).locator('text').filter({ hasText: /Architecture|Backend/ }).first().boundingBox())!
  expect(words.y).toBeLessThan(inner.y)
  expect(words.y - outer.y).toBeLessThan(40)
  await page.getByTestId('edit-check-layout').click()
  const marks = canvas(page).locator('.lab-breach-mark')
  if (alone) {
    await expect(page.getByTestId('edit-check-count')).toHaveText('0')
    await expect(marks).toHaveCount(0)
  } else {
    await expect(page.getByTestId('edit-check-count')).not.toHaveText('')
    await expect(marks.filter({ hasText: /Nested On The Canvas|connected elements overlap/ })).toHaveCount(0)
  }
  await page.getByTestId('edit-check-layout').click()
}

test('a part made on the canvas is drawn inside its container, and dropped back in is drawn there again unasked',
  async ({ page }) => {
    test.setTimeout(90_000)
    await page.addInitScript(() => window.localStorage.removeItem('arch.canvas.shapes-panel'))
    await page.goto(`/diagrams/${encodeURIComponent(diagram.id())}`)
    await page.getByTestId('diagram-edit').click()
    await expect(parent(page)).toBeVisible({ timeout: 30_000 })

    // Made from the canvas in Platform: an application component dropped from Shapes beside the parent.
    await page.getByTestId('shapes-toggle').click()
    const entry = page.getByTestId('shapes-panel').locator('.shapes__kind[data-kind="application-component"]')
    await entry.scrollIntoViewIfNeeded()
    const platform = await box(ownBox(page, /Platform/))
    const from = (await entry.boundingBox())!
    await page.mouse.move(from.x + 20, from.y + from.height / 2)
    await page.mouse.down()
    await page.mouse.move(platform.x + platform.width - 60, platform.y + platform.height - 20, { steps: 8 })
    await page.mouse.up()
    await page.getByLabel('Name').fill('Nested On The Canvas')
    let preview = previewed(page)
    await page.keyboard.press('Enter')
    expect((await preview).ok()).toBe(true)
    await expect(child(page)).toBeVisible()
    await page.getByTestId('shapes-toggle').click()
    // Stated as the box's content: a box the diagram owns lists what it holds.
    preview = previewed(page)
    await child(page).locator('.lab-grip').click({ button: 'right' })
    await page.getByRole('menuitem', { name: 'Nest in…' }).click()
    await page.getByRole('dialog', { name: 'nest' }).getByRole('option', { name: /Platform/ }).click()
    expect((await preview).ok()).toBe(true)
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/item1-before.png` })

    // Item 1: dropped on the parent, and made part of it by composition.
    const onto = await box(parent(page))
    await drag(page, await box(child(page)), { x: onto.x + onto.width / 2, y: onto.y + onto.height / 2 })
    const question = page.getByRole('dialog', { name: 'nest' })
    preview = previewed(page)
    await question.getByRole('menuitem', { name: /composition/i }).first().click()
    expect((await preview).ok()).toBe(true)
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/item1-after.png` })
    await drawnAsPart(page, true)
    const toTheModel = (await page.getByTestId('change-count').textContent())?.match(/\d+ to the model/)?.[0]

    // Item 2: moved into Elsewhere it is drawn there, and the relation as a line. (Dragged, a part stays in its
    // container, which grows to follow it.)
    preview = previewed(page)
    await child(page).locator('.lab-grip').click({ button: 'right' })
    await page.getByRole('menuitem', { name: 'Nest in…' }).click()
    await page.getByRole('dialog', { name: 'nest' }).getByRole('option', { name: /Elsewhere/ }).click()
    expect((await preview).ok()).toBe(true)
    await expect(lines(page)).toHaveCount(1)
    // Moved by the menu it stays where it was, and Elsewhere grows round it; dragged beside the other element there.
    const other = await box(shape(page, /GUI\s*Authoring\s*Tool/))
    await drag(page, await box(child(page)), { x: other.x - 140, y: other.y + other.height / 2 })
    await expect(lines(page)).toHaveCount(1)
    await expect.poll(async () => encloses(await box(parent(page)), await box(child(page)))).toBe(false)
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/item2-moved-out.png` })

    // The parent made taller by its bottom handle (Elsewhere sits beside it), and the part dropped back on it.
    await parent(page).locator('.lab-grip').first().click()
    const before = await box(parent(page))
    await page.mouse.move(before.x + before.width / 2, before.y + before.height - 1)
    await page.mouse.down()
    await page.mouse.move(before.x + before.width / 2, before.y + before.height + 100, { steps: 6 })
    await page.mouse.up()
    await expect.poll(async () => (await box(parent(page))).height).toBeGreaterThan(before.height + 50)
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/item2-moved-out-and-enlarged.png` })
    const enlarged = await box(parent(page))
    preview = previewed(page)
    await drag(page, await box(child(page)), { x: enlarged.x + enlarged.width / 2, y: enlarged.y + enlarged.height / 2 })
    await expect(page.getByText(/cannot hold/)).toHaveCount(0)
    await expect(question).toHaveCount(0)
    expect((await preview).ok()).toBe(true)
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/item2-dropped-back-in.png` })
    // Elsewhere keeps the extent it grew to round the part, which Platform now meets: its own finding, not the pair's.
    await drawnAsPart(page, false)
    // No relation made: the model changes are the ones made before.
    expect((await page.getByTestId('change-count').textContent())?.match(/\d+ to the model/)?.[0]).toBe(toTheModel)
    await page.getByRole('button', { name: /Done/ }).click()
  })
