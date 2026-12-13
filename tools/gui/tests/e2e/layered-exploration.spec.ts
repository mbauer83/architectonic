import { test, expect } from './coverage-fixture'
import type { Page } from '@playwright/test'

/**
 * The layered-exploration and motivation-support flows: build an ephemeral (never saved)
 * view by selecting roots (by name/id, or by criteria) and pulling in indirectly-connected
 * neighbors of a chosen kind, with no YAML/formula/text query input anywhere. Execution
 * responses are mocked (matching the real backend's documented wire shape) so the
 * assertions are deterministic regardless of what derivable chains happen to exist in the
 * real dogfood repo at test time; the mocked shape itself is proven correct elsewhere
 * (viewpoints.test.ts's schema-decode regression test, and this session's live
 * verification against the real backend).
 */

test.beforeEach(async ({ context }) => {
  await context.addInitScript(() => {
    localStorage.setItem('arch_group_model-project', 'platform-core')
  })
})

const ROOT_ID = 'PRC@test.9AbC12.root-process'
const TECH_ID = 'NOD@test.3XyZ99.tech-node'
const CONN_A = 'CON@test.aaa'
const CONN_B = 'CON@test.bbb'
const CONN_C = 'CON@test.ccc'

/**
 * The execution's connection rows, as the server answers them. `relationship_standing` is required on
 * every row since the execution started saying whether the ontology derives a modelled connection
 * (961a5c6d), and is null for one the execution derived, as every row here is. Without it the decode
 * failed, `execute` rejected, and the page rendered nothing at all. Spelled once, so a field added to
 * the row is added in one place.
 */
const derivedRows = (rows: readonly Record<string, unknown>[]) =>
  rows.map((row) => ({ relationship_standing: null, ...row }))

/**
 * Roots by criteria, with one criterion stated. Empty criteria select nothing — they would start from every element —
 * so Render waits for one. The root criteria builder is the page's last: the first is the neighbour kind's.
 */
const startFromOneCriterion = async (page: Page) => {
  await page.getByRole('button', { name: 'By criteria' }).click()
  await page.getByRole('button', { name: '+ Add condition' }).last().click()
  await expect(page.getByRole('button', { name: 'Render' })).toBeEnabled()
}

const executionResult = (overrides: Partial<Record<string, unknown>> = {}) => {
  const result: Record<string, unknown> = {
    slug: null, version: null, query_schema: 1, repo_scope: 'both', executed_at: '2026-07-13T00:00:00Z',
    index_generation: 1,
    entities: [
      { id: ROOT_ID, name: 'Root Process', type: 'process', specialization_slugs: ['business-process'], group: 'platform-core', membership: 'primary' },
      { id: TECH_ID, name: 'Tech Node', type: 'technology-node', specialization_slugs: [], group: 'platform-core', membership: 'expanded' },
    ],
    connections: [
      {
        id: 'derived::archimate-association::x', type: 'archimate-association', source: TECH_ID, target: ROOT_ID,
        certainty: 'potential', hops: 3, via_connection_ids: [CONN_A, CONN_B, CONN_C],
      },
    ],
    total_entity_count: 2, returned_entity_count: 2, total_connection_count: 1, returned_connection_count: 1,
    truncated: false, entity_limit: 500, connection_limit: 1000, matrix_axes: null, warnings: [], duration_ms: 12.3,
    query_summary: 'mocked', ...overrides,
  }
  return { ...result, connections: derivedRows(result.connections as Record<string, unknown>[]) }
}

/**
 * No styling projection is mocked, because the page asks for none: it draws certainty with its own tokens.
 *
 * It used to fetch the server's projection beside every execution and wait for it. The mocked content then came
 * back at once while the projection executed the same query over the whole self-model — about 4.8 seconds for the
 * empty criteria these tests then rendered, against the 5-second wait of the assertion that follows a Render. Under
 * load that wait ran out, which is how the stale-finding test below failed one run in five.
 */

