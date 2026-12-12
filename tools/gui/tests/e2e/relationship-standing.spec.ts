import { type APIRequestContext, type Page } from '@playwright/test'

import { test, expect } from './coverage-fixture'

/**
 * A derived relationship says that it is one wherever relationships are listed or chosen.
 *
 * The fixture is the spec's own: two application components, one composing the other (a direct
 * relationship) and serving it (a derived one the ontology lets a model store), and a diagram that
 * draws both elements and only the composition. So the element's page lists one of each, the
 * relationship editor offers and marks the derived type, and the Reading panel lists the serving as
 * in the model and not drawn. What is marked is read against what the server classifies, never
 * against a count of the model's relationships.
 */

const RUN = Date.now().toString(36)
const made = { elements: [] as string[], diagram: '' }
let whole = ''
let part = ''

const written = async (request: APIRequestContext, path: string, data: Record<string, unknown>): Promise<string> => {
  let text = ''
  // An element just written reaches the write path's index a moment later: asked until it has.
  await expect.poll(async () => {
    const answer = await request.post(path, { data: { ...data, dry_run: false } })
    text = await answer.text()
    return answer.ok() && (JSON.parse(text) as { wrote: boolean }).wrote
  }, { message: text, timeout: 30_000 }).toBe(true)
  return (JSON.parse(text) as { artifact_id: string }).artifact_id
}

test.beforeAll(async ({ request }) => {
  const element = async (name: string) => {
    const id = await written(request, '/api/entities', { artifact_type: 'application-component', name: `${name} ${RUN}` })
    made.elements.push(id)
    return id
  }
  whole = await element('Standing whole')
  part = await element('Standing part')
  const relation = (type: string) =>
    written(request, '/api/connections', { source_entity: whole, connection_type: type, target_entity: part })
  const composition = await relation('archimate-composition')
  await relation('archimate-serving')
  made.diagram = await written(request, '/api/diagrams', {
    diagram_type: 'archimate-application', name: `Standing ${RUN}`, entity_ids: [whole, part],
    connection_ids: [composition],
  })
})

test.afterAll(async ({ request }) => {
  if (made.diagram) await request.delete(`/api/diagrams/${encodeURIComponent(made.diagram)}?dry_run=false`)
  for (const id of made.elements) {
    await expect.poll(async () => (await request.delete(`/api/entities/${encodeURIComponent(id)}?dry_run=false`)).ok(),
      { timeout: 30_000 }).toBe(true)
  }
})

const outgoingTo = (page: Page) => page.locator('.conn-panel')
  .filter({ has: page.getByRole('heading', { name: 'Outgoing connections', exact: true }) })
  .locator('.type-group').filter({ has: page.locator('.group-type-badge', { hasText: /^application-component$/ }) })

test('an element\'s page marks the derived relationship and leaves the direct one unmarked', async ({ page }) => {
  await page.goto(`/entities/${encodeURIComponent(whole)}`)
  const rows = outgoingTo(page).locator('.conn-item')
  const row = (type: string) => rows.filter({ has: page.locator('.conn-type-badge', { hasText: type }) })

  await expect(row('serving')).toBeVisible()
  await expect(row('serving').getByTestId('derived-mark')).toBeVisible()
  await expect(row('composition')).toBeVisible()
  await expect(row('composition').getByTestId('derived-mark')).toHaveCount(0)
  await page.screenshot({ path: test.info().outputPath('entity-connections.png'), fullPage: true })

  // Selected for editing, the relationship says what the mark means.
  await row('serving').locator('button[title="Edit relationship"]').click()
  await expect(page.getByTestId('connection-edit-standing')).toContainText('derives this relationship')
  await page.screenshot({ path: test.info().outputPath('connection-editor.png'), fullPage: true })
})

test('the relationship editor marks a derived type it offers and shows the ones a model does not store', async ({ page }) => {
  await page.goto(`/entities/${encodeURIComponent(whole)}`)
  const group = outgoingTo(page)
  await group.locator('button[title="Add connection"]').click()
  const select = group.locator('.conn-type-select')

  await expect(select.locator('option', { hasText: 'serving (derived)' })).toHaveCount(1)
  await expect(select.locator('option', { hasText: /^\s*composition\s*$/ })).toHaveCount(1)
  await select.selectOption('archimate-serving')
  await expect(group.getByTestId('connection-type-derived')).toBeVisible()

  // What the pair answers as derived and not storable is shown with its reason, never offered.
  const pair = await (await page.request.get(
    '/api/ontology/pairs?source_type=application-component&target_type=application-component')).json() as {
    derivation: { derived: { connection_type: string; storable: boolean }[] }
  }
  const refused = pair.derivation.derived.filter((entry) => !entry.storable)
  const shown = group.getByTestId('connection-types-refused')
  if (refused.length === 0) {
    await expect(shown).toHaveCount(0)
  } else {
    await shown.locator('summary').click()
    for (const entry of refused) {
      await expect(shown).toContainText(entry.connection_type.replace('archimate-', ''))
      await expect(select.locator(`option[value="${entry.connection_type}"]`)).toHaveCount(0)
    }
    await expect(shown).toContainText('not stored in the model')
  }
  await page.screenshot({ path: test.info().outputPath('type-list.png'), fullPage: true })
})

test('the Reading panel marks a derived relationship among those the diagram does not draw', async ({ page }) => {
  await page.goto(`/diagrams/${encodeURIComponent(made.diagram)}`)
  await expect(page.locator('.svg-wrap svg')).toBeVisible({ timeout: 20_000 })
  // The composition is drawn as the part inside the whole, so the part is the element in reach of a click.
  await page.locator(`.svg-wrap [data-entity-id="${part}"]`).first().click()
  await expect(page.getByTestId('diagram-reader')).toBeVisible()

  const notDrawn = page.getByTestId('reader-not-drawn')
  await notDrawn.locator('summary').click()
  const serving = notDrawn.locator('.ent-item').filter({ hasText: /serv/i })
  await expect(serving).toBeVisible()
  await expect(serving.getByTestId('derived-mark')).toBeVisible()
  await page.screenshot({ path: test.info().outputPath('reading-panel.png'), fullPage: true })
})
