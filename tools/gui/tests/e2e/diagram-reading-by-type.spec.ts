/**
 * The Reading panel offers what the diagram's type declares (B221 d, e): the reach it says a reader follows
 * there, a flow only where its picture can show one, and nothing where it declares no reading.
 *
 * The panel offered one reach and one flow on every picture. On a sequence a lifeline "reached" every message
 * touching it, sent or received, as incoming, and a message only its two lifelines; on an activity a step
 * reached its lane. The type now says what is followed (`GET /api/diagram-types`, `reading`): on a sequence
 * what sets off what; on an activity the flow from a step, never its lane. Neither picture can show a flow
 * moving, so on neither is one offered.
 *
 * On diagrams of its own.
 */
import { writeFileSync } from 'node:fs'
import { expect, test, type Page } from '@playwright/test'
import { writeToBroadcast } from './fixtures/sequenceWriteToBroadcast'
import { ownedDiagram } from './ownedDiagram'

const SHOTS = process.env.DIAG3_SHOTS

const sequence = ownedDiagram({ ...writeToBroadcast, name: 'Reading a sequence by what sets off what' })
const STEPS = ['receive', 'stock', 'pack', 'refuse', 'invoice']
const activity = ownedDiagram({
  diagram_type: 'activity',
  name: 'Reading an activity along its flow',
  diagram_entities: {
    swimlane: [{ id: 'shop', label: 'Shop' }],
    action: [
      { id: 'receive', label: 'Receive order' }, { id: 'pack', label: 'Pack parcel' },
      { id: 'refuse', label: 'Refuse order' }, { id: 'invoice', label: 'Send invoice' },
    ],
    decision: [{ id: 'stock', condition: 'In stock?', then_label: 'yes', else_label: 'no' }],
    _connections: [
      ...STEPS.map((step) => ({ id: `in-${step}`, conn_type: 'step-in-lane', source: step, target: 'shop' })),
      { id: 'f1', conn_type: 'step-flow', source: 'receive', target: 'stock' },
      { id: 'f2', conn_type: 'step-then', source: 'stock', target: 'pack' },
      { id: 'f3', conn_type: 'step-else', source: 'stock', target: 'refuse' },
      { id: 'f4', conn_type: 'step-flow', source: 'pack', target: 'invoice' },
    ],
  },
})

// "In stock?" merges into "Ship parcel" by its own flow: PlantUML draws the lines into it from the arms' ends.
const MERGE_STEPS = ['receive', 'stock', 'pack', 'wrap', 'refuse', 'ship']
const merging = ownedDiagram({
  diagram_type: 'activity',
  name: 'Reading an activity past a merge',
  diagram_entities: {
    swimlane: [{ id: 'shop', label: 'Shop' }],
    action: [
      { id: 'receive', label: 'Receive order' }, { id: 'pack', label: 'Pack parcel' }, { id: 'wrap', label: 'Wrap gift' },
      { id: 'refuse', label: 'Refuse order' }, { id: 'ship', label: 'Ship parcel' },
    ],
    decision: [{ id: 'stock', condition: 'In stock?', then_label: 'yes', else_label: 'no' }],
    _connections: [
      ...MERGE_STEPS.map((step) => ({ id: `in-${step}`, conn_type: 'step-in-lane', source: step, target: 'shop' })),
      { id: 'f1', conn_type: 'step-flow', source: 'receive', target: 'stock' },
      { id: 't1', conn_type: 'step-then', source: 'stock', target: 'pack' },
      { id: 'f2', conn_type: 'step-flow', source: 'pack', target: 'wrap' },
      { id: 'e1', conn_type: 'step-else', source: 'stock', target: 'refuse' },
      { id: 'm1', conn_type: 'step-flow', source: 'stock', target: 'ship' },
    ],
  },
})

