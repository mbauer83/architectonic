import { type APIRequestContext, type Locator, type Page } from '@playwright/test'

import { test, expect } from './coverage-fixture'

/**
 * A relation is selectable wherever a diagram draws one, on the diagram page and in its portable file alike, and
 * both show what it holds: a data-type association's label and each end's role and multiplicity, an activity flow
 * and a decision's arm with its condition, a standalone C4 relation's label. The page's keyboard reaches a relation
 * from its element with R, as the file's does.
 *
 * Over diagrams of its own, made here and removed after, exported through the diagram page's download menu.
 *
 * @verifies REQ@1796731524.nf1tXf0  export a diagram that reads without a backend
 */

const RUN = Date.now().toString(36)
const made = { entities: [] as string[], diagrams: [] as string[] }
const ids: Record<string, string> = {}

const diagram = async (request: APIRequestContext, data: Record<string, unknown>): Promise<string> => {
  const answer = await request.post('/api/diagrams', {
    data: { entity_ids: [], connection_ids: [], dry_run: false, ...data },
  })
  expect((await answer.json() as { wrote: boolean }).wrote, await answer.text()).toBe(true)
  const id = (await answer.json() as { artifact_id: string }).artifact_id
  made.diagrams.push(id)
  return id
}

const entity = async (request: APIRequestContext, name: string): Promise<string> => {
  const answer = await request.post('/api/entities', { data: {
    artifact_type: 'application-component', name: `${name} ${RUN}`, dry_run: false,
  } })
  expect((await answer.json() as { wrote: boolean }).wrote, await answer.text()).toBe(true)
  const id = (await answer.json() as { artifact_id: string }).artifact_id
  made.entities.push(id)
  return id
}

const link = (conn_type: string, source: string, target: string, extra: Record<string, string> = {}) =>
  ({ id: `${conn_type}-${source}-${target}`.replace(/[^A-Za-z0-9-]/g, '-'), conn_type, source, target, ...extra })

test.beforeAll(async ({ request }) => {
  const [order, customer] = [`CLF@1790000000.${RUN}o.order`, `CLF@1790000000.${RUN}c.customer`]
  const classifier = { classifier_kind: 'class', internal_consistency_criteria: [], external_consistency_criteria: [] }
  ids.datatype = await diagram(request, { diagram_type: 'datatype', name: `Purchases ${RUN}`, diagram_entities: {
    classifier: [{ id: order, label: 'Order', ...classifier }, { id: customer, label: 'Customer', ...classifier }],
    _connections: [{ ...link('dt-association', customer, order, {
      label: 'places', src_role: 'buyer', src_multiplicity: '1', tgt_role: 'orders', tgt_multiplicity: '0..*',
      note: 'Kept per order.',
    }), tgt_navigable: true }],
  } })
  ids.activity = await diagram(request, { diagram_type: 'activity', name: `Fulfilment ${RUN}`, diagram_entities: {
    swimlane: [{ id: 'desk', label: 'Desk' }],
    action: [{ id: 'pick', label: 'Pick' }, { id: 'pack', label: 'Pack' }, { id: 'ship', label: 'Ship' }],
    decision: [{ id: 'd1', condition: 'In stock?', then_label: 'yes', else_label: 'no' }],
    _connections: [
      link('step-flow', 'pick', 'd1'), link('step-then', 'd1', 'pack'), link('step-else', 'd1', 'ship'),
      ...['pick', 'pack', 'ship', 'd1'].map((step) => link('step-in-lane', step, 'desk')),
    ],
  } })
  ids.c4 = await diagram(request, { diagram_type: 'c4-container', name: `Shop ${RUN}`, diagram_entities: {
    'software-system': [{ id: 'sys', label: 'Shop', scope: true }],
    container: [{ id: 'web', label: 'Web' }, { id: 'db', label: 'Store' }],
    _connections: [{ id: 'r1', source: 'web', target: 'db', label: 'reads and writes' }],
  } })
  const [intake, ledger] = [await entity(request, 'Intake'), await entity(request, 'Ledger')]
  const relation = { source_entity: intake, connection_type: 'archimate-serving', target_entity: ledger }
  // An element just written reaches the write path's index a moment later: asked as a dry run until it has.
  await expect.poll(async () => (await request.post('/api/connections', { data: { ...relation, dry_run: true } })).ok())
    .toBe(true)
  expect((await request.post('/api/connections', { data: { ...relation, dry_run: false } })).ok()).toBe(true)
  ids.view = await diagram(request, {
    diagram_type: 'archimate-application', name: `Orders ${RUN}`, entity_ids: [intake, ledger],
    connection_ids: [`${intake}---${ledger}@@archimate-serving`],
  })
})

