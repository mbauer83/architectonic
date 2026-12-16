import { expect, test } from '@playwright/test'
import type { APIRequestContext, Page } from '@playwright/test'

/**
 * @verifies REQ@1795548363.8FZbiLJ  stress an architecture against its environment
 *
 * The stress-analysis workspace, driven as an analyst drives it: starting an analysis and defining its naive
 * architecture straight away on its own canvas,
 * a stressor written, grouped and ticked on the canvas, an end state in focus, and a test set held out
 * of the design stressors and judged on the naive architecture.
 *
 * Each test makes its own analysis and deletes it afterwards: the document, then the naive
 * architecture it named, which the candidate delete refuses while the document still names it.
 */

const DIAGRAM = 'ARC@1783185029.4Ayzz3.one-enterprise-repository-many-engagements'
const SERVICE = 'SRV@1712870400.Uv9Wx9'
const SERVICE_ALIAS = 'SRV_Uv9Wx9'
const ARTIFACTS_ALIAS = 'PRC_0Rz5Ex'

const created: string[] = []
const candidates: string[] = []

/** Whether the served engagement declares the stress-analysis document type (shipped as a default). */
const declaresStressAnalysis = async (request: APIRequestContext): Promise<boolean> => {
  const types = await (await request.get('/api/document-types')).json() as { document_types: { doc_type: string }[] }
  return types.document_types.some((one) => one.doc_type === 'stress-analysis')
}

interface Started { document: string; naive_candidate: { record: { id: string; changes: Record<string, unknown> }; version: string } }

/** An analysis of the diagram, started through the one write the start page makes. */
const startAnalysis = async (request: APIRequestContext, title: string, naive = 'Naive architecture'): Promise<Started> => {
  const started = await request.post('/api/stress-analyses', {
    data: { title, naive: { name: naive, diagram: DIAGRAM } },
  })
  expect(started.ok(), await started.text()).toBe(true)
  const body = await started.json() as Started
  created.push(body.document)
  candidates.push(body.naive_candidate.record.id)
  return body
}
const analysisOf = async (request: APIRequestContext, title: string): Promise<string> =>
  (await startAnalysis(request, title)).document

const listedCandidates = async (request: APIRequestContext): Promise<string[]> =>
  ((await (await request.get('/api/candidates?limit=200')).json()) as { items: { id: string }[] }).items.map((c) => c.id)

const operationsOf = async (request: APIRequestContext, id: string): Promise<unknown[]> =>
  ((await (await request.get(`/api/candidates/${encodeURIComponent(id)}`)).json()) as
    { record: { changes: { operations: unknown[] } } }).record.changes.operations

const workspace = (page: Page, id: string, tab: string) =>
  page.goto(`/documents/${encodeURIComponent(id)}/workspace?tab=${tab}`)

const element = (page: Page, alias: string) =>
  page.getByTestId('workspace-canvas').locator(`g.lab-element[data-alias="${alias}"] .lab-grip`)

test.beforeEach(async ({ request }) => {
  test.skip(!(await declaresStressAnalysis(request)), 'the served engagement does not declare the stress-analysis document type')
})

// A candidate delete is a dry run unless it says otherwise, as a document delete is: both ask for the
// real one, and the candidate's is checked, so a run that leaves its naive architecture behind fails here.
test.afterEach(async ({ request }) => {
  for (const id of created.splice(0)) await request.delete(`/api/documents/${encodeURIComponent(id)}?dry_run=false`)
  for (const id of candidates.splice(0)) {
    const deleted = await request.delete(`/api/candidates/${encodeURIComponent(id)}?dry_run=false`)
    expect(deleted.status(), await deleted.text()).toBe(204)
  }
})

test('starting writes the naive architecture and the document together, and a refused start writes neither', async ({ request }) => {
  const { document, naive_candidate: naive } = await startAnalysis(request, 'Stress analysis — one write')
  const read = await (await request.get(`/api/documents/${encodeURIComponent(document)}`)).json() as { extra: Record<string, string> }
  expect(read.extra['naive-candidate']).toBe(naive.record.id)
  expect(await listedCandidates(request)).toContain(naive.record.id)

  const before = await listedCandidates(request)
  const refused = await request.post('/api/stress-analyses', {
    data: { title: 'Stress analysis — one write', naive: { name: 'A second naive' }, scope_diagram: DIAGRAM },
  })
  expect(refused.status()).toBe(422)
  expect(await listedCandidates(request)).toEqual(before)

  // A real delete, so the refusal is the one a reader meets, not a plan that answers the same way.
  const named = await request.delete(`/api/candidates/${encodeURIComponent(naive.record.id)}?dry_run=false`)
  expect(named.status()).toBe(409)
  expect(await named.text()).toContain('naive architecture of')
})

