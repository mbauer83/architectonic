/**
 * @verifies REQ@1795678685.0iGUiHR  edit a diagram on its canvas
 *
 * Removing both ends of a labelled relation from a diagram, and saving, takes the relation's label off the
 * diagram with it. The save used to be refused: the relation left the diagram and its label stayed, naming a
 * relation the diagram no longer draws (`E410 … dangling override`).
 *
 * In the browser because the refusal reached the reader through the canvas's own save (`PUT /api/diagrams/{id}`
 * with a model change in it), after the change list was confirmed. Over a small model and a diagram of its own,
 * made here and removed after: two pairs of elements, each related, one relation labelled on the diagram.
 */
import { expect, test, type APIRequestContext, type Locator, type Page } from '@playwright/test'

const SHOTS = process.env.E2E_SHOTS
const made = { elements: [] as string[], diagrams: [] as string[] }
/** Type and name are unique across a repository, and a run may follow another over the same one. */
const RUN = Date.now().toString(36)
const LABEL = `hands over orders ${RUN}`
let diagram = ''
let plain = ''
const ids: Record<string, string> = {}

const element = async (request: APIRequestContext, name: string): Promise<string> => {
  const answer = await request.post('/api/entities', { data: {
    artifact_type: 'application-component', name: `${name} ${RUN}`, dry_run: false,
  } })
  expect((await answer.json() as { wrote: boolean }).wrote, await answer.text()).toBe(true)
  const id = (await answer.json() as { artifact_id: string }).artifact_id
  made.elements.push(id)
  return id
}

const relation = async (request: APIRequestContext, source: string, target: string) => {
  const data = { source_entity: source, connection_type: 'archimate-serving', target_entity: target }
  // An element just written reaches the write path's index a moment later: asked as a dry run until it has.
  await expect.poll(async () => (await request.post('/api/connections', { data: { ...data, dry_run: true } })).ok())
    .toBe(true)
  const answer = await request.post('/api/connections', { data: { ...data, dry_run: false } })
  expect(answer.ok(), await answer.text()).toBe(true)
  return `${source}---${target}@@archimate-serving`
}

test.beforeAll(async ({ request }) => {
  for (const name of ['Intake', 'Ledger', 'Archive', 'Report']) ids[name] = await element(request, name)
  const labelled = await relation(request, ids.Intake, ids.Ledger)
  plain = await relation(request, ids.Archive, ids.Report)
  const answer = await request.post('/api/diagrams', { data: {
    diagram_type: 'archimate-application', name: `Orders ${RUN}`, entity_ids: Object.values(ids),
    connection_ids: [labelled, plain], dry_run: false,
  } })
  expect(answer.ok(), await answer.text()).toBe(true)
  diagram = (await answer.json() as { artifact_id: string }).artifact_id
  made.diagrams.push(diagram)
  const label = await request.put(
    `/api/diagrams/${encodeURIComponent(diagram)}/edges/${encodeURIComponent(labelled)}/label`,
    { data: { label: LABEL, dry_run: false } },
  )
  expect((await label.json() as { wrote: boolean }).wrote, await label.text()).toBe(true)
})

/** Everything made here goes, in the order made, each deletion asked until the index has caught up. */
test.afterAll(async ({ request }) => {
  for (const id of made.diagrams) await request.delete(`/api/diagrams/${encodeURIComponent(id)}?dry_run=false`)
  for (const id of made.elements) {
    await expect.poll(async () => (await request.delete(`/api/entities/${encodeURIComponent(id)}?dry_run=false`)).ok(),
      { timeout: 30_000 }).toBe(true)
  }
})

const aliasOf = (id: string) => `APP_${id.split('.')[1]}`
const grip = (canvas: Locator, name: string) => canvas.locator(`g.lab-element[data-alias="${aliasOf(ids[name])}"] .lab-grip`)
const stored = async (page: Page) =>
  (await (await page.request.get(`/api/diagrams/${encodeURIComponent(diagram)}`)).json()) as
    { puml_source: string; entity_ids_used: string[]; connection_ids_used: string[] }

type XY = [number, number]

