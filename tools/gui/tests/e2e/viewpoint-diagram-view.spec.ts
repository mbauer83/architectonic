import type { APIRequestContext } from '@playwright/test'

import { test, expect } from './coverage-fixture'

/**
 * The ad-hoc `diagram` execution representation renders through the same viewport
 * (pan/zoom, fixed-height container, resizable sidebar) and click-to-select interactivity
 * as a real persisted diagram — a large population must stay resizable/navigable rather
 * than expanding the page to its native SVG size, and entities must be selectable from a
 * sidebar exactly like `DiagramDetailView.vue`'s.
 */

test.beforeEach(async ({ context }) => {
  await context.addInitScript(() => {
    localStorage.setItem('arch_group_model-project', 'platform-core')
  })
})

/** Writes *data* at *path* for real, asking until the write path's index has caught up; answers the new id. */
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

/** A viewpoint drawn as a diagram, over the entities whose name matches *pattern* (`like`). */
const namedViewpoint = (slug: string, pattern: string) => ({
  definition: {
    slug, version: 1, name: slug, representation_types: ['archimate-layered'],
    query: {
      query_schema: 1,
      entity_criteria: { kind: 'group', conjunction: 'and', children: [
        { kind: 'condition', attribute: 'name', comparator: 'like', value: pattern },
      ] },
      connections: { traversal: 'both' },
    },
    presentation: { representation: 'diagram' },
  },
  dry_run: false,
})

test.describe('the viewport over a population the spec owns', () => {
  /**
   * Both populations are the spec's own, so what they render does not move with the repository. They used to read
   * the motivation and application-structure viewpoints of the self-model, and what those drew changed as it
   * grew. The tall one is a chain of serving relations, which lays out taller than any window; the small one
   * is two elements.
   */
  const RUN = Date.now().toString(36)
  const TALL = 'viewport-tall-e2e'
  const SMALL = 'viewport-small-e2e'
  const CHAIN = 10
  const made: string[] = []

  test.beforeAll(async ({ request }) => {
    const element = async (name: string) => {
      const id = await written(request, '/api/entities', { artifact_type: 'application-component', name })
      made.push(id)
      return id
    }
    const chain: string[] = []
    for (let at = 1; at <= CHAIN; at += 1) chain.push(await element(`Viewport tall ${RUN} ${String(at).padStart(2, '0')}`))
    for (let at = 1; at < chain.length; at += 1) {
      await written(request, '/api/connections', {
        source_entity: chain[at - 1], connection_type: 'archimate-serving', target_entity: chain[at],
      })
    }
    await element(`Viewport small ${RUN} 1`)
    await element(`Viewport small ${RUN} 2`)
    for (const [slug, pattern] of [[TALL, `Viewport tall ${RUN}%`], [SMALL, `Viewport small ${RUN}%`]]) {
      const saved = await request.post('/api/viewpoints', { data: namedViewpoint(slug, pattern) })
      expect(saved.ok(), await saved.text()).toBe(true)
    }
  })

  test.afterAll(async ({ request }) => {
    for (const slug of [TALL, SMALL]) await request.delete(`/api/viewpoints/${slug}?dry_run=false`)
    for (const id of made) {
      await expect.poll(async () => (await request.delete(`/api/entities/${encodeURIComponent(id)}?dry_run=false`)).ok(),
        { timeout: 30_000 }).toBe(true)
    }
  })

  test('a large viewpoint diagram renders inside a bounded, resizable viewport with a working entity sidebar', async ({ page }) => {
    await page.goto(`/viewpoints/${TALL}/diagram`)
    await expect(page.getByText(new RegExp(`entities:\\s*${CHAIN}\\b`, 'i'))).toBeVisible({ timeout: 15000 })

    const container = page.locator('.img-container')
    // The count arrives as soon as the query resolves; the *picture* is a PlantUML render, which the page
    // itself says "can take a while".
    await expect(container).toBeVisible({ timeout: 30_000 })
    const picture = container.locator('.svg-wrap svg')
    await expect(picture).toBeVisible({ timeout: 30_000 })
    const containerBox = await container.boundingBox()
    expect(containerBox).not.toBeNull()
    // The picture is taller than the window would hold, and the container is clamped to a sane viewport height
    // rather than grown to the diagram's native size.
    const native = await picture.evaluate((svg) => (svg as SVGSVGElement).viewBox.baseVal.height)
    expect(native).toBeGreaterThan(900)
    expect(containerBox!.height).toBeLessThan(Math.min(native, 1000))

    await expect(page.locator('.sb-title', { hasText: 'Entities' })).toBeVisible()

    const firstEntity = page.locator('.ent-list .ent-item').first()
    const entityName = (await firstEntity.textContent())?.trim()
    expect(entityName).toContain(`Viewport tall ${RUN}`)
    await firstEntity.click()
    await expect(page.locator('.det-name', { hasText: entityName ?? '' })).toBeVisible()
    await expect(page.getByText('Explore in graph')).toBeVisible()
  })

  test('a diagram-representation viewpoint with only a small population still shows a usable, bounded viewport', async ({ page }) => {
    await page.goto(`/viewpoints/${SMALL}/diagram`)
    await expect(page.getByText(/entities:\s*2\b/i)).toBeVisible({ timeout: 15000 })
    await expect(page.locator('.img-container')).toBeVisible({ timeout: 30_000 })
    await expect(page.locator('.sb-title', { hasText: 'Entities' })).toBeVisible()
  })
})