test('the workspace says the model moved under a drifted operation, and re-basing settles it', async ({ page, request }) => {
  const { document, naive_candidate: naive } = await startAnalysis(request, 'Stress analysis — model moved')
  const scope = await (await request.get(`/api/candidates/${encodeURIComponent(naive.record.id)}`)).json() as
    { record: { scope: string[] } }
  const service = scope.record.scope.find((ref) => ref.startsWith('SRV@')) ?? ''
  // An edit written against a name the model no longer holds: what a rename made elsewhere leaves behind.
  const drifted = { op: 'edit_entity', artifact_id: service, field: 'name', value: 'Promotion Review Service',
    base: { value: 'Promotion Service (as it was)' } }
  const edited = await request.patch(`/api/candidates/${encodeURIComponent(naive.record.id)}`, {
    data: { based_on: naive.version, patch: { changes: { ...naive.record.changes, operations: [drifted] } } },
  })
  expect(edited.ok(), await edited.text()).toBe(true)

  await workspace(page, document, 'stressors')
  const band = page.getByTestId('model-moved')
  await expect(band).toContainText('1 operation changed in the model since it was written.')
  await band.getByRole('button', { name: 'Show them' }).click()
  await expect(band).toContainText('changed since this edit was written')
  await band.getByTestId('rebase').click()
  await expect(band).toHaveCount(0)
  // A page of the candidate's operations since the standing read was paged (a0a7315d): `items`, not `standing`.
  const standing = await (await request.get(`/api/candidates/${encodeURIComponent(naive.record.id)}/standing`)).json() as
    { items: { standing: string }[] }
  expect(standing.items.map((one) => one.standing)).toEqual(['applies'])
})

test('undo on the sketching canvas takes the recorded operation back out of the candidate', async ({ page, request }) => {
  const { document, naive_candidate: naive } = await startAnalysis(request, 'Stress analysis — undo')
  await workspace(page, document, 'naive')
  await page.getByTestId('sketch').click()
  const service = page.getByTestId('candidate-canvas').locator(`g.lab-element[data-alias="${SERVICE_ALIAS}"] .lab-grip`)
  await service.click({ button: 'right', force: true })
  await page.getByRole('dialog', { name: 'element' }).getByRole('menuitem', { name: 'Rename' }).click()
  await page.getByRole('dialog', { name: 'rename' }).getByLabel('Name').fill('Promotion Review Service')
  await page.getByRole('button', { name: 'Keep rename' }).click()
  const operations = page.getByTestId('candidate-operations').locator('tr.oprow')
  await expect(operations).toHaveCount(1)
  await expect.poll(() => operationsOf(request, naive.record.id)).toHaveLength(1)

  await page.getByTestId('undo-sketch').click()
  await expect(operations).toHaveCount(0)
  await expect.poll(() => operationsOf(request, naive.record.id)).toHaveLength(0)
})

test('starting an analysis opens its empty naive architecture on its own canvas, where model elements are placed', async ({ page, request }) => {
  await page.goto('/stress-analyses/new')
  await expect(page.getByText('Question')).toHaveCount(0)
  await expect(page.getByTestId('scope-diagram')).toHaveCount(0)
  await expect(page.getByTestId('analysis-name')).toHaveValue(/^Stress analysis — /)
  await page.getByTestId('analysis-name').fill('Stress analysis — start flow')
  await page.getByTestId('analysis-context').fill('Promotion volumes double; the evaluation informs tiering.')
  await page.getByTestId('start-naive').click()

  await page.waitForURL(/\/workspace\?tab=naive&sketch=naive$/)
  const document = decodeURIComponent(page.url().split('/documents/')[1].split('/workspace')[0])
  created.push(document)
  const read = await (await request.get(`/api/documents/${encodeURIComponent(document)}`)).json() as { extra: Record<string, string> }
  const naive = read.extra['naive-candidate']
  candidates.push(naive)
  await expect(page.getByRole('tab', { name: /Naive architecture/ })).toHaveAttribute('aria-selected', 'true')
  await expect(page.getByTestId('candidate-operations')).toContainText('naive architecture · the initial candidate')
  await expect(page.getByTestId('analysis-context')).toContainText('the evaluation informs tiering')
  await expect(page.getByTestId('naive-intro')).toBeVisible()
  await expect(page.getByTestId('candidate-canvas')).toBeVisible()
  // No stored diagram: the naive starts empty, offers a diagram to start from, and finds elements by search.
  await expect(page.getByTestId('candidate-seed')).toBeVisible()
  await page.getByTestId('edit-panel-search').fill('Repository Promotion Service')
  await page.locator('[data-row]', { hasText: 'Repository Promotion Service' }).first().click()
  await expect(page.getByTestId('candidate-canvas').locator(`g.lab-element[data-alias="${SERVICE_ALIAS}"]`)).toBeAttached()
  await expect.poll(async () => {
    const record = await (await request.get(`/api/candidates/${encodeURIComponent(naive)}`)).json() as
      { record: { scope?: string[]; diagram?: string } }
    // A naive with nothing in it yet states no scope at all: read until the placed element has been recorded.
    return (record.record.scope ?? []).some((ref) => ref.startsWith('SRV@1712870400.Uv9Wx9'))
  }).toBe(true)
  await page.getByTestId('done-sketching').click()
  await expect(page.getByRole('tab', { name: /Stressors/ })).toHaveAttribute('aria-selected', 'true')
  await expect(element(page, SERVICE_ALIAS)).toBeAttached()
})

