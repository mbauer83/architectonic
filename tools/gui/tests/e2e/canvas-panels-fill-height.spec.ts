/**
 * @verifies REQ@1795678685.0iGUiHR  edit a diagram on its canvas
 *
 * A panel beside a canvas that owns the screen fills the height it is given: the lists in it — what is one step
 * away, what the diagram draws — share that height rather than stopping at the cap they have in a page's flow.
 */
import { expect, test, type Locator, type Page } from '@playwright/test'

const DIAGRAM = 'ARC@1783185029.4Ayzz3.one-enterprise-repository-many-engagements'
const SHOTS = process.env.E2E_SHOTS

test.use({ viewport: { width: 1920, height: 1080 } })

/** The lowest edge of what *panel* lists, against the panel's own bottom edge. */
const fills = async (panel: Locator, lists: Locator): Promise<void> => {
  // Once the screen is the canvas's: the panel is laid out again as the window grows into it.
  await expect.poll(async () => (await panel.boundingBox())?.height ?? 0).toBeGreaterThan(900)
  const box = (await panel.boundingBox())!
  const bottoms = await lists.evaluateAll((all) => all.map((one) => one.getBoundingClientRect().bottom))
  expect(Math.max(...bottoms)).toBeGreaterThan(box.y + box.height - 40)
}
const shoot = async (page: Page, name: string) => {
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}.png` })
}

test('the diagram edit panel is over a fullscreen canvas while it is open, its lists to the bottom', async ({ page }) => {
  await page.goto(`/diagrams/${DIAGRAM}`)
  await page.getByRole('button', { name: 'Edit', exact: true }).click()
  await expect(page.locator('.content-canvas')).toBeAttached()
  await page.getByRole('button', { name: 'View fullscreen' }).click()
  const host = page.getByTestId('diagram-canvas-host')
  const sidebar = host.locator('aside.sidebar')
  await expect(sidebar).toBeVisible()
  await expect(sidebar.locator('.member-picker')).toBeVisible()
  await fills(sidebar, sidebar.locator('.member-picker, .ent-list'))
  await shoot(page, 'diagram-edit-fullscreen-panel')
})

test('the sketch panel of a candidate lists what is one step away to its bottom on a fullscreen canvas', async ({ page, request }) => {
  const started = await request.post('/api/stress-analyses', {
    data: { title: 'Stress analysis — panel height', naive: { name: 'Naive architecture', diagram: DIAGRAM } },
  })
  expect(started.ok(), await started.text()).toBe(true)
  const body = await started.json() as { document: string; naive_candidate: { record: { id: string } } }
  try {
    await page.goto(`/documents/${encodeURIComponent(body.document)}/workspace?tab=naive`)
    await page.getByTestId('sketch').click()
    const canvas = page.getByTestId('candidate-canvas')
    await expect(canvas.locator('.content-canvas')).toBeAttached()
    await page.getByTestId('sketch-panel-toggle').click()
    await canvas.locator('g.lab-element .lab-grip').first().click({ force: true })
    await canvas.getByRole('button', { name: 'View fullscreen' }).click()
    const panel = canvas.locator('.sketch-panel')
    await expect(panel.locator('.member-picker')).toBeVisible()
    await fills(panel, panel.locator('.member-picker'))
    await shoot(page, 'sketch-fullscreen-panel')
  } finally {
    await request.delete(`/api/documents/${encodeURIComponent(body.document)}?dry_run=false`)
    await request.delete(`/api/candidates/${encodeURIComponent(body.naive_candidate.record.id)}?dry_run=false`)
  }
})
