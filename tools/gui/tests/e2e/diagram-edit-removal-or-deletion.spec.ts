/**
 * @verifies REQ@1795678685.0iGUiHR  edit a diagram on its canvas
 *
 * On a canvas, removing something removes only the drawing; deleting it from the model is a separate,
 * explicit choice that names what else draws it first (B201, owner's rule of 2026-12-08). A line's menu
 * removes it from the diagram — as the Delete key does — or deletes its relation from the model at Save,
 * which takes it out of every other diagram drawing it; an element's confirmation names the other diagrams
 * that draw it, and a selection of several is asked about as one.
 *
 * In the browser because the choices cross the canvas, the content editor that owns the menus, the page
 * that owns the keys and Save, and the confirmation reads the deletion's own dry run from the server. Over
 * a small model and two diagrams of its own, made here: the self-model's diagrams are drawn by hand, and a
 * picture drawn by hand does not take a change to what it draws.
 */
import { expect, test, type APIRequestContext, type Locator, type Page } from '@playwright/test'

const made = { elements: [] as string[], diagrams: [] as string[] }
/** Type and name are unique across a repository, and a run may follow another over the same one. */
const RUN = Date.now().toString(36)
let edited = ''
let other = ''
const OTHER_NAME = `Ledgers elsewhere ${RUN}`
let serving = ''
let flowing = ''

const element = async (request: APIRequestContext, name: string): Promise<string> => {
  const answer = await request.post('/api/entities', { data: {
    artifact_type: 'application-component', name: `${name} ${RUN}`, dry_run: false,
  } })
  expect((await answer.json() as { wrote: boolean }).wrote, await answer.text()).toBe(true)
  const id = (await answer.json() as { artifact_id: string }).artifact_id
  made.elements.push(id)
  return id
}

const relation = async (request: APIRequestContext, source: string, type: string, target: string) => {
  const data = { source_entity: source, connection_type: type, target_entity: target }
  // An element just written reaches the write path's index a moment later: asked as a dry run until it has.
  await expect.poll(async () => (await request.post('/api/connections', { data: { ...data, dry_run: true } })).ok())
    .toBe(true)
  const answer = await request.post('/api/connections', { data: { ...data, dry_run: false } })
  expect(answer.ok(), await answer.text()).toBe(true)
  return `${source}---${target}@@${type}`
}

const diagram = async (request: APIRequestContext, name: string, entity_ids: string[], connection_ids: string[]) => {
  const answer = await request.post('/api/diagrams', { data: {
    diagram_type: 'archimate-application', name, entity_ids, connection_ids, dry_run: false,
  } })
  expect(answer.ok(), await answer.text()).toBe(true)
  const id = (await answer.json() as { artifact_id: string }).artifact_id
  made.diagrams.push(id)
  return id
}

const aliasOf = (id: string) => `APP_${id.split('.')[1]}`

test.beforeAll(async ({ request }) => {
  const [alpha, beta, gamma] = [
    await element(request, 'Ledger Alpha'), await element(request, 'Ledger Beta'), await element(request, 'Ledger Gamma'),
  ]
  serving = await relation(request, alpha, 'archimate-serving', beta)
  flowing = await relation(request, beta, 'archimate-association', gamma)
  const third = await relation(request, alpha, 'archimate-serving', gamma)
  edited = await diagram(request, `Ledgers ${RUN}`, [alpha, beta, gamma], [serving, flowing, third])
  other = await diagram(request, OTHER_NAME, [alpha, beta], [serving])
})

/**
 * Everything made here goes, the elements as well as the diagrams: they are ungrouped, and an element left
 * behind is one more in "Uncategorized" for every spec that runs after this one over the same repository.
 * In the order made, so each element's relations leave with the element that owns them before the next is
 * asked; each deletion is asked until the index has caught up with the one before it.
 */
test.afterAll(async ({ request }) => {
  for (const id of made.diagrams) await request.delete(`/api/diagrams/${encodeURIComponent(id)}?dry_run=false`)
  for (const id of made.elements) {
    await expect.poll(async () => (await request.delete(`/api/entities/${encodeURIComponent(id)}?dry_run=false`)).ok(),
      { timeout: 30_000 }).toBe(true)
  }
})

const open = async (page: Page): Promise<Locator> => {
  await page.goto(`/diagrams/${encodeURIComponent(edited)}`)
  await page.getByTestId('diagram-edit').click()
  const canvas = page.getByTestId('layout-lab-canvas')
  await expect(canvas.locator('g.lab-element').first()).toBeVisible({ timeout: 30_000 })
  return canvas
}

/** The line drawing *relation*, by its place on the picture as the server reads it now. */
const lineOf = async (page: Page, canvas: Locator, relation: string): Promise<Locator> => {
  const drawn = await (await page.request.get(`/api/diagrams/${encodeURIComponent(edited)}/layout/geometry`)).json() as
    { relations: { index: number; key?: string }[] }
  const [ends, type] = relation.split('@@')
  const stable = `${ends.split('---').map((id) => id.split('.').slice(0, 2).join('.')).join('---')}@@${type}`
  const found = drawn.relations.find((one) => one.key === stable)
  if (!found) throw new Error(`the diagram does not draw ${stable}`)
  return canvas.locator(`g.lab-line[data-relation="${found.index}"] .lab-line-hit`)
}