// The paper is only as large as the drawing; an empty naive architecture leaves almost all of the canvas outside it.
const createOnEmptyPaper = async (page: Page, request: APIRequestContext) => {
  const started = await request.post('/api/stress-analyses', {
    data: { title: 'Stress analysis — sketch on empty paper', naive: { name: 'Naive architecture' } },
  })
  expect(started.ok(), await started.text()).toBe(true)
  const body = await started.json() as Started
  created.push(body.document)
  candidates.push(body.naive_candidate.record.id)
  await workspace(page, body.document, 'naive')
  await page.getByTestId('sketch').click()
  const canvas = page.getByTestId('candidate-canvas')
  const host = canvas.locator('.img-container')
  await expect(canvas.locator('.content-canvas')).toBeAttached()
  const window = (await host.boundingBox())!
  const paper = (await canvas.locator('.content-canvas').boundingBox())!
  // Below the paper, clear of the zoom controls in the bottom-left corner and the panel on the right.
  const at = { x: window.x + window.width * 0.35, y: paper.y + paper.height + (window.y + window.height - paper.y - paper.height) / 2 }
  expect(at.y).toBeGreaterThan(paper.y + paper.height)
  await page.mouse.click(at.x, at.y, { button: 'right' })
  const picker = page.getByRole('searchbox', { name: 'Search the model, or name something new' })
  await expect(picker).toBeVisible()
  if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/naive-empty-paper-menu.png` })
  await picker.fill('Evaluation Goal')
  await page.locator('.picker__opt[data-type="goal"]').click()
  await page.getByRole('button', { name: /^Create/ }).click()
  // `[data-alias]`: the drawn element, not its copy in the overview, which shows the same name.
  await expect(canvas.locator('g.lab-element[data-alias]', { hasText: 'Evaluation Goal' })).toBeAttached()
  await expect.poll(() => operationsOf(request, body.naive_candidate.record.id)).toHaveLength(1)
  if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/naive-empty-paper-created.png` })
}

test('a right-click on the open canvas of an empty naive architecture creates an element there', async ({ page, request }) => {
  await createOnEmptyPaper(page, request)
})

// A create names its project, read as the form opens. Clicked before that read answered, the create named none:
// the candidate refused it while the canvas drew the element. Under load that happened in one run of five.
test('an element created before the projects are read waits for them, and is recorded', async ({ page, request }) => {
  await page.route('**/api/groups?**', async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 1500))
    await route.continue()
  })
  await createOnEmptyPaper(page, request)
})

test('a stressor is written, grouped under a new end state, ticked on the canvas and taken back', async ({ page, request }) => {
  const id = await analysisOf(request, 'Stress analysis — stressor round trip')
  await workspace(page, id, 'stressors')
  const text = page.getByTestId('stressor-input').first()
  await text.fill('Forty engagement repositories promote in the same week')
  await text.press('Enter')
  const row = page.locator('tr.st-row[data-row="S1"]')
  await expect(row).toContainText('Forty engagement repositories')

  await row.getByTestId('end-state-pick').click()
  const chooser = page.getByLabel('End state', { exact: true })
  await chooser.fill('Promotions stall')
  await chooser.press('Enter')
  await expect(row.getByTestId('end-state-pick')).toHaveText('Promotions stall')

  await element(page, SERVICE_ALIAS).click({ force: true })
  const grid = page.getByTestId('incidence-grid')
  await expect(grid).toContainText('Repository Promotion Service')
  await expect(page.locator('[data-marked]')).toHaveCount(1)

  await row.locator('.rm-row').click()
  await expect(page.locator('tr.st-row')).toHaveCount(0)
  await page.getByRole('button', { name: 'Undo' }).click()
  await expect(page.locator('tr.st-row')).toHaveCount(1)
  await expect(page.locator('tr.st-row').first()).toContainText('Forty engagement repositories')
})

test('stressors kept in quick succession are all written, in the order they were kept', async ({ page, request }) => {
  const id = await analysisOf(request, 'Stress analysis — stressors in quick succession')
  await workspace(page, id, 'stressors')
  const text = page.getByTestId('stressor-input').first()
  const lines = ['First load spike', 'Second region fails', 'Third vendor withdraws', 'Fourth audit lands',
    'Fifth key rotates', 'Sixth schema changes']
  for (const line of lines) {
    await text.fill(line)
    await text.press('Enter')
  }
  await expect(page.locator('tr.st-row')).toHaveCount(lines.length, { timeout: 15_000 })
  for (const [at, line] of lines.entries()) {
    await expect(page.locator(`tr.st-row[data-row="S${at + 1}"]`)).toContainText(line)
  }
})