// A decision in a lane of its own, its arms in others, no merge flow stated: the self-model's promotion activity.
const LANED = { a1: 'author', a2: 'backend', a3: 'verifier', d1: 'verifier', a4: 'backend', a5: 'author', a6: 'backend' }
const laned = ownedDiagram({
  diagram_type: 'activity',
  name: 'Reading an activity across lanes',
  diagram_entities: {
    swimlane: [{ id: 'author', label: 'Author' }, { id: 'backend', label: 'Backend' }, { id: 'verifier', label: 'Verifier' }],
    action: [
      { id: 'a1', label: 'Select work' }, { id: 'a2', label: 'Resolve conflicts' }, { id: 'a3', label: 'Check schemata' },
      { id: 'a4', label: 'Promote work' }, { id: 'a5', label: 'Submit for review' }, { id: 'a6', label: 'Block promotion' },
    ],
    decision: [{ id: 'd1', condition: 'Schemata agree?', then_label: 'yes', else_label: 'no' }],
    _connections: [
      ...Object.entries(LANED).map(([step, lane]) => ({ id: `in-${step}`, conn_type: 'step-in-lane', source: step, target: lane })),
      { id: 'f1', conn_type: 'step-flow', source: 'a1', target: 'a2' },
      { id: 'f2', conn_type: 'step-flow', source: 'a2', target: 'a3' },
      { id: 'f3', conn_type: 'step-flow', source: 'a3', target: 'd1' },
      { id: 't1', conn_type: 'step-then', source: 'd1', target: 'a4' },
      { id: 'f4', conn_type: 'step-flow', source: 'a4', target: 'a5' },
      { id: 'e1', conn_type: 'step-else', source: 'd1', target: 'a6' },
    ],
  },
})

// A fork whose arms join before the step it flows on to, and an end of its own.
const forked = ownedDiagram({
  diagram_type: 'activity',
  name: 'Reading an activity through a fork',
  diagram_entities: {
    swimlane: [{ id: 'shop', label: 'Shop' }],
    action: [
      { id: 'take', label: 'Take order' }, { id: 'pack', label: 'Pack parcel' }, { id: 'bill', label: 'Send bill' },
      { id: 'ship', label: 'Ship parcel' },
    ],
    fork: [{ id: 'split' }],
    end: [{ id: 'done' }],
    _connections: [
      ...['take', 'split', 'pack', 'bill', 'ship', 'done'].map((step) =>
        ({ id: `in-${step}`, conn_type: 'step-in-lane', source: step, target: 'shop' })),
      { id: 'f1', conn_type: 'step-flow', source: 'take', target: 'split' },
      { id: 'b1', conn_type: 'step-fork-branch', source: 'split', target: 'pack' },
      { id: 'b2', conn_type: 'step-fork-branch', source: 'split', target: 'bill' },
      { id: 'm1', conn_type: 'step-flow', source: 'split', target: 'ship' },
      { id: 'f2', conn_type: 'step-flow', source: 'ship', target: 'done' },
    ],
  },
})

