import { type APIRequestContext, type Locator, type Page } from '@playwright/test'

import { test, expect } from './coverage-fixture'

/**
 * A relation selected in a portable file reads as it does on the diagram page: a press on its line or its label
 * selects it, and the panel shows its type, both ends by name, its description and its diagram label, as text.
 * An activity's flows, drawn as loose strokes, are selected by the line each is gathered into; a sequence message is
 * an element, as on the page.
 *
 * Over diagrams of its own, made here and removed after, exported through the diagram page's download menu.
 *
 * @verifies REQ@1796731524.nf1tXf0  export a diagram that reads without a backend
 */

const RUN = Date.now().toString(36)
const DESCRIBED = 'Hands over <b>orders</b> nightly'
const made = { entities: [] as string[], diagrams: [] as string[] }
const ids: Record<string, string> = {}

const entity = async (request: APIRequestContext, name: string): Promise<string> => {
  const answer = await request.post('/api/entities', { data: {
    artifact_type: 'application-component', name: `${name} ${RUN}`, dry_run: false,
  } })
  expect((await answer.json() as { wrote: boolean }).wrote, await answer.text()).toBe(true)
  const id = (await answer.json() as { artifact_id: string }).artifact_id
  made.entities.push(id)
  return id
}

const diagram = async (request: APIRequestContext, data: Record<string, unknown>): Promise<string> => {
  const answer = await request.post('/api/diagrams', {
    data: { entity_ids: [], connection_ids: [], dry_run: false, ...data },
  })
  expect((await answer.json() as { wrote: boolean }).wrote, await answer.text()).toBe(true)
  const id = (await answer.json() as { artifact_id: string }).artifact_id
  made.diagrams.push(id)
  return id
}

const link = (conn_type: string, source: string, target: string, id = `${conn_type}-${source}-${target}`) =>
  ({ id, conn_type, source, target })