test('focusing an end state turns the grid and marks what its stressors hit', async ({ page, request }) => {
  const id = await analysisOf(request, 'Stress analysis — focus')
  const naive = await (await request.get(`/api/documents/${encodeURIComponent(id)}`)).json() as { extra: Record<string, string> }
  const scope = await (await request.get(`/api/candidates/${encodeURIComponent(naive.extra['naive-candidate'])}`)).json() as
    { record: { scope: string[] } }
  const [service, artifacts] = ['SRV@', 'PRC@'].map((prefix) => scope.record.scope.find((ref) => ref.startsWith(prefix)) ?? '')
  const edit = (table: string, rows: unknown[]) => request.patch(
    `/api/documents/${encodeURIComponent(id)}/tables/${table}`, { data: { rows, dry_run: false } })
  await edit('end-states', [{ op: 'add', cells: { end_state: 'Promotions stall' } }])
  await edit('stressors', [
    { op: 'add', cells: { stressor: 'Forty promote at once', set: 'design', end_state: 'E1' } },
    { op: 'add', cells: { stressor: 'The board is dissolved', set: 'design', end_state: 'E1' } },
  ])
  await edit('incidence', [
    { op: 'add', cells: { stressor: 'S1', component: service } },
    { op: 'add', cells: { stressor: 'S1', component: artifacts } },
    { op: 'add', cells: { stressor: 'S2', component: artifacts } },
  ])

  await workspace(page, id, 'end-states')
  await page.locator('.es[data-end-state="E1"]').getByRole('button', { name: '◎ Focus' }).click()
  const grid = page.getByTestId('incidence-grid')
  await expect(grid).toContainText('“Promotions stall” in focus')
  await expect(grid.locator('th.col')).toHaveCount(2)
  await expect(page.locator(`[data-marked]`)).toHaveCount(2)
  await expect(page.getByTestId('workspace-canvas').locator('.ws-mark-tag', { hasText: 'hit by 2 of 2' })).toBeAttached()
  expect(await element(page, ARTIFACTS_ALIAS).count()).toBe(1)

  await grid.getByRole('button', { name: 'Leave focus' }).click()
  await expect(page.getByTestId('incidence-grid')).toHaveCount(0)
  await expect(page.locator('[data-marked]')).toHaveCount(0)
})

test('a rename on the sketching canvas is saved to the candidate, and renaming it back takes it away', async ({ page, request }) => {
  const id = await analysisOf(request, 'Stress analysis — sketching')
  await workspace(page, id, 'naive')
  await page.getByTestId('sketch').click()
  const service = page.getByTestId('candidate-canvas').locator(`g.lab-element[data-alias="${SERVICE_ALIAS}"] .lab-grip`)
  const rename = async (name: string) => {
    // The whole picture in the window: where it is not, the overview stands over the canvas's corner while the
    // pointer is on it, and a right-click there opens nothing.
    await page.getByTestId('candidate-canvas').getByTestId('zoom-fit').click()
    await service.click({ button: 'right', force: true })
    await page.getByRole('dialog', { name: 'element' }).getByRole('menuitem', { name: 'Rename' }).click()
    await page.getByRole('dialog', { name: 'rename' }).getByLabel('Name').fill(name)
    await page.getByRole('button', { name: 'Keep rename' }).click()
  }
  const operations = page.getByTestId('candidate-operations').locator('tr.oprow')

  await rename('Promotion Review Service')
  await expect(page.getByTestId('saved-at')).toContainText('Saved to the candidate')
  await expect(operations).toHaveCount(1)
  await expect(operations.first()).toContainText('Promotion Review Service')

  await rename('Repository Promotion Service')
  await expect(operations).toHaveCount(0)
  await page.getByTestId('done-sketching').click()
  await expect(page.getByTestId('workspace-canvas')).toBeVisible()
})

test('a third of the design stressors is held out and judged on the naive', async ({ page, request }) => {
  const id = await analysisOf(request, 'Stress analysis — test set')
  const written = await request.patch(`/api/documents/${encodeURIComponent(id)}/tables/stressors`, {
    data: {
      dry_run: false,
      rows: ['Demand doubles', 'A regulator bans the service', 'The founder leaves']
        .map((stressor) => ({ op: 'add', cells: { stressor, set: 'design' } })),
    },
  })
  expect(written.ok(), await written.text()).toBe(true)
  await workspace(page, id, 'stressors')
  await expect(page.locator('tr.st-row')).toHaveCount(3)

  await page.getByTestId('add-test-set').click()
  await page.getByTestId('hold-out').click()
  // Asked in the section itself, Cancel focused: a stray Enter holds nothing out.
  await expect(page.getByTestId('hold-out-ask')).toContainText('Move 1 of the 3 design stressors')
  await page.getByTestId('hold-out-confirm').click()
  await expect(page.locator('tr.st-row')).toHaveCount(2)
  const section = page.getByTestId('test-set')
  await expect(section).toContainText('1 stressor held apart')

  await section.locator('[data-judge="naive"]').click()
  const walk = page.getByTestId('judge-walk')
  await walk.getByRole('button', { name: 'Fails' }).click()
  await expect(walk.locator('tr.jr').first()).toContainText('fails')
  await expect(section.getByTestId('residuality').first()).toContainText('survives 0 of 1')
})