test.describe('layered view: quality flow', () => {
  test('selecting a root by name/id renders only the selected element plus its indirectly connected technology neighbor, and a derived arrow shows witness-chain prose with clickable entity links', async ({ page }) => {
    await page.route('**/api/entity-display-search*', (route) =>
      route.fulfill({ json: { items: [{
        artifact_id: ROOT_ID, name: 'Root Process', artifact_type: 'process', domain: 'business',
        subdomain: '', status: 'active', display_alias: 'Root Process', element_type: 'process', element_label: 'Process',
      }], next_cursor: null } }))
    await page.route('**/api/entities/*/display-item*', (route) =>
      route.fulfill({ json: {
        artifact_id: ROOT_ID, name: 'Root Process', artifact_type: 'process', domain: 'business',
        subdomain: '', status: 'active', display_alias: 'Root Process', element_type: 'process', element_label: 'Process',
      } }))
    await page.route('**/api/viewpoints/execute', (route) => route.fulfill({ json: executionResult() }))
    // `{ items: [...] }`, not a bare array: the collection read answers with the house envelope, and
    // `ConnectionListResponseSchema` decodes that. A bare array fails the decode, the witness chain
    // comes back empty, and the only symptom is a dialog with no links in it.
    //
    // `specializations`, `metadata` and `associated_entities` are required by that decoder and were
    // absent here, so every record was rejected — the dialog then sat on "Loading witness chain…"
    // indefinitely. Spelled once, so a field added to the record is added in one place.
    const record = (fields: Record<string, unknown>) => ({
      version: '1', status: 'active', content_text: '',
      specializations: [], metadata: {}, associated_entities: [], ...fields,
    })
    const connectionList = (...items: unknown[]) => ({ json: { items, next_cursor: null, total: items.length } })
    const TECH_TO_HOP_ONE = record({
      artifact_id: CONN_A, source: TECH_ID, target: 'ENT@test.hop1', conn_type: 'archimate-serving',
      source_name: 'Tech Node', target_name: 'Hop One',
    })
    const HOP_ONE_TO_HOP_TWO = record({
      artifact_id: CONN_B, source: 'ENT@test.hop1', target: 'ENT@test.hop2', conn_type: 'archimate-composition',
      source_name: 'Hop One', target_name: 'Hop Two',
    })
    const HOP_TWO_TO_ROOT = record({
      artifact_id: CONN_C, source: 'ENT@test.hop2', target: ROOT_ID, conn_type: 'archimate-association',
      source_name: 'Hop Two', target_name: 'Root Process',
    })
    // Matched by reading the parsed query rather than by a URL glob. A glob has to spell the
    // percent-encoding of an artifact id and the order of the other parameters, and when it stops
    // matching the request falls through to the real backend and answers about a different entity —
    // which surfaces only as a dialog with no links in it, several assertions later.
    const connectionsFor: Record<string, unknown[]> = {
      [TECH_ID]: [TECH_TO_HOP_ONE],
      'ENT@test.hop1': [TECH_TO_HOP_ONE, HOP_ONE_TO_HOP_TWO],
      'ENT@test.hop2': [HOP_ONE_TO_HOP_TWO, HOP_TWO_TO_ROOT],
      [ROOT_ID]: [HOP_TWO_TO_ROOT],
    }
    await page.route('**/api/connections?*', (route) => {
      const entityId = new URL(route.request().url()).searchParams.get('entity_id') ?? ''
      return route.fulfill(connectionList(...(connectionsFor[entityId] ?? [])))
    })

    await page.goto('/graph/layered')
    await expect(page.getByRole('heading', { name: 'Build a layered view' })).toBeVisible()
    // No YAML or free-text query input anywhere on the page.
    await expect(page.locator('textarea')).toHaveCount(0)

    await page.getByPlaceholder('Search entities to add as roots…').fill('Root')
    await expect(page.locator('[data-result]').first()).toBeVisible()
    await page.locator('[data-result]').first().click()
    await expect(page.locator('.root-chip')).toContainText('Root Process')
    await page.getByRole('heading', { name: 'Build a layered view' }).click()
    await page.getByRole('button', { name: 'Render' }).click()

    await expect(page.locator('.rendered-entities')).toContainText('Root Process')
    await expect(page.locator('.rendered-entities')).toContainText('Tech Node')
    const renderedItems = await page.locator('.rendered-entities li').allTextContents()
    expect(renderedItems.sort()).toEqual(['Root Process', 'Tech Node'])

    await page.getByRole('button', { name: 'Explain' }).click()
    const dialog = page.getByRole('dialog', { name: 'Witness chain' })
    await expect(dialog).toBeVisible()
    await expect(dialog.getByRole('link', { name: 'Tech Node' })).toBeVisible()
    await expect(dialog.getByRole('link', { name: 'Hop One' })).toBeVisible()
    await expect(dialog.getByRole('link', { name: 'Hop Two' })).toBeVisible()
    await expect(dialog.getByRole('link', { name: 'Root Process' })).toBeVisible()
  })

  test('selecting roots by criteria (instead of by name/id) reaches the same execution path', async ({ page }) => {
    await page.route('**/api/viewpoints/execute', (route) => route.fulfill({ json: executionResult() }))

    await page.goto('/graph/layered')
    await startFromOneCriterion(page)
    // The criteria builder replaces the picker — still no free-text query input.
    await expect(page.locator('textarea')).toHaveCount(0)
    await page.getByRole('button', { name: 'Render' }).click()
    await expect(page.locator('.rendered-entities')).toContainText('Root Process')
  })
})