test.beforeAll(async ({ request }) => {
  const [intake, ledger] = [await entity(request, 'Intake'), await entity(request, 'Ledger')]
  const relation = {
    source_entity: intake, connection_type: 'archimate-serving', target_entity: ledger, description: DESCRIBED,
  }
  // An element just written reaches the write path's index a moment later: asked as a dry run until it has.
  await expect.poll(async () => (await request.post('/api/connections', { data: { ...relation, dry_run: true } })).ok())
    .toBe(true)
  expect((await request.post('/api/connections', { data: { ...relation, dry_run: false } })).ok()).toBe(true)
  const serving = `${intake}---${ledger}@@archimate-serving`
  ids.view = await diagram(request, {
    diagram_type: 'archimate-application', name: `Orders ${RUN}`, entity_ids: [intake, ledger],
    connection_ids: [serving],
  })
  const edge = `/api/diagrams/${encodeURIComponent(ids.view)}/edges/${encodeURIComponent(serving)}`
  const labelled = await request.put(`${edge}/label`,
    { data: { label: 'nightly', dry_run: false } })
  expect((await labelled.json() as { wrote: boolean }).wrote, await labelled.text()).toBe(true)
  ids.sequence = await diagram(request, { diagram_type: 'sequence', name: `Ordering ${RUN}`, diagram_entities: {
    lifeline: [{ id: 'shop', label: 'Shop' }, { id: 'stock', label: 'Stock' }],
    message: [{ id: 'm1', label: 'reserve' }],
    _connections: [link('seq-from', 'm1', 'shop', 'c1'), link('seq-to', 'm1', 'stock', 'c2')],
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
})

test.afterAll(async ({ request }) => {
  for (const id of made.diagrams) await request.delete(`/api/diagrams/${encodeURIComponent(id)}?dry_run=false`)
  for (const id of made.entities) {
    await expect.poll(async () => (await request.delete(`/api/entities/${encodeURIComponent(id)}?dry_run=false`)).ok(),
      { timeout: 30_000 }).toBe(true)
  }
})

/** The diagram's portable file, made from its page's download menu and opened from disk. */
const opened = async (page: Page, id: string, path: string): Promise<Page> => {
  await page.goto(`/diagrams/${encodeURIComponent(id)}`)
  await expect(page.locator('.svg-wrap svg')).toBeVisible({ timeout: 30_000 })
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

/** Press the middle of the first stroke of *drawn*, on screen. */
const pressMiddleOf = async (file: Page, drawn: Locator): Promise<void> => {
  const [x, y] = await drawn.evaluate((stroke) => {
    const geometry = stroke as SVGGeometryElement
    const at = geometry.getPointAtLength(geometry.getTotalLength() / 2)
    const { a, b, c, d, e, f } = geometry.getScreenCTM()!
    return [a * at.x + c * at.y + e, b * at.x + d * at.y + f]
  })
  await file.mouse.click(x, y)
}

test('a relation selected in the file shows its type, ends, description and label', async ({ page }, testInfo) => {
  const file = await opened(page, ids.view, testInfo.outputPath('view.html'))
  const read = file.getByTestId('reader-relation')

  await pressMiddleOf(file, file.locator('#pr-picture g.link path').first())
  await expect(read.locator('h2')).toHaveText('serving')
  await expect(read).toContainText(`Intake ${RUN} → Ledger ${RUN}`)
  await expect(read).toContainText(DESCRIBED)
  await expect(read.locator('b')).toHaveCount(0)
  await expect(read.locator('dd')).toHaveText('nightly')
  await expect(file.locator('#pr-picture .svg-conn-selected')).toHaveCount(1)
  await file.screenshot({ path: testInfo.outputPath('portable-relation-archimate.png') })

  // Esc clears it; the label is the relation's too; and R reaches the line from its element.
  await file.keyboard.press('Escape')
  await expect(read).toHaveCount(0)
  await file.locator('#pr-picture g.link text').first().click({ force: true })
  await expect(read.locator('h2')).toHaveText('serving')
  await file.keyboard.press('Escape')
  await file.locator('[data-reading-stop][aria-label^="Intake "]').focus()
  await file.keyboard.press('r')
  const stop = file.locator('[data-reading-relation]:focus')
  await expect(stop).toHaveAttribute('aria-label', `serving, Ledger ${RUN}, 1 of 1`)
  await file.keyboard.press('Enter')
  await expect(read).toContainText(`Intake ${RUN} → Ledger ${RUN}`)

  // An element selected after it reads what it reaches, as before.
  await file.locator('[data-reading-stop][aria-label^="Intake "]').click({ force: true })
  await expect(read).toHaveCount(0)
  await expect(file.locator('#pr-panel h2')).toHaveText(`Intake ${RUN}`)
  await expect(file.getByTestId('reader-drawn')).toContainText(`Ledger ${RUN}`)
})

test('a sequence message in the file is the element the page selects', async ({ page }, testInfo) => {
  const file = await opened(page, ids.sequence, testInfo.outputPath('sequence.html'))

  await pressMiddleOf(file, file.locator('#pr-picture g.message line, #pr-picture g.message path').first())
  await expect(file.locator('#pr-panel h2')).toHaveText('reserve')
  await expect(file.getByTestId('reader-card').locator('.standing-chip').last()).toHaveText('message')
  await expect(file.getByTestId('reader-relation')).toHaveCount(0)
  await file.screenshot({ path: testInfo.outputPath('portable-relation-sequence.png') })
})

test('an activity flow and a decision\'s arm are selected in the file, as on the page', async ({ page }, testInfo) => {
  const file = await opened(page, ids.activity, testInfo.outputPath('activity.html'))
  const pick = file.locator('[data-reading-stop][aria-label^="Pick, "]')
  const read = file.getByTestId('reader-relation')

  await pick.click({ force: true })
  await expect(file.getByTestId('reader-drawn')).toContainText('In stock?')
  // A decision's arm is drawn with its condition beside it: a press on the condition selects the arm.
  await file.locator('#pr-picture g[data-flow-line] text', { hasText: 'yes' }).first().click({ force: true })
  await expect(read.locator('h2')).toHaveText('step-then')
  await expect(read).toContainText('In stock? → Pack')
  await expect(read.locator('dd').first()).toHaveText('yes')
  await expect(file.locator('#pr-picture .svg-conn-selected')).toHaveCount(1)
  await file.screenshot({ path: testInfo.outputPath('portable-relation-activity.png') })

  // A flow is selected by its stroke, and the reading by flow goes on as before once a step is selected again.
  await file.keyboard.press('Escape')
  const flow = file.locator('#pr-picture [data-conn-id] line[style*="stroke-width:1"]').first()
  await pressMiddleOf(file, flow)
  await expect(read.locator('h2')).toHaveText(/^step-/)
  await pick.click({ force: true })
  await expect(read).toHaveCount(0)
  await expect(file.getByTestId('reader-drawn')).toContainText('In stock?')
})