/** Record *operations* in candidate *id*, over the version it is at. */
const record = async (request: APIRequestContext, id: string, operations: unknown[]): Promise<Started['naive_candidate']> => {
  const read = await (await request.get(`/api/candidates/${encodeURIComponent(id)}`)).json() as { version: string }
  const recorded = await request.post(`/api/candidates/${encodeURIComponent(id)}/operations`,
    { data: { based_on: read.version, operations } })
  expect(recorded.ok(), await recorded.text()).toBe(true)
  return await recorded.json() as Started['naive_candidate']
}

const tables = (request: APIRequestContext, id: string) => async (table: string, rows: unknown[]) => {
  const written = await request.patch(`/api/documents/${encodeURIComponent(id)}/tables/${table}`,
    { data: { rows, dry_run: false } })
  expect(written.ok(), await written.text()).toBe(true)
}

/** An analysis whose naive architecture creates a Promotion Queue, with S1 ticking it and the service. */
const queuedAnalysis = async (request: APIRequestContext, title: string) => {
  const { document, naive_candidate: naive } = await startAnalysis(request, title)
  const written = await record(request, naive.record.id, [{
    op: 'create_entity', fields: { artifact_type: 'application-component', name: 'Promotion Queue', group: 'platform-core' },
  }])
  const queue = (written.record.changes.operations as { op: string; artifact_id?: string }[])
    .find((one) => one.op === 'create_entity')?.artifact_id ?? ''
  const edit = tables(request, document)
  await edit('stressors', [{ op: 'add', cells: { stressor: 'Forty promote at once', set: 'design' } }])
  await edit('incidence', [SERVICE, queue]
    .map((component) => ({ op: 'add', cells: { stressor: 'S1', component } })))
  return { document, naive: naive.record.id, queue }
}

test('a tick on an element the naive creates is a hit on the naive, drawn and marked on its picture', async ({ page, request }) => {
  const { document } = await queuedAnalysis(request, 'Stress analysis — a tick on a created element')
  await workspace(page, document, 'stressors')
  const row = page.locator('tr.st-row[data-row="S1"]')
  await expect(row).toContainText('Forty promote at once')
  await expect(page.getByText('no longer has', { exact: false })).toHaveCount(0)
  await expect(page.locator('details.coupling summary')).toHaveText(/^Coupling 1 pair hit together by stressors\s*$/)

  await row.locator('td').first().click()
  const canvas = page.getByTestId('workspace-canvas')
  await expect(canvas.locator('g.lab-element[data-alias]', { hasText: 'Promotion Queue' })).toBeAttached()
  await expect(canvas.locator('.ws-mark-tag', { hasText: 'hit' })).toHaveCount(2)
  await expect(page.getByTestId('incidence-grid')).toContainText('Promotion Queue')
})

test('a candidate read on the workspace canvas draws what it creates, marked +', async ({ page, request }) => {
  const { document } = await queuedAnalysis(request, 'Stress analysis — the naive drawn as it composes')
  await workspace(page, document, 'naive')
  const canvas = page.getByTestId('workspace-canvas')
  await expect(canvas.locator('g.lab-element[data-alias]', { hasText: 'Promotion Queue' })).toBeAttached()
  await expect(canvas.locator('.ws-mark-tag', { hasText: '+' })).toHaveCount(1)
})

/** An id chosen for an element the naive creates, as an MCP caller states one; its random part is unique. */
const GATE = 'APP@1795700002.PrmGate.promotion-gate'

test('a naive recorded without a canvas draws what it creates, its rename and a relation to a scoped element', async ({ page, request }) => {
  // Regression: a naive recorded over MCP and never placed on a canvas drew only its scope.
  const { document, naive_candidate: naive } = await startAnalysis(request, 'Stress analysis — recorded, never sketched')
  await record(request, naive.record.id, [
    { op: 'create_entity', artifact_id: GATE,
      fields: { artifact_type: 'application-component', name: 'Promotion Gate', group: 'platform-core' } },
    { op: 'edit_entity', artifact_id: SERVICE, field: 'name', value: 'Promotion Review Service' },
  ])
  await workspace(page, document, 'naive')
  const canvas = page.getByTestId('workspace-canvas')
  const lines = canvas.locator('g.lab-line[data-relation]')
  await expect(canvas.locator('g.lab-element[data-alias]', { hasText: 'Promotion Gate' })).toBeAttached({ timeout: 20_000 })
  await expect(canvas.locator('g.lab-element[data-alias]', { hasText: 'Promotion Review Service' })).toBeAttached()
  await expect(lines.first()).toBeAttached()
  const unrelated = await lines.count()

  // The relation joins an element the naive creates to one its diagram draws, named by the id it was given.
  // An association, the one relationship the ontology states directly from an application component to a
  // service. Serving was here: a component serving a service is one the ontology only derives and a model does
  // not store (9e6df4aa), so recording it is refused.
  await record(request, naive.record.id, [
    { op: 'add_connection', source_entity: GATE, connection_type: 'archimate-association', target_entity: SERVICE },
  ])
  await page.reload()
  await expect(canvas.locator('g.lab-element[data-alias]', { hasText: 'Promotion Gate' })).toBeAttached({ timeout: 20_000 })
  await expect(lines).toHaveCount(unrelated + 1)
})