test.describe('stale-finding review after a re-run', () => {
  test('a previously-accepted candidate that no longer derives is listed individually and can be re-reviewed or removed', async ({ page }) => {
    let call = 0
    await page.route('**/api/viewpoints/execute', (route) => {
      call += 1
      const result = call === 1
        ? executionResult({
            connections: [{
              id: 'derived::archimate-association::x', type: 'archimate-association', source: TECH_ID, target: ROOT_ID,
              certainty: 'certain', hops: 2, via_connection_ids: [CONN_A, CONN_B],
            }],
          })
        : executionResult({ connections: [] })
      return route.fulfill({ json: result })
    })

    await page.goto('/graph/layered')
    await startFromOneCriterion(page)
    await page.getByRole('button', { name: 'Render' }).click()
    await expect(page.locator('.rendered-entities')).toContainText('Tech Node')

    // Re-run with the same params — this time the mocked response no longer includes the
    // certain (auto-accepted) derived candidate, so it goes stale.
    await page.getByRole('button', { name: 'Render' }).click()
    await expect(page.getByText('1 previously-accepted relationship no longer derives after this re-run:')).toBeVisible()
    await expect(page.getByText('Tech Node → Root Process (archimate-association)')).toBeVisible()

    await page.getByRole('button', { name: 'Re-review' }).click()
    await expect(page.getByRole('dialog', { name: 'Witness chain' })).toBeVisible()
    await page.getByRole('button', { name: 'Close' }).click()
    await expect(page.getByRole('dialog', { name: 'Witness chain' })).toHaveCount(0)

    await page.getByRole('button', { name: 'Remove', exact: true }).click()
    await expect(page.getByText(/previously-accepted relationship/)).toHaveCount(0)
  })
})

