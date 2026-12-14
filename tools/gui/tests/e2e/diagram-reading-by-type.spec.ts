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
  await expect(page.getByTestId('reader-hint')).toContainText('From a lifeline, reach follows the messages it sends')
  await expect(page.getByTestId('reader-hint')).not.toContainText('with the flow')

  await page.locator('.svg-wrap g.participant-head[data-qualified-name="queue"]').first().click()
  await expect(page.getByTestId('reader-subject')).toHaveText('Write Request Queue')
  await expect(page.getByTestId('reader-follows')).toContainText('while that message keeps it active')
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
  await expect(page.getByTestId('reader-hint')).toContainText('Reach follows the flow from a step')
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