test('an adaptation named by its candidate’s short id lists the end state it answers', async ({ page, request }) => {
  // Regression: a row written over MCP with `CAND@….random` was accepted, and the tab showed it answering nothing.
  const { document, naive } = await queuedAnalysis(request, 'Stress analysis — an adaptation by its short id')
  const created = await request.post('/api/candidates', { data: { record: { name: 'Gated promotions', parent: naive } } })
  expect(created.ok(), await created.text()).toBe(true)
  const adaptation = (await created.json() as Started['naive_candidate']).record.id
  candidates.unshift(adaptation)
  const edit = tables(request, document)
  await edit('end-states', [{ op: 'add', cells: { end_state: 'Promotions stall' } }])
  await edit('adaptations', [{ op: 'add', cells: { end_states: ['E1'], candidate_architecture: adaptation.split('.').slice(0, 2).join('.') } }])

  await workspace(page, document, 'adaptations')
  await expect(page.locator(`tr[data-candidate="${adaptation}"]`)).toContainText('Promotions stall')
})

test('the caption names an adaptation while it is judged against the test set', async ({ page, request }) => {
  const { document, naive } = await queuedAnalysis(request, 'Stress analysis — judging an adaptation')
  const created = await request.post('/api/candidates', { data: { record: { name: 'Queued promotions', parent: naive } } })
  expect(created.ok(), await created.text()).toBe(true)
  const adaptation = (await created.json() as Started['naive_candidate']).record.id
  candidates.unshift(adaptation)
  const edit = tables(request, document)
  await edit('end-states', [{ op: 'add', cells: { end_state: 'Promotions stall' } }])
  await edit('adaptations', [
    { op: 'add', cells: { end_states: ['E1'], candidate_architecture: adaptation, integration: 'candidate' } },
  ])
  await edit('stressors', [{ op: 'add', cells: { stressor: 'Promotion volume halves', set: 'test' } }])
  await edit('survival', ['naive', adaptation].map((architecture) => ({
    op: 'add', cells: { stressor: 'S2', architecture, verdict: 'survives', reasoning: 'Less load changes nothing.' },
  })))

  await workspace(page, document, 'stressors')
  const section = page.getByTestId('test-set')
  await section.locator('button.head').click()
  await section.locator(`[data-judge="${adaptation}"]`).click()
  await expect(page.getByTestId('judge-walk')).toBeVisible()
  const hint = page.getByTestId('workspace-canvas').getByTestId('viewport-hint')
  await expect(hint).toContainText('Queued promotions, being judged')
  await expect(hint).not.toContainText('naive')
})

test('the sketching canvas fits the window below the page header', async ({ page, request }) => {
  // A name long enough to wrap in the banner over a pane this narrow, as the guide's naive architecture does.
  const { document } = await startAnalysis(request, 'Stress analysis — sketch fits', 'Promotion pipeline as it stands')
  await page.setViewportSize({ width: 1440, height: 900 })
  await workspace(page, document, 'naive')
  await page.getByTestId('sketch').click()
  const sketch = page.getByTestId('candidate-canvas')
  await expect(sketch.locator('g.lab-element').first()).toBeVisible()
  const pane = (await sketch.locator('.img-container').boundingBox())!
  expect(pane.y + pane.height).toBeLessThanOrEqual(900)
  const banner = (await sketch.locator('.cs-banner').boundingBox())!
  const whole = (await sketch.boundingBox())!
  expect(banner.x + banner.width).toBeLessThanOrEqual(whole.x + whole.width + 1)
})

/**
 * How far short of the window's right edge *canvas* stops, in pixels. The page's own margins are about 50; a
 * canvas held to a column of a centred page stopped some 170 short at 1440 pixels and more on a wider window.
 */
const shortOfTheRight = async (page: Page, canvas: ReturnType<Page['locator']>): Promise<number> => {
  const box = (await canvas.boundingBox())!
  return page.viewportSize()!.width - (box.x + box.width)
}

test('the sketch takes the width of the window, and its introduction stands beside the tables, not over it', async ({ page, request }) => {
  const { document } = await startAnalysis(request, 'Stress analysis — sketch fills the work area', 'Promotion pipeline as it stands')
  for (const width of [1440, 1920]) {
    await page.setViewportSize({ width, height: 900 })
    await page.goto(`/documents/${encodeURIComponent(document)}/workspace?tab=naive&sketch=naive`)
    const sketch = page.getByTestId('candidate-canvas')
    const pane = sketch.locator('.img-container')
    const note = page.getByTestId('naive-intro')
    await expect(note).toBeVisible()
    await expect(sketch.locator('g.lab-element').first()).toBeVisible()
    expect(await shortOfTheRight(page, pane)).toBeLessThanOrEqual(60)
    // The introduction is read beside the operations it speaks of; the canvas keeps the window's height.
    const shown = (await note.boundingBox())!
    const held = (await pane.boundingBox())!
    expect(shown.x + shown.width).toBeLessThanOrEqual(held.x)
    expect(held.height).toBeGreaterThanOrEqual(900 * 0.6)
    expect(held.y + held.height).toBeLessThanOrEqual(900)
    await expect(sketch.getByRole('button', { name: 'View fullscreen' })).toBeVisible()
  }
  // Dismissed, the note gives the canvas nothing back: it never held any of it.
  const pane = page.getByTestId('candidate-canvas').locator('.img-container')
  const before = (await pane.boundingBox())!
  await page.getByTestId('naive-intro').getByRole('button', { name: 'Understood' }).click()
  await expect(page.getByTestId('naive-intro')).toHaveCount(0)
  expect((await pane.boundingBox())!.height).toBeCloseTo(before.height, 0)
})