test.describe('a render superseded by a later one', () => {
  test('the answer that arrives last does not replace the render asked for last', async ({ page }) => {
    // The first execution is held until the second has been answered and drawn, then released: the order a slow
    // first query and a quick re-run reach the page in.
    let call = 0
    let releaseFirst: () => void = () => {}
    const firstHeld = new Promise<void>((resolve) => { releaseFirst = resolve })
    let firstAnswered: () => void = () => {}
    const firstDone = new Promise<void>((resolve) => { firstAnswered = resolve })
    await page.route('**/api/viewpoints/execute', async (route) => {
      call += 1
      if (call === 1) {
        await firstHeld
        await route.fulfill({ json: executionResult({
          connections: [{
            id: 'derived::archimate-association::x', type: 'archimate-association', source: TECH_ID, target: ROOT_ID,
            certainty: 'certain', hops: 2, via_connection_ids: [CONN_A, CONN_B],
          }],
        }) })
        firstAnswered()
        return
      }
      await route.fulfill({ json: executionResult({ connections: [] }) })
    })

    await page.goto('/graph/layered')
    await startFromOneCriterion(page)
    await page.getByRole('button', { name: 'Render' }).click()
    await expect.poll(() => call).toBe(1)
    await page.getByRole('button', { name: 'Render' }).click()
    await expect(page.locator('.rendered-entities')).toContainText('Tech Node')
    await expect(page.getByRole('heading', { name: 'Derived candidates' })).toHaveCount(0)

    const lateAnswer = page.waitForResponse((response) => response.url().endsWith('/api/viewpoints/execute'))
    releaseFirst()
    await firstDone
    await (await lateAnswer).finished()
    // A count of nothing is satisfied at once, so it cannot wait for the late answer to be drawn. Two frames after
    // the page has its body are: what it shows then must still be the second render's.
    await page.evaluate(() => new Promise<void>((resolve) => {
      requestAnimationFrame(() => requestAnimationFrame(() => resolve()))
    }))
    await expect(page.getByRole('heading', { name: 'Derived candidates' })).toHaveCount(0)
    await expect(page.getByText(/previously-accepted relationship/)).toHaveCount(0)
    await expect(page.locator('.rendered-entities')).toContainText('Tech Node')
  })
})