const open = async (page: Page, id: string) => {
  await page.goto(`/diagrams/${encodeURIComponent(id)}`)
  await expect(page.locator('.svg-wrap svg')).toBeVisible({ timeout: 30_000 })
}
const shot = async (page: Page, name: string) => { if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}.png` }) }
/** The rows the panel lists as reached one way, by the heading they stand under. */
const reached = (page: Page, way: 'Incoming' | 'Outgoing') =>
  page.getByTestId('reader-drawn').locator('p.sub', { hasText: way }).locator('+ ul')
const drawn = (page: Page) => page.getByTestId('reader-drawn')

test('a sequence is read from a lifeline by the messages it sends and receives, with no flow offered', async ({ page }) => {
  await open(page, sequence.id())
  await expect(page.getByTestId('reader-hint')).toContainText('Reach follows the messages a lifeline sends and receives')
  await expect(page.getByTestId('reader-hint')).not.toContainText('with the flow')

  await page.locator('.svg-wrap g.participant-head[data-qualified-name="queue"]').first().click()
  await expect(page.getByTestId('reader-subject')).toHaveText('Write Request Queue')
  await expect(page.getByTestId('reader-follows')).toContainText('Reach follows the messages a lifeline sends and receives')
  await expect(page.getByTestId('reader-flow')).toHaveCount(0)

  // Received by the queue: incoming. Sent by it: outgoing. Before, all six stood under Incoming.
  await expect(drawn(page)).toContainText('3 incoming · 3 outgoing')
  for (const received of ['enqueue write', 'valid', 'committed + index refreshed']) {
    await expect(reached(page, 'Incoming')).toContainText(received)
  }
  for (const sent of ['verify: schema', 'publish verified change', 'broadcast model update']) {
    await expect(reached(page, 'Outgoing')).toContainText(sent)
  }
  await expect(reached(page, 'Outgoing')).not.toContainText('enqueue write')
  await shot(page, 'reading-sequence-lifeline')
})

test('a sequence is read from a message by what it sets off and what led to it', async ({ page }) => {
  await open(page, sequence.id())
  // m3, queue to verifier: "verify". It leads to the verifier and the reply it sets off; the queue sent it,
  // made active by "enqueue write".
  await page.locator('.svg-wrap g.message').nth(2).locator('text').first().click()
  await expect(page.getByTestId('reader-subject')).toContainText('verify: schema')
  await expect(drawn(page)).toContainText('2 incoming · 2 outgoing')
  await expect(reached(page, 'Outgoing')).toContainText('Model Verifier')
  await expect(reached(page, 'Outgoing')).toContainText('valid')
  await expect(reached(page, 'Incoming')).toContainText('Write Request Queue')
  await expect(reached(page, 'Incoming')).toContainText('enqueue write')
  // What the queue sends later is not reached by way of the queue.
  await expect(drawn(page)).not.toContainText('broadcast model update')
  await expect(page.locator('.svg-wrap g.message.reading-dim')).not.toHaveCount(0)
  await shot(page, 'reading-sequence-message')
})

test('an activity is read along the flow from a step, never to its lane, with no flow offered', async ({ page }) => {
  await open(page, activity.id())
  await expect(page.getByTestId('reader-hint')).toContainText('Reach follows the arrows between steps, not the lanes')
  await expect(page.getByTestId('reader-hint')).not.toContainText('with the flow')

  await page.locator('.svg-wrap svg text', { hasText: 'Receive' }).first().click()
  await expect(page.getByTestId('reader-subject')).toHaveText('Receive order')
  await expect(page.getByTestId('reader-flow')).toHaveCount(0)
  // One step out is the decision alone. Before, the lane stood beside it.
  await expect(drawn(page)).toContainText('0 incoming · 1 outgoing')
  await page.getByTestId('diagram-reader').getByRole('group', { name: /Outgoing/ }).getByRole('button', { name: 'all' })
    .click()
  for (const step of ['Pack parcel', 'Refuse order', 'Send invoice']) {
    await expect(reached(page, 'Outgoing')).toContainText(step)
  }
  // The decision is named by what the picture asks in it, not by its id.
  await expect(reached(page, 'Outgoing')).toContainText('In stock?')
  await expect(drawn(page)).not.toContainText('Shop')
  // The arrows the reach crossed stay at full strength; nothing else it left out is hidden.
  await expect(page.locator('.svg-wrap svg .reading-lit')).not.toHaveCount(0)
  await shot(page, 'reading-activity-step')

  await page.locator('.svg-wrap svg text', { hasText: 'Refuse' }).first().click()
  await expect(page.getByTestId('reader-subject')).toHaveText('Refuse order')
  await expect(drawn(page)).toContainText('1 incoming · 0 outgoing')
  // A decision's arm label belongs to its line: "yes" fades with the arm the reach left out, "no" stays with the
  // arm it crossed. Before, both stood at full strength whatever the reach.
  const arm = (label: string) => page.locator('.svg-wrap svg text').filter({ hasText: new RegExp(`^${label}$`) })
  await expect(arm('yes')).toHaveCount(1)
  await expect(arm('yes')).toHaveClass(/reading-dim/)
  await expect(arm('no')).not.toHaveClass(/reading-dim/)
  await shot(page, 'reading-activity-arm-labels')
})

test('past a merge, an activity reaches the steps whose lines run into it, on the page and in its file', async ({ page }, testInfo) => {
  await open(page, merging.id())
  await page.locator('.svg-wrap svg text', { hasText: 'Ship' }).first().click()
  await expect(page.getByTestId('reader-subject')).toHaveText('Ship parcel')
  // Before, the one step reached was the decision above the merge, and the two lines into it led from dimmed steps.
  await expect(drawn(page)).toContainText('2 incoming · 0 outgoing')
  for (const step of ['Wrap gift', 'Refuse order']) await expect(reached(page, 'Incoming')).toContainText(step)
  await expect(reached(page, 'Incoming')).not.toContainText('In stock?')
  for (const step of ['Wrap', 'Refuse']) {
    await expect(page.locator('.svg-wrap svg a', { hasText: step }).first()).not.toHaveClass(/reading-dim/)
  }
  // No stroke stands at full strength unless the reach crossed it.
  await expect(page.locator('.svg-wrap svg line[style*="stroke-width:1"]:not(.reading-lit):not(.reading-dim)'))
    .toHaveCount(0)
  await shot(page, 'reading-activity-merge')

  const answer = await page.request.get(`/api/diagrams/${encodeURIComponent(merging.id())}/portable`)
  expect(answer.ok()).toBe(true)
  const path = testInfo.outputPath('merge.html')
  writeFileSync(path, await answer.body())
  await page.goto(`file://${path}`)
  await page.locator('[data-reading-stop][aria-label^="Ship parcel"]').first().click({ force: true })
  const drawnInFile = page.locator('#pr-panel').getByTestId('reader-drawn')
  await expect(drawnInFile).toContainText('2 incoming · 0 outgoing')
  for (const step of ['Wrap gift', 'Refuse order']) await expect(drawnInFile).toContainText(step)
  await expect(page.locator('svg line[style*="stroke-width:1"]:not(.reading-lit):not(.reading-dim)')).toHaveCount(0)
})

