/**
 * Membership on the diagram editor's canvas: an addition is previewed and undone before saving, a new model
 * element is confirmed before it is written, and a picture drawn by hand refuses an addition's preview, as its
 * save would be refused.
 *
 * Additions are driven on a diagram of its own, made and removed here: whether an addition finds a clear
 * place is a matter of the arrangement it joins, and the self-model's arrangements are authored freely.
 */
import { expect, test } from '@playwright/test'

const diagram = 'ARC@1783185029.4Ayzz3.one-enterprise-repository-many-engagements'
const MEMBERS = ['PRC@1712870400.0Rz5Ex.promote-artifacts', 'SRV@1712870400.Uv9Wx9.repository-promotion-service']
let own = ''
/** An element the hand-drawn diagram does not draw. */
const ADDED = 'Reviewer'

test.beforeAll(async ({ request }) => {
  const made = await request.post('/api/diagrams', { data: {
    diagram_type: 'archimate-layered', name: 'Canvas membership', entity_ids: MEMBERS, connection_ids: [],
    dry_run: false,
  } })
  expect(made.ok(), await made.text()).toBe(true)
  own = (await made.json()).artifact_id
})

test.afterAll(async ({ request }) => {
  if (own) await request.delete(`/api/diagrams/${encodeURIComponent(own)}?dry_run=false`)
})

test('adding a neighbour previews its drawing and can be undone before saving', async ({ page }) => {
  await page.goto(`/diagrams/${encodeURIComponent(own)}`)
  await page.getByTestId('diagram-edit').click()
  const picker = page.getByRole('region', { name: 'Add from model' })
  const member = picker.locator('button[draggable=true]').first()
  const name = (await member.innerText()).replace('⠿', '').trim()
  const preview = page.waitForResponse(response => response.url().endsWith('/layout/geometry/preview'))
  await member.focus()
  await member.press('Enter')
  expect((await preview).ok()).toBe(true)
  await page.getByTestId('edit-undo').click()
  await expect(page.getByTestId('change-count')).toHaveText('No changes')
  await page.getByTestId('edit-redo').click()
  await page.getByTestId('change-count').click()
  await expect(page.getByTestId('change-list')).toContainText(name)
})


test('creating and connecting a model element requires confirmation and can be discarded', async ({ page }) => {
  await page.goto(`/diagrams/${encodeURIComponent(own)}`)
  await page.getByTestId('diagram-edit').click()
  const canvas = page.getByTestId('layout-lab-canvas')
  await canvas.click({button: 'right', position: {x: 3, y: 3}})
  const create = page.getByRole('dialog', {name: 'create'})
  await create.getByLabel('Filter element types').fill('role')
  await create.locator('[role="option"][data-type="role"]').click()
  const name = 'Canvas preview test'
  await create.getByLabel('Name', {exact: true}).fill(name)
  await create.getByRole('button', {name: 'Create draft'}).click()
  await expect(create).toHaveCount(0)
  const added = canvas.locator('g.lab-element').filter({hasText: name})
  await added.locator('.lab-grip').click({button: 'right'})
  await page.getByRole('menuitem', {name: 'Connect to…'}).click()
  await page.getByRole('dialog', {name: 'target'}).getByRole('option').nth(1).click()
  const relation = page.getByRole('dialog', {name:'relation'})
  // A draft has no relation in the model yet: the first type the ontology permits is chosen to create.
  await expect(relation.getByRole('radio', {checked: true})).toBeAttached()
  if (process.env.CANVAS_SHOTS) await page.screenshot({ path: `${process.env.CANVAS_SHOTS}/relation-dialog.png` })
  await relation.getByText('Description and attributes').click()
  await relation.getByLabel('Source cardinality').fill('1')
  await relation.getByLabel('Label', {exact: true}).fill('supports')
  await relation.getByRole('button', {name:'Keep relationship'}).click()
  await expect(relation).toHaveCount(0)
  await page.getByTestId('edit-save').click()
  await expect(page.getByTestId('change-list')).toContainText(name)
  await expect(page.getByRole('button', {name:'Confirm and save'})).toBeVisible()
  await page.getByTestId('edit-discard').click()
  // Discarding pending changes asks first.
  await page.getByTestId('discard-confirm').click()
  await expect(added).toHaveCount(0)
  await expect(page.getByTestId('change-count')).toHaveText('No changes')
})

test('a body written by hand keeps its boxes: the page says so, and an addition is refused before it is drawn', async ({ page }) => {
  await page.goto(`/diagrams/${encodeURIComponent(diagram)}`)
  await page.getByTestId('diagram-edit').click()
  const notice = page.getByTestId('edit-body-by-hand')
  await expect(notice).toContainText("This diagram's picture is drawn by hand.")
  // What the hand drew is named by labels and names, and stays folded until asked for.
  const details = notice.getByTestId('hand-drawn-details')
  await expect(details).not.toHaveAttribute('open')
  await expect(notice.getByText('Box "Team / Project A"')).toBeHidden()
  await details.locator('summary').click()
  await expect(notice.getByText('Box "Team / Project A"')).toBeVisible()
  expect(await notice.innerText()).not.toMatch(/[A-Z]{2,4}_\w+__\d/)
  // The preview of an addition is refused as its save would be: a generated picture would replace the hand's.
  const picker = page.getByRole('region', { name: 'Add from model' })
  await picker.getByTestId('edit-panel-search').fill(ADDED)
  const member = picker.getByTitle(`Add ${ADDED} to the diagram`, { exact: true })
  const preview = page.waitForResponse(response => response.url().endsWith('/layout/geometry/preview'))
  await member.focus()
  await member.press('Enter')
  expect((await preview).status()).toBe(400)
  const refusal = page.getByTestId('diagram-edit-bar').getByRole('alert')
  // In the editor's words, from what the hand drew: no field of the request, and the two ways on.
  await expect(refusal).toContainText('Not changed. This picture was drawn by hand')
  await expect(refusal).toContainText('the box “Team / Project A”')
  await expect(refusal).toContainText('Draw automatically…')
  expect(await refusal.innerText()).not.toContain('manual_layout')
  expect(await refusal.innerText()).not.toMatch(/[A-Z]{2,4}_\w+__\d/)
  await expect(page.getByTestId('change-count')).toHaveText('No changes')
  const stored = await (await page.request.get(`/api/diagrams/${encodeURIComponent(diagram)}`)).json()
  expect(stored.puml_source).toContain('rectangle "Team / Project A"')
})