type XY = [number, number]

/** The middle of a line's longest run, on screen: a place to press it (as `diagram-edit-lines` finds one). */
const middleOf = async (canvas: Locator, band: Locator): Promise<XY> => {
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

/** A line selected by a press on it; with *menu*, its menu opened. */
const pressLine = async (page: Page, canvas: Locator, band: Locator, menu = true) => {
  const [x, y] = await middleOf(canvas, band)
  await page.mouse.click(x, y)
  if (menu) {
    await page.mouse.click(x, y, { button: 'right' })
    await expect(page.getByRole('menuitem', { name: /^Edit relation/ })).toBeVisible()
  }
}

test('a line is taken off the diagram from its menu or by Delete, and the model keeps its relation', async ({ page }) => {
  const canvas = await open(page)
  const lines = canvas.locator('g.lab-line[data-relation]')
  await expect(lines).toHaveCount(3)

  await pressLine(page, canvas, await lineOf(page, canvas, serving))
  await page.getByRole('menuitem', { name: /^Remove from diagram/ }).click()
  await expect(lines).toHaveCount(2)

  await pressLine(page, canvas, lines.first().locator('.lab-line-hit'), false)
  await page.keyboard.press('Delete')
  await expect(lines).toHaveCount(1)

  await page.getByTestId('change-count').click()
  await expect(page.getByTestId('change-list')).toContainText('Removed from the diagram')
  await expect(page.getByTestId('change-list')).toContainText('it stays in the model')
  await expect(page.getByTestId('change-list')).not.toContainText('Delete from model')
})

test('deleting a relation from the model names the other diagrams that draw it, and Save takes it out of them',
  async ({ page }) => {
    const canvas = await open(page)
    await pressLine(page, canvas, await lineOf(page, canvas, serving))
    await page.getByRole('menuitem', { name: /^Delete from model/ }).click()
    const named = page.getByTestId('line-delete-diagrams')
    await expect(named).toContainText('also taken out of these diagrams')
    await expect(named.locator('xpath=following-sibling::ul[1]')).toHaveText(OTHER_NAME)
    await page.getByRole('button', { name: 'Delete from model', exact: true }).click()
    await expect(canvas.locator('g.lab-line[data-relation]')).toHaveCount(2)

    await page.getByTestId('change-count').click()
    await expect(page.getByTestId('change-list')).toContainText('Delete from model')
    await page.getByTestId('edit-save').click()
    // A save that changes the model asks first.
    await page.getByRole('button', { name: 'Confirm and save' }).click()
    await expect(page.getByTestId('change-count')).toHaveText('No changes', { timeout: 30_000 })

    // What the save wrote reaches the index a moment after it answers.
    const [alpha] = made.elements
    const stable = (id: string) => id.split('@@')[0].split('---').map((end) => end.split('.').slice(0, 2).join('.')).join('---')
    await expect.poll(async () => {
      const held = await (await page.request.get(`/api/connections?entity_id=${encodeURIComponent(alpha)}`)).json() as
        { items: { artifact_id: string }[] }
      return held.items.map((one) => stable(one.artifact_id))
    }).toEqual([expect.not.stringContaining(stable(serving).split('---')[1])])
    await expect.poll(async () => {
      const kept = await (await page.request.get(`/api/diagrams/${encodeURIComponent(other)}`)).json() as
        { entity_ids_used?: string[]; connection_ids_used?: string[] }
      return [kept.connection_ids_used ?? [], kept.entity_ids_used?.length]
    }).toEqual([[], 2])
  })

test('an element\'s deletion names the other diagrams that draw it, and a selection is asked about as one',
  async ({ page }) => {
    const canvas = await open(page)
    const [alpha, beta] = made.elements
    const first = canvas.locator(`g.lab-element[data-alias="${aliasOf(alpha)}"] .lab-grip`)
    await first.click({ button: 'right' })
    await page.getByRole('menuitem', { name: /^Delete from model/ }).click()
    const drawn = page.getByTestId('delete-diagrams-holding')
    await expect(drawn).toContainText('while other diagrams draw it')
    await expect(drawn.locator('xpath=following-sibling::ul[1]')).toHaveText(OTHER_NAME)
    await page.getByRole('button', { name: 'Cancel' }).click()

    const second = canvas.locator(`g.lab-element[data-alias="${aliasOf(beta)}"] .lab-grip`)
    await first.click()
    await second.click({ modifiers: ['Shift'] })
    await second.click({ button: 'right' })
    await page.getByRole('menuitem', { name: /^Delete from model/ }).click()
    await expect(page.getByRole('heading', { name: /these 2 elements/ })).toBeVisible()
    await expect(page.getByTestId('delete-relations-going')).toContainText('Their relations go with them')
    await expect(page.getByTestId('delete-diagrams-holding').locator('xpath=following-sibling::ul[1]'))
      .toContainText(`Ledger Beta ${RUN}: ${OTHER_NAME}`)
    await page.getByRole('button', { name: 'Cancel' }).click()
    await expect(page.getByTestId('change-count')).toHaveText('No changes')
  })