/**
 * What a reading of the picture gets wrong, each as "what: x,y". A line the reading leaves at full strength that
 * ends in shapes it dimmed is an arrow leading nowhere. A step it shows, other than the one selected, that no
 * full-strength line reaches stands apart from the reach that found it. And the shapes no step owns — PlantUML's
 * start and stop circles, its merge diamonds and join bars — stand at full strength exactly where a full-strength
 * line meets them: never lit beside faded lines, never faded under a lit one.
 */
const misreadings = (page: Page, picture: string): Promise<string[]> => page.locator(picture).first().evaluate((svg) => {
  const dimmed = (from: Element): boolean => {
    for (let at: Element | null = from; at && at !== svg; at = at.parentElement) if (at.classList.contains('reading-dim')) return true
    return false
  }
  const selected = (shape: Element): boolean => shape.classList.contains('svg-selected')
  type Box = { x: number, y: number, width: number, height: number }
  const near = (end: { x: number, y: number }, box: Box): boolean =>
    end.x >= box.x - 6 && end.x <= box.x + box.width + 6 && end.y >= box.y - 6 && end.y <= box.y + box.height + 6
  const at = ({ x, y }: { x: number, y: number }) => `${Math.round(x)},${Math.round(y)}`
  const shapes = [...svg.querySelectorAll<SVGGraphicsElement>('rect, polygon, ellipse')]
    .map((shape) => ({ shape, box: shape.getBBox() }))
    .filter(({ shape, box }) => Math.max(box.width, box.height) > 6 && box.width > 0 && box.height > 0
      && !(shape.getAttribute('style') ?? '').includes('stroke:none'))
  const steps = shapes.filter(({ shape }) => shape.hasAttribute('data-reading-stop'))
  const unowned = shapes.filter(({ shape }) => !shape.closest('[data-reading-stop], [data-entity-id]')
    && (shape.tagName === 'ellipse' || (shape.getAttribute('style') ?? '').includes('stroke-width:0.5')
      || Math.min(shape.getBBox().width, shape.getBBox().height) <= 8))
  const ends = (lines: SVGLineElement[]) => lines.flatMap((line) => [[line.x1, line.y1], [line.x2, line.y2]]
    .map(([x, y]) => ({ x: x.baseVal.value, y: y.baseVal.value })))
  const all = [...svg.querySelectorAll<SVGLineElement>('line[style*="stroke-width:1"]')]
  const lit = ends(all.filter((line) => !dimmed(line)))
  const found: string[] = []
  for (const end of lit) {
    const under = [...steps, ...shapes].filter(({ box }) => near(end, box))
    if (under.length > 0 && under.every(({ shape }) => dimmed(shape))) found.push(`lit line into faded: ${at(end)}`)
  }
  for (const { shape, box } of steps) {
    if (!dimmed(shape) && !selected(shape) && !lit.some((end) => near(end, box))) found.push(`shown step with no lit line: ${at(box)}`)
  }
  for (const { shape, box } of unowned) {
    const met = lit.some((end) => near(end, box))
    if (met === dimmed(shape)) found.push(`${shape.tagName} ${met ? 'faded under a lit line' : 'lit beside faded lines'}: ${at(box)}`)
  }
  return found
})