test.describe('motivation-support flow', () => {
  // A single goal's indirect support spanning three different domains — business (a
  // process), application (a service), and common (a function) — to prove the
  // "process/function/event/service/application" neighbor-type criteria genuinely spans
  // domains rather than only ever surfacing whatever one domain a narrower fixture would
  // happen to exercise.
  const BUSINESS_ID = 'PRC@test.biz1.supporting-process'
  const APPLICATION_ID = 'SVC@test.app1.supporting-application-service'
  const COMMON_ID = 'FNC@test.com1.supporting-function'

  test('selecting a goal renders indirect supporting elements across business, application, and common domains; toggling certainty inclusion and the legend distinguish certain from potential', async ({ page }) => {
    await page.route('**/api/entity-display-search*', (route) =>
      route.fulfill({ json: { items: [{
        artifact_id: ROOT_ID, name: 'A Goal', artifact_type: 'goal', domain: 'motivation',
        subdomain: '', status: 'active', display_alias: 'A Goal', element_type: 'goal', element_label: 'Goal',
      }], next_cursor: null } }))
    await page.route('**/api/entities/*/display-item*', (route) =>
      route.fulfill({ json: {
        artifact_id: ROOT_ID, name: 'A Goal', artifact_type: 'goal', domain: 'motivation',
        subdomain: '', status: 'active', display_alias: 'A Goal', element_type: 'goal', element_label: 'Goal',
      } }))
    await page.route('**/api/viewpoints/execute', (route) => route.fulfill({ json: executionResult({
      entities: [
        { id: ROOT_ID, name: 'A Goal', type: 'goal', specialization_slugs: [], group: 'platform-core', membership: 'primary' },
        { id: BUSINESS_ID, name: 'Supporting Process', type: 'business-process', specialization_slugs: [], group: 'platform-core', membership: 'expanded' },
        { id: APPLICATION_ID, name: 'Supporting Application Service', type: 'application-service', specialization_slugs: [], group: 'platform-core', membership: 'expanded' },
        { id: COMMON_ID, name: 'Supporting Function', type: 'function', specialization_slugs: ['business-function'], group: 'platform-core', membership: 'expanded' },
      ],
      connections: [
        {
          id: 'derived::archimate-realization::biz', type: 'archimate-realization', source: BUSINESS_ID, target: ROOT_ID,
          certainty: 'certain', hops: 2, via_connection_ids: [CONN_A],
        },
        {
          id: 'derived::archimate-realization::app', type: 'archimate-realization', source: APPLICATION_ID, target: ROOT_ID,
          certainty: 'potential', hops: 3, via_connection_ids: [CONN_B],
        },
        {
          id: 'derived::archimate-association::com', type: 'archimate-association', source: COMMON_ID, target: ROOT_ID,
          certainty: 'potential', hops: 3, via_connection_ids: [CONN_C],
        },
      ],
    }) }))

    await page.goto('/graph/layered')
    await page.getByRole('button', { name: 'Motivation support' }).click()
    await expect(page.getByText('Requirement / motivation element:')).toBeVisible()

    await page.getByPlaceholder('Search entities to add as roots…').fill('Goal')
    await expect(page.locator('[data-result]').first()).toBeVisible()
    await page.locator('[data-result]').first().click()
    await expect(page.locator('.root-chip')).toContainText('A Goal')
    await page.getByRole('heading', { name: 'Build a layered view' }).click()
    await page.getByRole('checkbox', { name: 'Include potential (uncertain' }).click()
    await page.getByRole('button', { name: 'Render' }).click()

    // All three domains' supporting elements render — not just whichever one domain a
    // narrower fixture would have exercised. Awaited first: `allTextContents` does not retry, and
    // reading it straight after the click raced the execution — invisibly, while the projection
    // was a local mock, and visibly once it became a real request.
    await expect(page.locator('.rendered-entities li')).toHaveCount(4)
    const renderedItems = await page.locator('.rendered-entities li').allTextContents()
    expect(renderedItems.sort()).toEqual([
      'A Goal', 'Supporting Application Service', 'Supporting Function', 'Supporting Process',
    ])

    // Legend distinguishes certain from potential.
    await expect(page.locator('.legend')).toContainText('Certain')
    await expect(page.locator('.legend')).toContainText('Potential')

    // Per-occurrence defaults: the one certain candidate (business) starts accepted, the
    // two potential candidates (application, common) start rejected until reviewed.
    const rows = page.locator('.candidate-row')
    await expect(rows).toHaveCount(3)
    const decisions = await rows.evaluateAll((els) =>
      els.map((el) => el.querySelector('.decision-btn')?.textContent?.trim()))
    expect(decisions.filter((d) => d === 'Accepted')).toHaveLength(1)
    expect(decisions.filter((d) => d === 'Rejected')).toHaveLength(2)
  })
})

test.describe('layered view: a starting point', () => {
  test('Render waits for picked elements or a criterion, and says which', async ({ page }) => {
    await page.goto('/graph/layered')
    const render = page.getByRole('button', { name: 'Render' })
    await expect(render).toBeDisabled()
    await expect(page.getByText('Pick elements to start from.')).toBeVisible()

    // Empty criteria select nothing: they used to start from every element of the repository.
    await page.getByRole('button', { name: 'By criteria' }).click()
    await expect(render).toBeDisabled()
    await expect(page.getByText('Add a criterion to choose where the view starts.')).toBeVisible()

    await page.getByRole('button', { name: '+ Add condition' }).last().click()
    await expect(render).toBeEnabled()
    await expect(page.getByText('Add a criterion to choose where the view starts.')).toHaveCount(0)
  })

  // The refusal is the server's envelope for an answer over its operation's budget (`response_too_large`), with
  // the API's own remedy in its message. It is answered here rather than earned: whether a query is over the
  // 1 MB budget is a fact about how large the repository is, and this spec read it off the self-model's size. The
  // page must name its own controls, not the API's `limit` and `connection_limit`.
  test('an answer too large to send says how to narrow it on this page', async ({ page }) => {
    const detail = {
      code: 'response_too_large',
      message: 'The answer is 1,572,864 bytes, over this operation\'s budget of 1,048,576; ask for less with limit, '
        + 'connection_limit. The answer is bounded by the settings viewpoints.execution_max_entities and '
        + 'viewpoints.execution_max_connections; lower them, or pass a smaller limit.',
      details: { budget_bytes: 1_048_576, response_bytes: 1_572_864, narrow_by: ['limit', 'connection_limit'] },
      request_id: '00000000000000000000000000000000',
    }
    await page.route('**/api/viewpoints/execute', (route) =>
      route.fulfill({ status: 422, contentType: 'application/json', body: JSON.stringify({ detail }) }))
    await page.goto('/graph/layered')
    await startFromOneCriterion(page)
    await page.getByRole('combobox', { name: 'comparator' }).last().selectOption('exists')
    await page.getByRole('checkbox', { name: 'Include potential (uncertain' }).check()

    await page.getByRole('button', { name: 'Render' }).click()

    const error = page.locator('.exec-error')
    await expect(error.getByText('The answer is too large to show')).toBeVisible()
    await expect(error).toContainText('1.5 MB')
    await expect(error).toContainText('Start from fewer elements')
    await expect(error).not.toContainText('limit')
    await expect(error).not.toContainText('setting')
    await expect(page.locator('.rendered-entities')).toHaveCount(0)
  })
})