test('a population past the renderer ceiling says so, and says what to do instead', async ({ page }) => {
  // The refusal is the backend's, it names the counts and the alternatives, and none of it reached
  // the reader: the diagram call's error envelope was stringified while only the *execution* call's
  // was passed to the display, so a viewpoint that had simply outgrown the renderer showed the bare
  // fallback title. Asserted on the prose rather than on any count, because which viewpoints are
  // over the ceiling is a fact about the model and changes as it grows.
  //
  // Which viewpoint is over the ceiling is also a fact about the model: none of the self-model's is,
  // since the ceiling became 400. So the diagram call goes to the backend as an inline query over the
  // whole model, which is over it; the refusal on screen is still the backend's own, in its envelope.
  await page.route('**/api/viewpoints/execute-diagram', (route) => route.continue({
    postData: JSON.stringify({ query: {} }),
  }))
  await page.goto('/viewpoints/layered/diagram')
  await expect(page.locator('.exec-error-title')).toHaveText(/too large for diagram rendering/i, { timeout: 30_000 })
  await expect(page.locator('.exec-error-detail')).toHaveText(/table representation|narrow the scope/i)
})

test.describe('derived connections', () => {
  /**
   * The population is the spec's own, so what it renders does not move with the repository: a whole
   * composing a part, and the part serving a client. ArchiMate derives that the whole serves the client,
   * so the client's incoming derived relations reach the part directly and the whole by derivation, and
   * the diagram draws that derived arrow. It used to anchor on an element of the self-model, and broke
   * when an edit to the model changed the shape of what four hops reached.
   */
  const RUN = Date.now().toString(36)
  const ANCHOR = `Derived client ${RUN}`
  const made: string[] = []

  test.beforeAll(async ({ request }) => {
    const element = async (name: string) => {
      const id = await written(request, '/api/entities', { artifact_type: 'application-component', name })
      made.push(id)
      return id
    }
    const whole = await element(`Derived whole ${RUN}`)
    const part = await element(`Derived part ${RUN}`)
    const client = await element(ANCHOR)
    await written(request, '/api/connections', {
      source_entity: whole, connection_type: 'archimate-composition', target_entity: part,
    })
    await written(request, '/api/connections', {
      source_entity: part, connection_type: 'archimate-serving', target_entity: client,
    })
  })

  test.afterAll(async ({ request }) => {
    for (const id of made) {
      await expect.poll(async () => (await request.delete(`/api/entities/${encodeURIComponent(id)}?dry_run=false`)).ok(),
        { timeout: 30_000 }).toBe(true)
    }
  })

  // Mirrors the shipped `element-dependents` definition's query exactly (a single
  // entity-id anchor parameter, `traversal: derived` incoming inclusion, `max_hops: 4`)
  // but with `presentation.representation: diagram` instead of `exploration`, since this
  // spec is specifically about the diagram surface's click-to-select/witness-chain UX.
  test.beforeEach(async ({ request }) => {
    await request.post('/api/viewpoints', {
      data: {
        definition: {
          slug: 'diagram-view-derived-e2e', version: 1, name: 'Diagram View Derived E2E',
          representation_types: ['archimate-layered'],
          query: {
            query_schema: 1,
            entity_criteria: { kind: 'group', conjunction: 'and', children: [{ kind: 'condition', attribute: 'id', comparator: 'eq', value: { from: 'parameter', name: 'anchor' } }] },
            include_connected: [{ direction: 'incoming', traversal: 'derived', max_hops: 4 }],
            connections: { traversal: 'both' },
            parameters: [{ name: 'anchor', type: 'entity-id', description: 'anchor entity' }],
          },
          presentation: { representation: 'diagram' },
        },
        dry_run: false,
      },
    })
  })

  test.afterEach(async ({ request }) => {
    await request.delete('/api/viewpoints/diagram-view-derived-e2e?dry_run=false')
  })

  // Where GraphViz crashes laying a diagram out, the backend draws it again without what it failed on and says so
  // in the answer's warnings (`drawn_crash.RECOVERIES`). Which shapes crash is a fact about the GraphViz installed:
  // none found crashes 14.1, which CI and the image run, so the crash itself is held by the backend's tests through
  // the real renderer. Here the backend's own picture of the spec's population is served with the sentence it sends
  // after a recovery, and the page must show both: the picture, and why its lines may look different.
  test('a picture drawn after the layout engine failed is shown with the reason', async ({ page }) => {
    const said = 'GraphViz, the layout engine, failed to draw this diagram\'s lines at right angles, so they are drawn '
      + 'without them'
    await page.route('**/api/viewpoints/execute-diagram', async (route) => {
      const response = await route.fetch()
      const body = await response.json() as { warnings: string[] }
      await route.fulfill({ response, json: { ...body, warnings: [...body.warnings.filter((w) => w !== said), said] } })
    })
    await page.goto('/viewpoints/diagram-view-derived-e2e/diagram')
    await page.getByPlaceholder(/select an entity for anchor/i).fill(ANCHOR)
    await page.locator('[data-result]', { hasText: ANCHOR }).first().click()
    await page.getByRole('button', { name: 'Run' }).click()

    await expect(page.locator('.svg-wrap svg')).toBeVisible({ timeout: 15000 })
    await expect(page.locator('.diagram-warning', { hasText: said })).toBeVisible()
  })

  test('a derived connection arrow is selectable and shows its witness chain in the sidebar', async ({ page }) => {
    await page.goto('/viewpoints/diagram-view-derived-e2e/diagram')
    await expect(page.getByPlaceholder(/select an entity for anchor/i)).toBeVisible()
    await page.getByPlaceholder(/select an entity for anchor/i).fill(ANCHOR)
    // The result of that name: the list the field opens with on focus is shown until the search answers.
    await page.locator('[data-result]', { hasText: ANCHOR }).first().click()
    await page.getByRole('button', { name: 'Run' }).click()

    await expect(page.getByText(/entities:\s*2\b/i)).toBeVisible({ timeout: 15000 })

    // `data-certainty` (set once the style overlay applies) and `data-conn-id` (set once
    // click-to-select interactivity attaches) land via two independent async chains off the
    // same render — wait for both together, not just the style marker, or the click can
    // race ahead of the listener actually being attached. A coordinate-based `.click()`
    // (even `force: true`) hit-tests the element's bounding-box CENTER against real pixels,
    // which for a thin curved connector path can land on a visually overlapping entity
    // instead — `dispatchEvent('click')` fires directly on the resolved element, bypassing
    // hit-testing entirely, matching what the click listener itself actually responds to.
    const derivedEdge = page.locator('[data-certainty][data-conn-id]').first()
    await expect(derivedEdge).toBeVisible({ timeout: 15000 })
    await derivedEdge.dispatchEvent('click')

    await expect(page.locator('.det-derived')).toBeVisible()
    await expect(page.locator('.chain-prose')).toBeVisible()
    // At least one clickable entity link in the resolved witness chain.
    await expect(page.locator('.chain-entity').first()).toBeVisible()
  })
})