/** Selects each of the picture's steps in turn and answers, by step, what its reading gets wrong. */
const misreadSteps = async (page: Page, picture: string): Promise<string[]> => {
  // The steps' stops: the keyboard reaches each relation's line after them, which selects the relation.
  const stops = page.locator(`${picture} [data-reading-stop]:not([data-reading-relation])`)
  const found: string[] = []
  for (let index = 0; index < await stops.count(); index += 1) {
    const stop = stops.nth(index)
    const label = await stop.getAttribute('aria-label') ?? ''
    // A lane is followed by nothing: its reading fades every line, and so has none to get wrong.
    if (label.includes(', swimlane,')) continue
    await stop.click({ force: true })
    const name = label.split(', ')[0] || `stop ${index}`
    // A click at the middle of what draws a step selects it: an end's inner dot took the click and selected nothing.
    await expect(page.locator(`${picture} .reading-dim`).first(), `${name} is read when clicked`).toBeAttached()
    for (const wrong of await misreadings(page, picture)) found.push(`${name}: ${wrong}`)
  }
  return found
}

test('a reach lights the lines and shapes between the steps it shows, and only those, on the page and in the file', async ({ page }, testInfo) => {
  for (const diagram of [forked, laned, merging, activity]) {
    await open(page, diagram.id())
    // At one step either way, as the panel opens: a lit line into a faded step read as an arrow leading nowhere, a
    // fork's arms ran into its join bar at full strength while their lines from the bar on stayed faded, and the
    // start, the stop and every merge diamond stood at full strength whatever the reach.
    expect.soft(await misreadSteps(page, '.svg-wrap svg'), diagram.id()).toEqual([])
    const answer = await page.request.get(`/api/diagrams/${encodeURIComponent(diagram.id())}/portable`)
    expect(answer.ok()).toBe(true)
    const path = testInfo.outputPath(`${diagram.id().split('.')[1]}.html`)
    writeFileSync(path, await answer.body())
    await page.goto(`file://${path}`)
    expect.soft(await misreadSteps(page, '.pr-canvas svg'), path).toEqual([])
  }
})

test('where the type declares no reading, the panel is not offered and the note says so', async ({ page }) => {
  // The catalogue answering that a sequence offers none: the sidebar asks the declaration, not the type's name.
  await page.route('**/api/diagram-types', async (route) => {
    const answer = await route.fetch()
    const types = await answer.json() as { key: string; reading: unknown }[]
    await route.fulfill({
      response: answer, json: types.map((one) => (one.key === 'sequence' ? { ...one, reading: null } : one)),
    })
  })
  await open(page, sequence.id())
  await expect(page.getByTestId('reader-not-offered')).toContainText('Not offered for this diagram type')
  await expect(page.getByTestId('reader-hint')).toHaveCount(0)

  await page.locator('.svg-wrap g.participant-head[data-qualified-name="queue"]').first().click()
  await expect(page.locator('.svg-wrap .svg-selected')).not.toHaveCount(0)
  await expect(page.getByTestId('diagram-reader')).toHaveCount(0)
  await expect(page.locator('.svg-wrap .reading-dim')).toHaveCount(0)
  await shot(page, 'reading-not-offered')
})