// B93: the view was documented and routed, and linked from nowhere — a reader could only type its
// address. It is reached from the Viewpoints page, beside its sibling the Query model page: both run an
// unsaved viewpoint execution.
test('layered exploration is reachable from the viewpoints page', async ({ page }) => {
  await page.goto('/viewpoints')

  await page.getByTestId('layered-exploration-link').click()

  await expect(page).toHaveURL(/\/graph\/layered$/)
  await expect(page.getByRole('heading', { name: 'Build a layered view' })).toBeVisible()
})

// A failed execution says so: the page used to stay blank, the error held by the execution and never shown.
test.describe('layered view: a failed execution', () => {
  test('shows the execution error in place of a result', async ({ page }) => {
    await page.route('**/api/entity-display-search*', (route) =>
      route.fulfill({ json: { items: [{
        artifact_id: ROOT_ID, name: 'Root Process', artifact_type: 'process', domain: 'business',
        subdomain: '', status: 'active', display_alias: 'Root Process', element_type: 'process', element_label: 'Process',
      }], next_cursor: null } }))
    await page.route('**/api/entities/*/display-item*', (route) =>
      route.fulfill({ json: {
        artifact_id: ROOT_ID, name: 'Root Process', artifact_type: 'process', domain: 'business',
        subdomain: '', status: 'active', display_alias: 'Root Process', element_type: 'process', element_label: 'Process',
      } }))
    const detail = {
      code: 'traversal_time_budget_exceeded', message: 'The traversal exceeded its time budget.', details: null,
      request_id: '00000000000000000000000000000000',
    }
    await page.route('**/api/viewpoints/execute', (route) =>
      route.fulfill({ status: 400, contentType: 'application/json', body: JSON.stringify({ detail }) }))

    await page.goto('/graph/layered')
    await page.getByPlaceholder('Search entities to add as roots…').fill('Root')
    await page.locator('[data-result]').first().click()
    await expect(page.locator('.root-chip')).toContainText('Root Process')
    await page.getByRole('heading', { name: 'Build a layered view' }).click()
    await page.getByRole('button', { name: 'Render' }).click()

    await expect(page.getByText('The traversal exceeded its budget')).toBeVisible()
    await expect(page.locator('.rendered-entities')).toHaveCount(0)

    // A retry runs the same render again, and its result replaces the error.
    await page.unroute('**/api/viewpoints/execute')
    await page.route('**/api/viewpoints/execute', (route) => route.fulfill({ json: executionResult() }))
    await page.getByRole('button', { name: /Retry/ }).click()
    await expect(page.locator('.rendered-entities')).toContainText('Tech Node')
    await expect(page.getByText('The traversal exceeded its budget')).toHaveCount(0)
  })
})