test.afterAll(async ({ request }) => {
  for (const id of made.diagrams) await request.delete(`/api/diagrams/${encodeURIComponent(id)}?dry_run=false`)
  for (const id of made.entities) {
    await expect.poll(async () => (await request.delete(`/api/entities/${encodeURIComponent(id)}?dry_run=false`)).ok(),
      { timeout: 30_000 }).toBe(true)
  }
})

/** The diagram page, with its picture drawn and mapped. */
const onPage = async (page: Page, id: string): Promise<void> => {
  await page.goto(`/diagrams/${encodeURIComponent(id)}`)
  await expect(page.locator('.svg-wrap svg')).toBeVisible({ timeout: 30_000 })
  await expect.poll(() => page.locator('.svg-wrap [data-reading-stop]').count()).toBeGreaterThan(1)
}

/** The diagram's portable file, made from its page's download menu and opened from disk. */
const opened = async (page: Page, id: string, path: string): Promise<Page> => {
  await page.getByRole('button', { name: 'Download', exact: true }).click()
  const [download] = await Promise.all([
    page.waitForEvent('download'),
    page.getByRole('button', { name: 'Portable file (HTML)' }).click(),
  ])
  await download.saveAs(path)
  const file = await page.context().newPage()
  await file.goto(`file://${path}`)
  await expect.poll(() => file.locator('[data-reading-stop]').count()).toBeGreaterThan(1)
  return file
}

/** Press the middle of *drawn*, a stroke, on screen. */
const pressMiddleOf = async (on: Page, drawn: Locator): Promise<void> => {
  const [x, y] = await drawn.evaluate((stroke) => {
    const geometry = stroke as SVGGeometryElement
    const at = geometry.getPointAtLength(geometry.getTotalLength() / 2)
    const { a, b, c, d, e, f } = geometry.getScreenCTM()!
    return [a * at.x + c * at.y + e, b * at.x + d * at.y + f]
  })
  await on.mouse.click(x, y)
}

/** The page's panel for a selected relation. */
const pagePanel = (page: Page): Locator => page.locator('.ent-det', { has: page.locator('.conn-flow') })

/** What a panel lists of the line, heading and words in turn. */
const factsOf = (facts: Locator): Promise<string[]> => facts.locator('dt, dd').allTextContents()

test('a data-type association is selected on the page and in the file, with what its line states', async (
  { page }, testInfo,
) => {
  const stated = [
    'Description', 'Kept per order.', 'Label', 'places', 'At Customer', 'buyer · 1', 'At Order', 'orders · 0..*',
    'Navigability', 'Navigable towards Order only',
  ]
  await onPage(page, ids.datatype)
  await pressMiddleOf(page, page.locator('.svg-wrap g.link path').first())
  await expect(pagePanel(page).locator('.det-name')).toHaveText('association')
  await expect(pagePanel(page).locator('.conn-flow')).toHaveText('Customer → Order')
  expect(await factsOf(page.getByTestId('relation-line-facts'))).toEqual(stated)
  await page.screenshot({ path: testInfo.outputPath('page-datatype.png') })

  const file = await opened(page, ids.datatype, testInfo.outputPath('datatype.html'))
  await pressMiddleOf(file, file.locator('#pr-picture g.link path').first())
  const read = file.getByTestId('reader-relation')
  await expect(read.locator('h2')).toHaveText('association')
  expect(await factsOf(read)).toEqual(stated)
  await file.screenshot({ path: testInfo.outputPath('file-datatype.png') })
})