/** The middle of the longest run of the line drawing *relation*, on screen (as `diagram-edit-lines` finds one). */
const middleOfLine = async (page: Page, canvas: Locator, relation: string): Promise<XY> => {
  const drawn = await (await page.request.get(`/api/diagrams/${encodeURIComponent(diagram)}/layout/geometry`)).json() as
    { relations: { index: number; key?: string }[] }
  const [ends, type] = relation.split('@@')
  const stable = `${ends.split('---').map((id) => id.split('.').slice(0, 2).join('.')).join('---')}@@${type}`
  const found = drawn.relations.find((one) => one.key === stable)
  if (!found) throw new Error(`the diagram does not draw ${stable}`)
  const band = canvas.locator(`g.lab-line[data-relation="${found.index}"] .lab-line-hit`)
  const course = ((await band.getAttribute('points')) ?? '').split(' ').filter(Boolean)
    .map((pair) => pair.split(',').map(Number) as XY)
  const runs = course.slice(1).map((end, index) => [course[index], end] as const)
  const length = ([a, b]: readonly [XY, XY]) => Math.hypot(b[0] - a[0], b[1] - a[1])
  const [a, b] = runs.reduce((best, one) => (length(one) > length(best) ? one : best))
  return canvas.evaluate((svg, at) => {
    const point = new DOMPoint(at[0], at[1]).matrixTransform((svg as SVGSVGElement).getScreenCTM() ?? undefined)
    return [point.x, point.y] as XY
  }, [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2] as XY)
}

test('removing both ends of a labelled relation saves, and the label leaves with the relation', async ({ page }) => {
  expect((await stored(page)).puml_source).toContain(LABEL)
  await page.goto(`/diagrams/${encodeURIComponent(diagram)}`)
  await page.getByTestId('diagram-edit').click()
  const canvas = page.getByTestId('layout-lab-canvas')
  await expect(grip(canvas, 'Intake')).toBeVisible({ timeout: 30_000 })

  // The other relation's description, edited in the same session: a model change, so Save asks first.
  const [x, y] = await middleOfLine(page, canvas, plain)
  await page.mouse.click(x, y)
  await page.mouse.click(x, y, { button: 'right' })
  await page.getByRole('menuitem', { name: /^Edit relation/ }).click()
  const form = page.getByRole('dialog', { name: 'relation' })
  await form.getByLabel('Description', { exact: true }).fill(`Archive feeds the report ${RUN}.`)
  await form.getByRole('button', { name: 'Keep relationship' }).click()
  await expect(form).toHaveCount(0)

  await grip(canvas, 'Intake').click()
  await grip(canvas, 'Ledger').click({ modifiers: ['Shift'] })
  await page.keyboard.press('Delete')
  await expect(grip(canvas, 'Intake')).toHaveCount(0)
  await expect(grip(canvas, 'Ledger')).toHaveCount(0)

  const saved = page.waitForResponse((response) => response.request().method() === 'PUT'
    && response.url().endsWith(`/api/diagrams/${encodeURIComponent(diagram)}`))
  await page.getByTestId('edit-save').click()
  const list = page.getByTestId('change-list')
  await expect(list).toContainText('it stays in the model')
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/u32-1-change-list.png` })
  await page.getByRole('button', { name: 'Confirm and save' }).click()
  const answer = await saved
  expect(answer.status(), await answer.text()).toBe(200)
  await expect(page.getByTestId('change-count')).toHaveText('No changes', { timeout: 30_000 })
  await expect(page.getByTestId('save-outcome')).toBeVisible()
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/u32-2-saved-in-the-editor.png` })

  const after = await stored(page)
  expect(after.puml_source).not.toContain(LABEL)
  expect(after.entity_ids_used.map((id) => id.split('.').slice(0, 2).join('.')).sort())
    .toEqual([ids.Archive, ids.Report].map((id) => id.split('.').slice(0, 2).join('.')).sort())
  expect(after.connection_ids_used).toHaveLength(1)

  await page.goto(`/diagrams/${encodeURIComponent(diagram)}`)
  await expect(page.getByTestId('diagram-edit')).toBeVisible({ timeout: 30_000 })
  await expect(page.getByText('Rendering SVG…')).toHaveCount(0, { timeout: 30_000 })
  await expect(page.getByText(`Archive ${RUN}`).first()).toBeVisible()
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/u32-3-saved-diagram.png` })
})