test('the workspace’s reading canvas, the candidate page’s and the comparison’s take the width of the window', async ({ page, request }) => {
  const one = await startAnalysis(request, 'Stress analysis — reading canvas fills', 'Queued promotion')
  const two = await startAnalysis(request, 'Stress analysis — second for the comparison', 'Batched promotion')
  await page.setViewportSize({ width: 1440, height: 900 })
  await workspace(page, one.document, 'stressors')
  const reading = page.getByTestId('workspace-canvas')
  await expect(reading.locator('svg').first()).toBeVisible()
  expect(await shortOfTheRight(page, reading)).toBeLessThanOrEqual(60)
  await expect(reading.getByRole('button', { name: 'View fullscreen' })).toBeVisible()

  const naive = one.naive_candidate.record.id
  await page.goto(`/candidates/${encodeURIComponent(naive)}?diagram=${encodeURIComponent(DIAGRAM)}`)
  const drawn = page.getByTestId('workspace-canvas')
  await expect(drawn.locator('svg').first()).toBeVisible({ timeout: 20_000 })
  expect(await shortOfTheRight(page, drawn)).toBeLessThanOrEqual(60)

  const query = new URLSearchParams([['candidate', naive], ['candidate', two.naive_candidate.record.id], ['diagram', DIAGRAM]])
  await page.goto(`/candidates/compare?${query.toString()}`)
  const compared = page.getByTestId('workspace-canvas').last()
  await expect(compared.locator('svg').first()).toBeVisible({ timeout: 20_000 })
  expect(await shortOfTheRight(page, compared)).toBeLessThanOrEqual(60)
})

/** Which element has the screen, by its test id; empty while none has. */
const fullscreenTestId = (page: Page): Promise<string> =>
  page.evaluate(() => document.fullscreenElement?.getAttribute('data-testid') ?? '')

/** The analysis's incidence rows, as the server holds them. */
const incidenceOf = async (request: APIRequestContext, id: string): Promise<string> =>
  JSON.stringify(((await (await request.get(`/api/stress-analyses/${encodeURIComponent(id)}/incidence`)).json()) as
    { incidence: unknown[] }).incidence)

test('a stressor is ticked on the canvas filling the screen, its row and incidence docked beside it', async ({ page, request }) => {
  const { document } = await startAnalysis(request, 'Stress analysis — ticked full size')
  await tables(request, document)('stressors', [{ op: 'add', cells: { stressor: 'Forty promote at once', set: 'design' } }])
  await workspace(page, document, 'stressors')
  const row = page.locator('tr.st-row[data-row="S1"]')
  await row.locator('td').first().click()
  await expect(row).toHaveClass(/sel/)

  const canvas = page.getByTestId('workspace-canvas')
  await canvas.getByRole('button', { name: 'View fullscreen' }).click()
  await expect.poll(() => fullscreenTestId(page)).toBe('workspace-canvas')
  const dock = canvas.getByTestId('stressor-focus-dock')
  await expect(dock).toBeVisible()
  await expect(dock.locator('tr.st-row[data-row="S1"]')).toContainText('Forty promote at once')

  await element(page, SERVICE_ALIAS).click({ force: true })
  await expect(dock.getByTestId('incidence-grid')).toContainText('Repository Promotion Service')

  // Esc is the browser's own: it leaves fullscreen in its chrome, where a key Playwright sends to the page
  // may not reach. Where it does not, the page is left the way Esc leaves it, through `exitFullscreen`.
  await page.keyboard.press('Escape')
  if (await fullscreenTestId(page)) await page.evaluate(() => window.document.exitFullscreen())
  await expect.poll(() => fullscreenTestId(page)).toBe('')

  expect(await incidenceOf(request, document)).toContain(SERVICE)
  await expect(row).toHaveClass(/sel/)
  await expect(page.getByTestId('incidence-grid')).toContainText('Repository Promotion Service')
  await expect(canvas.locator('[data-marked]')).toHaveCount(1)
})