test('an activity\'s arm and flow are selected on the page and in the file; reading by flow goes on', async (
  { page }, testInfo,
) => {
  await onPage(page, ids.activity)
  await page.locator('.svg-wrap g[data-flow-line] text', { hasText: 'yes' }).first().click({ force: true })
  await expect(pagePanel(page).locator('.det-name')).toHaveText('step-then')
  await expect(pagePanel(page).locator('.conn-flow')).toHaveText('In stock? → Pack')
  expect(await factsOf(page.getByTestId('relation-line-facts'))).toEqual(['Label', 'yes'])
  await expect(page.locator('.svg-wrap .svg-conn-selected')).toHaveCount(1)
  await page.screenshot({ path: testInfo.outputPath('page-activity.png') })

  // A step selected after it reads what it leads to, as before.
  await page.locator('.svg-wrap [data-reading-stop][aria-label^="Pick, "]').click({ force: true })
  await expect(pagePanel(page)).toHaveCount(0)
  await expect(page.getByTestId('reader-drawn')).toContainText('In stock?')

  const file = await opened(page, ids.activity, testInfo.outputPath('activity.html'))
  await pressMiddleOf(file, file.locator('#pr-picture [data-conn-id] line[style*="stroke-width:1"]').first())
  await expect(file.getByTestId('reader-relation').locator('h2')).toHaveText(/^step-/)
  await file.screenshot({ path: testInfo.outputPath('file-activity.png') })
})

test('a standalone C4 relation is selected on the page and in the file, with its label', async ({ page }, testInfo) => {
  await onPage(page, ids.c4)
  await pressMiddleOf(page, page.locator('.svg-wrap g.link path').first())
  await expect(pagePanel(page).locator('.det-name')).toHaveText('c4-uses')
  await expect(pagePanel(page).locator('.conn-flow')).toHaveText('Web → Store')
  expect(await factsOf(page.getByTestId('relation-line-facts'))).toEqual(['Label', 'reads and writes'])
  await page.screenshot({ path: testInfo.outputPath('page-c4.png') })

  const file = await opened(page, ids.c4, testInfo.outputPath('c4.html'))
  await expect(file.locator('[data-reading-stop][aria-label^="Web, "]')).toHaveCount(1)
  await pressMiddleOf(file, file.locator('#pr-picture g.link path').first())
  const read = file.getByTestId('reader-relation')
  await expect(read.locator('h2')).toHaveText('c4-uses')
  expect(await factsOf(read)).toEqual(['Label', 'reads and writes'])
  await file.screenshot({ path: testInfo.outputPath('file-c4.png') })
})

test('the page\'s keyboard reaches a relation from its element with R, and Enter, F and Esc answer it', async (
  { page }, testInfo,
) => {
  await onPage(page, ids.view)
  const intake = page.locator(`.svg-wrap [data-reading-stop][aria-label^="Intake ${RUN}, "]`)
  await intake.focus()
  await page.keyboard.press('r')
  const stop = page.locator('.svg-wrap [data-reading-relation]:focus')
  await expect(stop).toHaveAttribute('aria-label', `serving, Ledger ${RUN}, 1 of 1`)
  await page.keyboard.press('Enter')
  await expect(pagePanel(page).locator('.conn-flow')).toHaveText(`Intake ${RUN} → Ledger ${RUN}`)
  await expect(page.locator('.svg-wrap .svg-conn-selected')).toHaveCount(1)
  await page.keyboard.press('f')
  await page.screenshot({ path: testInfo.outputPath('page-keyboard.png') })
  // Esc returns to the element the relation was reached from; pressed there, it clears the selection.
  await page.keyboard.press('Escape')
  await expect(intake).toBeFocused()
  await page.keyboard.press('Escape')
  await expect(pagePanel(page)).toHaveCount(0)
  await expect(page.locator('.svg-wrap .svg-conn-selected')).toHaveCount(0)
})

test('a data-type relation reached with R is announced by its words, on the page and in the file', async (
  { page }, testInfo,
) => {
  await onPage(page, ids.datatype)
  await page.locator('.svg-wrap [data-reading-stop][aria-label^="Customer, "]').focus()
  await page.keyboard.press('r')
  await expect(page.locator('.svg-wrap [data-reading-relation]:focus'))
    .toHaveAttribute('aria-label', 'association, Order, 1 of 1')

  const file = await opened(page, ids.datatype, testInfo.outputPath('datatype-keyboard.html'))
  await file.locator('[data-reading-stop][aria-label^="Customer, "]').focus()
  await file.keyboard.press('r')
  await expect(file.locator('[data-reading-relation]:focus')).toHaveAttribute('aria-label', 'association, Order, 1 of 1')
})
