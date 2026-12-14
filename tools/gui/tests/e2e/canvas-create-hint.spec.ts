/**
 * @verifies REQ@1795678685.0iGUiHR  edit a diagram on its canvas
 *
 * Every canvas in edit mode says, in a corner of its window, how to add to it — right-click, and whichever other
 * openers it answers — in one line every canvas words the same way. The line is not a control: a press on it reaches
 * the picture beneath. A canvas that only reads says nothing of adding.
 */
import { expect, test, type Locator, type Page } from '@playwright/test'
import { ownedDiagram } from './ownedDiagram'
import { writeToBroadcast } from './fixtures/sequenceWriteToBroadcast'

const SHOTS = process.env.E2E_SHOTS
const shoot = async (page: Page, name: string) => {
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}.png` })
}
const hint = (page: Page) => page.getByTestId('canvas-create-hint')

const archimate = ownedDiagram({
  diagram_type: 'archimate-layered',
  name: 'Canvas create hint',
  entity_ids: ['FNC@1777399927.g3H3mK.apply-operations-to-staging'],
})
const sequence = ownedDiagram(writeToBroadcast)

/** The hint is words over the window: nothing under the pointer there is it. */
const passesPresses = async (page: Page, line: Locator) => {
  const box = (await line.boundingBox())!
  const under = await page.evaluate(([x, y]) => document.elementFromPoint(x, y)?.getAttribute('data-testid') ?? '',
    [box.x + box.width / 2, box.y + box.height / 2])
  expect(under).not.toBe('canvas-create-hint')
}

test('an ArchiMate view says how to add only once it is edited', async ({ page }) => {
  await page.goto(`/diagrams/${encodeURIComponent(archimate.id())}`)
  await expect(page.locator('.svg-wrap svg').first()).toBeVisible({ timeout: 30_000 })
  await expect(hint(page)).toHaveCount(0)
  await page.getByTestId('diagram-edit').click()
  await expect(hint(page)).toHaveText('To add: right-click · drag from Shapes')
  await passesPresses(page, hint(page))
  await shoot(page, 'archimate-edit')
})

for (const [kind, diagram] of [
  ['activity', () => 'ACT@1786234873.w_H9LsR.working-in-a-scratchpad-area'],
  ['sequence', () => sequence.id()],
  ['data-type', () => 'DATATY@1782085920.9Nrbqf.artifact-persistence-model'],
] as const) {
  test(`the ${kind} canvas says every opener it answers`, async ({ page }) => {
    await page.goto(`/diagrams/${encodeURIComponent(diagram())}`)
    await expect(page.locator('.svg-wrap svg').first()).toBeVisible({ timeout: 30_000 })
    await expect(hint(page)).toHaveCount(0)
    await page.getByTestId('diagram-edit').click()
    await expect(page.getByTestId('structure-canvas-editor')).toHaveAttribute('data-ready', 'true', { timeout: 30_000 })
    await expect(hint(page)).toHaveText(
      'To add: right-click · N or Shift+F10 at the selection · the + by the pointer · drag from Shapes')
    await passesPresses(page, hint(page))
    await shoot(page, `${kind}-edit`)
  })
}

test('a candidate architecture\'s sketch says how to add', async ({ page, request }) => {
  const written = await request.post('/api/candidates', { data: { record: { name: 'Create hint — candidate' } } })
  expect(written.ok(), await written.text()).toBe(true)
  const candidate = ((await written.json()) as { record: { id: string } }).record.id
  try {
    await page.goto(`/candidates/${encodeURIComponent(candidate)}`)
    await page.getByTestId('sketch').click()
    await expect(page.getByTestId('candidate-canvas').locator('.content-canvas')).toBeAttached({ timeout: 20_000 })
    await expect(hint(page)).toHaveText('To add: right-click')
    await shoot(page, 'candidate-sketch')
  } finally {
    await request.delete(`/api/candidates/${encodeURIComponent(candidate)}?dry_run=false`)
  }
})

test('a scratchpad says how to add', async ({ page, request }) => {
  await page.goto('/scratchpads')
  await page.getByTestId('new-scratchpad-name').fill(`Create hint ${Date.now().toString(36)}`)
  await page.getByRole('button', { name: 'New scratchpad' }).click()
  await expect(page.getByTestId('scratchpad-canvas')).toBeVisible({ timeout: 15_000 })
  const id = decodeURIComponent(page.url().split('/scratchpads/')[1])
  try {
    await expect(hint(page)).toHaveText('To add: right-click · double-click the paper')
    await expect(hint(page)).toBeInViewport()
    await shoot(page, 'scratchpad')
  } finally {
    await request.delete(`/api/scratchpads/${encodeURIComponent(id)}?dry_run=false`)
  }
})
