/**
 * @verifies REQ@1795678685.0iGUiHR  edit a diagram on its canvas
 *
 * Canvas stage 4c, activity (ACCEPTANCE-0.13.0-canvas AC-19, CC-B8): a diagram stored with a W050 — a three-step
 * partition reached from three decision arms, so the picture draws its later steps once per arm — opens on the canvas
 * with the finding amber at its steps, said to be the stored diagram's own, and Save is not held by it: a step the
 * session takes can be saved.
 *
 * On a diagram of its own, made and removed here, so the self-model's diagrams are not changed.
 */
import { expect, test } from '@playwright/test'
import { label } from './activityCanvas'

let diagram = ''

const edge = (kind: string, source: string, target: string) =>
  ({ id: `${kind}-${source}-${target}`, conn_type: kind, source, target })
const actions = ['start', 'a1', 'a2', 'a3', 'p1', 'p2', 'p3', 'done']

test.beforeAll(async ({ request }) => {
  const made = await request.post('/api/diagrams', { data: {
    diagram_type: 'activity', name: 'Overdrawn block', entity_ids: [], connection_ids: [], dry_run: false,
    diagram_entities: {
      swimlane: [{ id: 'L1', label: 'You' }, { id: 'L2', label: 'System' }],
      action: actions.map((id) => ({ id, label: `Step ${id}` })),
      decision: ['d1', 'd2', 'd3'].map((id) => ({ id, condition: `${id}?`, then_label: 'y', else_label: 'n' })),
      partition: [{ id: 'blk', label: 'Block' }],
      _connections: [
        edge('step-flow', 'start', 'a1'), edge('step-flow', 'a1', 'd1'), edge('step-then', 'd1', 'a2'),
        edge('step-else', 'd1', 'p1'), edge('step-flow', 'a2', 'd2'), edge('step-then', 'd2', 'a3'),
        edge('step-else', 'd2', 'p1'), edge('step-flow', 'a3', 'd3'), edge('step-then', 'd3', 'done'),
        edge('step-else', 'd3', 'p1'), edge('step-flow', 'p1', 'p2'), edge('step-flow', 'p2', 'p3'),
        ...['p1', 'p2', 'p3'].map((step) => edge('step-contains', 'blk', step)),
        ...[...actions, 'd1', 'd2', 'd3'].map((step) => edge('step-in-lane', step, 'L1')),
      ],
    },
  } })
  expect(made.ok(), await made.text()).toBe(true)
  diagram = (await made.json()).artifact_id
})

test.afterAll(async ({ request }) => {
  if (diagram) await request.delete(`/api/diagrams/${encodeURIComponent(diagram)}?dry_run=false`)
})

test('a W050 the stored diagram has is amber on open, said to be its own, and never holds Save (AC-19, CC-B8)',
  async ({ page }) => {
    await page.goto(`/diagrams/${encodeURIComponent(diagram)}`)
    await expect(page.locator('.svg-wrap svg')).toBeVisible({ timeout: 30_000 })
    await page.getByTestId('diagram-edit').click()
    const editor = page.getByTestId('structure-canvas-editor')
    await expect(editor).toHaveAttribute('data-ready', 'true', { timeout: 30_000 })

    const mark = editor.getByTestId('finding-mark-W050').first()
    await expect(mark).toBeVisible({ timeout: 20_000 })
    await expect(mark).toHaveAttribute('data-stored', 'true')
    await expect(mark).toHaveAttribute('title', /already in the stored diagram — reported, never blocks Save/)
    await expect(page.getByTestId('save-hold')).toHaveCount(0)
    await page.screenshot({ path: 'test-results/ac-19-stored-w050.png' })

    await label(editor, /^You$/).click()
    await page.keyboard.press('F2')
    const naming = page.getByTestId('canvas-in-place-name').getByRole('textbox')
    await naming.fill('Author')
    await naming.press('Enter')
    await expect(editor.getByText(/^1 change\b/)).toBeVisible({ timeout: 20_000 })
    await expect(page.getByRole('button', { name: /^Save/ })).toBeEnabled()
  })
