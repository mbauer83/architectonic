/**
 * @verifies REQ@1795678685.0iGUiHR  edit a diagram on its canvas
 *
 * Save of a canvas session is a patch: one card moved on a data-type diagram is written by
 * `PATCH /api/diagrams/{id}`, whose body names the move and does not restate the diagram. The diagram is the
 * spec's own, so the layout it stores is nobody else's fixture.
 */
import { expect, test, type Locator } from '@playwright/test'
import { ownedDiagram } from './ownedDiagram'

const own = ownedDiagram({
  diagram_type: 'datatype',
  name: 'A session saved by patch',
  diagram_entities: {
    classifier: [
      { id: 'art', label: 'Artifact', classifier_kind: 'class' },
      { id: 'doc', label: 'Document', classifier_kind: 'class' },
      { id: 'tag', label: 'Tag', classifier_kind: 'class' },
    ],
    _connections: [
      { id: 'g1', conn_type: 'dt-generalization', source: 'doc', target: 'art' },
      { id: 't1', conn_type: 'dt-association', source: 'doc', target: 'tag' },
    ],
  },
})

/** What a replacement states and a patch must not: the diagram itself. */
const RESTATES_THE_DIAGRAM = ['name', 'diagram_type', 'entity_ids', 'connection_ids', 'diagram_entities', 'commands']

const boxOf = async (shape: Locator) => {
  const box = await shape.boundingBox()
  if (!box) throw new Error('not drawn')
  return box
}

test('a card moved and saved is one PATCH naming the move, and the diagram is not restated', async ({ page }) => {
  const address = `/api/diagrams/${encodeURIComponent(own.id())}`
  await page.goto(`/diagrams/${encodeURIComponent(own.id())}`)
  await expect(page.locator('.svg-wrap svg')).toBeVisible({ timeout: 30_000 })
  await page.getByTestId('diagram-edit').click()
  const editor = page.getByTestId('structure-canvas-editor')
  await expect(editor).toHaveAttribute('data-ready', 'true', { timeout: 30_000 })
  const tag = editor.locator('g.entity').filter({ hasText: 'Tag' }).locator('rect').first()
  const before = await boxOf(tag)
  const from = { x: before.x + before.width / 2, y: before.y + before.height / 2 }

  await page.mouse.move(from.x, from.y)
  await page.mouse.down()
  await page.mouse.move(from.x + 12, from.y + 6, { steps: 3 })
  await page.mouse.move(from.x + 220, from.y + 140, { steps: 10 })
  await expect(page.getByText(/^Move Tag/)).toBeVisible()
  await page.mouse.up()
  await expect(page.getByTestId('layout-state')).toContainText('Arranged by hand', { timeout: 30_000 })

  const writes: { method: string; body: Record<string, unknown> }[] = []
  page.on('request', (request) => {
    const written = ['PUT', 'PATCH'].includes(request.method())
    if (written && decodeURIComponent(new URL(request.url()).pathname).startsWith(decodeURIComponent(address))) {
      writes.push({ method: request.method(), body: request.postDataJSON() as Record<string, unknown> })
    }
  })
  const answered = page.waitForResponse((response) =>
    response.request().method() === 'PATCH' && decodeURIComponent(new URL(response.url()).pathname)
      === decodeURIComponent(address))
  await page.getByRole('button', { name: 'Save', exact: true }).click()
  const answer = await (await answered).json() as { wrote: boolean }

  expect(answer.wrote).toBe(true)
  expect(writes.map((one) => one.method)).toEqual(['PATCH'])
  const body = writes[0].body
  expect(Object.keys(body).filter((key) => RESTATES_THE_DIAGRAM.includes(key))).toEqual([])
  expect(body.parts).toEqual([])
  expect(typeof body.base_revision).toBe('string')
  const moved = (body.layout_patch as { elements: Record<string, unknown> }).elements
  expect(Object.keys(moved)).toHaveLength(1)

  const stored = await (await page.request.get(address)).json() as {
    layout: { elements: Record<string, unknown> }
    diagram_entities: { classifier: { label: string }[] }
  }
  expect(Object.keys(stored.layout.elements)).toHaveLength(3)
  expect(stored.diagram_entities.classifier.map((one) => one.label).sort()).toEqual(['Artifact', 'Document', 'Tag'])
})