test('an adaptation stacked with its core idea shows it on its card and in the integration tick list', async ({ page, request }) => {
  const { document, naive_candidate: naive } = await startAnalysis(request, 'Stress analysis — core idea')
  await workspace(page, document, 'adaptations')
  await page.getByTestId('new-candidate').click()
  await page.getByLabel('Name').fill('Rule set')
  await page.getByTestId('new-candidate-description').fill('Rules move out of the code into a versioned rule set.')
  await page.getByRole('button', { name: 'Stack on Naive architecture' }).click()
  await expect.poll(async () => (await listedCandidates(request)).length).toBeGreaterThan(1)
  const stacked = ((await (await request.get('/api/candidates?limit=200')).json()) as
    { items: { id: string; parent: string | null; description: string }[] }).items
    .find((one) => one.parent === naive.record.id)
  expect(stacked?.description).toBe('Rules move out of the code into a versioned rule set.')
  candidates.unshift(stacked?.id ?? '')

  await page.getByRole('button', { name: 'Done sketching' }).click()
  await expect(page.getByTestId('adaptation-description')).toHaveText('Rules move out of the code into a versioned rule set.')
  // Edited in place under the operations' header, and read again on the card.
  await page.getByTestId('describe-candidate').click()
  await page.getByTestId('candidate-description-input').fill('Rules become versioned data.')
  await page.getByTestId('candidate-description-form').getByRole('button', { name: 'Save' }).click()
  await expect(page.getByTestId('adaptation-description')).toHaveText('Rules become versioned data.')
  await workspace(page, document, 'integration')
  await expect(page.getByTestId('integration-tab').locator('.chosen')).toContainText('Rules become versioned data.')
})

test('nothing is offered to stack on until the candidate it stacks on has been read', async ({ page, request }) => {
  const { naive_candidate: naive, document } = await startAnalysis(request, 'Stress analysis — stacked once read')
  // The analysis names the naive architecture and the list of candidates names it: held, the page knows neither.
  // Offered while the analysis was unread, a click posted a candidate whose parent was empty, refused with 422.
  let release = (): void => undefined
  const held = new Promise<void>((resolve) => { release = resolve })
  for (const read of [/\/api\/documents\/[^/?]+(\?|$)/, /\/api\/candidates(\?|$)/]) {
    await page.route(read, async (route) => {
      if (route.request().method() === 'GET') await held
      await route.continue()
    })
  }
  const posted: number[] = []
  page.on('response', (response) => {
    if (response.request().method() === 'POST' && /\/api\/candidates(\?|$)/.test(response.url())) posted.push(response.status())
  })
  await workspace(page, document, 'adaptations')
  const open = page.getByTestId('new-candidate')
  await expect(open).toBeVisible()
  await expect(open).toBeDisabled()

  release()
  await expect(open).toHaveText('New candidate on top of Naive architecture…')
  await open.click()
  await page.getByLabel('Name').fill('Rule set')
  await page.getByRole('button', { name: 'Stack on Naive architecture' }).click()
  await expect.poll(() => posted).toEqual([200])
  const stacked = ((await (await request.get('/api/candidates?limit=200')).json()) as
    { items: { id: string; parent: string | null }[] }).items.find((one) => one.parent === naive.record.id)
  candidates.unshift(stacked?.id ?? '')
  expect(stacked).toBeDefined()
})

test('the sketch fills the screen with its band, and its menu opens where it can be seen', async ({ page, request }) => {
  const { document } = await startAnalysis(request, 'Stress analysis — sketched full size')
  await workspace(page, document, 'naive')
  await page.getByTestId('sketch').click()
  const sketch = page.getByTestId('candidate-canvas')
  await expect(sketch.locator('g.lab-element').first()).toBeVisible()
  await sketch.getByRole('button', { name: 'View fullscreen' }).click()
  await expect.poll(() => fullscreenTestId(page)).toBe('candidate-canvas')
  await expect(sketch.getByTestId('done-sketching')).toBeVisible()

  // The browser paints nothing outside the element that has the screen: a menu opened in the body is not seen.
  await sketch.locator(`g.lab-element[data-alias="${SERVICE_ALIAS}"] .lab-grip`).click({ button: 'right', force: true })
  const menu = page.getByRole('dialog', { name: 'element' })
  await expect(menu).toBeVisible()
  expect(await menu.evaluate((element) => window.document.fullscreenElement?.contains(element) ?? false)).toBe(true)
  await page.keyboard.press('Escape')
  await page.evaluate(() => window.document.exitFullscreen())
  await expect.poll(() => fullscreenTestId(page)).toBe('')
})

test('the judge walk goes with the canvas when it fills the screen', async ({ page, request }) => {
  const { document } = await startAnalysis(request, 'Stress analysis — judged full size')
  await tables(request, document)('stressors', [{ op: 'add', cells: { stressor: 'Promotion volume halves', set: 'test' } }])
  await workspace(page, document, 'stressors')
  const section = page.getByTestId('test-set')
  await section.locator('button.head').click()
  await section.locator('[data-judge="naive"]').click()
  await expect(page.getByTestId('judge-walk')).toBeVisible()

  const canvas = page.getByTestId('workspace-canvas')
  await canvas.getByRole('button', { name: 'View fullscreen' }).click()
  await expect.poll(() => fullscreenTestId(page)).toBe('workspace-canvas')
  await expect(canvas.getByTestId('judge-walk')).toBeVisible()
  await expect(canvas.getByTestId('stressor-focus-dock')).toHaveCount(0)

  await page.evaluate(() => window.document.exitFullscreen())
  await expect.poll(() => fullscreenTestId(page)).toBe('')
  await expect(section.getByTestId('judge-walk')).toBeVisible()
})

