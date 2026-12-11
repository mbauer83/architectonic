/**
 * Two sessions editing one diagram, each with something unsaved: the first save is written; the second session
 * is told the diagram was changed elsewhere, and its save — made from what it read before the first — is
 * refused rather than written over it, with the reason and a Reload that reads the diagram as it is now. The
 * canvas sends the revision it read with every save (`base_revision`).
 *
 * On a diagram of its own, made and removed here, so the self-model's diagrams are not changed.
 */
import { expect, test, type Browser, type Page } from '@playwright/test'

const MEMBERS = ['PRC@1712870400.0Rz5Ex.promote-artifacts', 'SRV@1712870400.Uv9Wx9.repository-promotion-service']
let diagram = ''

test.beforeAll(async ({ request }) => {
  const made = await request.post('/api/diagrams', { data: {
    diagram_type: 'archimate-layered', name: 'Concurrent saves', entity_ids: MEMBERS, connection_ids: [],
    dry_run: false,
  } })
  expect(made.ok(), await made.text()).toBe(true)
  diagram = (await made.json()).artifact_id
})

test.afterAll(async ({ request }) => {
  if (diagram) await request.delete(`/api/diagrams/${encodeURIComponent(diagram)}?dry_run=false`)
})

const session = async (browser: Browser): Promise<Page> => {
  const page = await (await browser.newContext()).newPage()
  await page.goto(`/diagrams/${encodeURIComponent(diagram)}`)
  await page.getByTestId('diagram-edit').click()
  await expect(page.getByTestId('layout-lab-canvas').locator('g.lab-element').first()).toBeVisible()
  return page
}

/** Add an element the panel offers, as an unsaved change. */
const add = async (page: Page, nth: number) => {
  const member = page.getByRole('region', { name: 'Add from model' }).locator('button[draggable=true]').nth(nth)
  const preview = page.waitForResponse(response => response.url().endsWith('/layout/geometry/preview'))
  await member.focus()
  await member.press('Enter')
  expect((await preview).ok()).toBe(true)
}
const save = async (page: Page) => {
  await page.getByTestId('edit-save').click()
  const confirm = page.getByRole('button', { name: 'Confirm and save' })
  if (await confirm.isVisible()) await confirm.click()
}

test('the second of two sessions saving one diagram is told, refused if it saves, and offered a reload', async ({ browser }) => {
  const first = await session(browser)
  const second = await session(browser)
  // Both have something unsaved before either saves: a session with nothing unsaved follows the other's save.
  await add(second, 1)

  const written = first.waitForResponse(response => response.request().method() === 'PUT')
  await add(first, 0)
  await save(first)
  expect((await written).status()).toBe(200)

  // Told as soon as the first is written, with what it has not saved left as it is.
  const bar = second.getByTestId('diagram-edit-bar')
  await expect(bar.getByRole('alert')).toContainText('changed elsewhere')
  await expect(bar.getByTestId('edit-reload')).toBeVisible()
  await expect(second.getByTestId('change-count')).not.toHaveText('No changes')

  // Saved all the same, it is refused rather than written over the first.
  const refused = second.waitForResponse(response => response.request().method() === 'PUT')
  await save(second)
  expect((await refused).status()).toBe(409)
  await expect(bar.getByRole('alert')).toContainText('changed since it was read')
  await bar.getByTestId('edit-reload').click()
  await expect(bar.getByTestId('edit-reload')).toHaveCount(0)
  await expect(second.getByTestId('change-count')).toHaveText('No changes')
})
