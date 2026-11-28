/**
 * @verifies REQ@1795678685.0iGUiHR  edit a diagram on its canvas
 *
 * Canvas stage 4a, data-type (ACCEPTANCE-0.13.0-canvas DT-0 … DT-3, DT-5, DT-7 … DT-10, DT-12, DT-13, DT-23,
 * CC-B11, CC-L5, CC-L11): *Edit* opens the canvas in place with *Done* in the header; the paper's menu offers the
 * classifier kinds and no relation; a card's menu at a row boundary offers a field there; a primitive offers no
 * field; the one-line field entry suggests types and refuses a name the card has; `C` connects through the relation
 * chooser, whose refused choices are collapsed at the bottom; a new class is drawn and named in place; a kind change
 * that orphans fields asks first; deleting a classifier that types fields asks what they become, in a choice taken
 * as one step. The picture redraws from the server after every step.
 *
 * Nothing here saves: every session is left with nothing written.
 */
import { expect, test, type Locator, type Page } from '@playwright/test'

const datatype = 'DATATY@1782085920.9Nrbqf.artifact-persistence-model'
const card = (editor: Locator, alias: string) =>
  editor.locator(`g.entity[data-qualified-name$="${alias}"] rect`).first()
const ARTIFACT = '_CLF_1782085920_ShZ_Qq_artifact'
const ARTIFACT_ID = '_CLF_1786983687_foS_lP_artifact_id'
const FRONTMATTER = '_CLF_1782085920_GKQcVR_frontmatter'

const openEditor = async (page: Page): Promise<Locator> => {
  await page.addInitScript(() => window.localStorage.removeItem('arch.canvas.shapes-panel'))
  await page.goto(`/diagrams/${encodeURIComponent(datatype)}`)
  await expect(page.locator('.svg-wrap svg')).toBeVisible({ timeout: 30_000 })
  await page.getByTestId('diagram-edit').click()
  const editor = page.getByTestId('structure-canvas-editor')
  await expect(editor).toHaveAttribute('data-ready', 'true', { timeout: 30_000 })
  await expect(editor.locator('.svg-wrap svg')).toBeVisible()
  return editor
}

/** A point of a card: `dy` of its height down from its top, a little in from its left edge. */
const inCard = async (rect: Locator, dy: number) => {
  const box = await rect.boundingBox()
  if (!box) throw new Error('not drawn')
  return { x: box.x + Math.min(30, box.width / 3), y: box.y + box.height * dy }
}

test('Edit opens the canvas in place, with Done in the header and the type\'s hint under it (DT-0)', async ({
  page,
}) => {
  const editor = await openEditor(page)

  await expect(page.getByRole('button', { name: /Done/ })).toBeVisible()
  await expect(page.getByTestId('structure-canvas-hint')).toContainText('Drag from a card’s edge')
  await expect(editor).toHaveAttribute('data-arrangement', 'free')
  await page.screenshot({ path: 'test-results/dt-0-edit.png' })

  await page.getByRole('button', { name: /Done/ }).click()
  await expect(editor).toHaveCount(0)
})

test('the paper offers the classifier kinds and a package, and no relation (DT-1)', async ({ page }) => {
  const editor = await openEditor(page)
  const box = await editor.getByTestId('structure-canvas-picture').boundingBox()
  if (!box) throw new Error('no picture')

  await page.mouse.click(box.x + 12, box.y + 4, { button: 'right' })
  const menu = page.getByTestId('canvas-add-menu')
  for (const name of ['Class here', 'Data type here', 'Enumeration here', 'Primitive here', 'Interface here',
    'Package here', 'Class here, with a first field']) {
    await expect(menu.getByRole('menuitem', { name, exact: true })).toBeVisible()
  }
  await expect(menu.getByText(/Connect|Not here/)).toHaveCount(0)
  await page.screenshot({ path: 'test-results/dt-1-paper.png' })
})

test('inside a card between two rows the menu offers a field there; a primitive offers none (DT-2, DT-3)', async ({
  page,
}) => {
  const editor = await openEditor(page)

  const at = await inCard(card(editor, ARTIFACT), 0.55)
  await page.mouse.click(at.x, at.y, { button: 'right' })
  const menu = page.getByTestId('canvas-add-menu')
  await expect(menu.locator('.canvas-menu__heading')).toContainText(/Inside Artifact, after/i)
  await expect(menu.getByRole('menuitem', { name: /^Field here/ })).toBeVisible()
  await expect(menu.getByRole('menuitem', { name: /^Connect Artifact to…/ })).toBeVisible()
  await page.screenshot({ path: 'test-results/dt-2-card.png' })
  await page.keyboard.press('Escape')

  const primitive = await inCard(card(editor, ARTIFACT_ID), 0.5)
  await page.mouse.click(primitive.x, primitive.y, { button: 'right' })
  await expect(menu.getByRole('menuitem', { name: /^Field here/ })).toHaveCount(0)
  await expect(menu.getByRole('menuitem', { name: /Make it a data type/ })).toBeVisible()
  await page.screenshot({ path: 'test-results/dt-3-primitive.png' })
})

test('a field is typed in one line: types suggested, a name the card has refused, the field drawn (DT-8 – DT-10)',
  async ({ page }) => {
    const editor = await openEditor(page)
    const at = await inCard(card(editor, FRONTMATTER), 0.75)
    await page.mouse.click(at.x, at.y, { button: 'right' })
    await page.getByTestId('canvas-add-menu').getByRole('menuitem', { name: /^Field here/ }).click()

    const entry = page.getByTestId('canvas-line-entry')
    await entry.getByRole('textbox').fill('created_at : Str')
    await expect(entry.getByTestId('line-entry-suggestions')).toContainText('String')
    await page.screenshot({ path: 'test-results/dt-8-entry.png' })

    await entry.getByRole('textbox').fill('keywords : String')
    await page.keyboard.press('Enter')
    await expect(entry.getByTestId('line-entry-refused')).toContainText('Frontmatter already has a field ‘keywords’')

    await entry.getByRole('textbox').fill('created_at : String [0..1]')
    await page.keyboard.press('Enter')
    await expect(entry).toHaveCount(0)
    await expect(editor.locator('.svg-wrap svg')).toContainText('created_at', { timeout: 30_000 })
    await expect(editor.locator('.svg-wrap svg')).not.toContainText('{\'kind\'')
    await expect(page.getByText('1 change')).toBeVisible()
    await page.screenshot({ path: 'test-results/dt-8-added.png' })
  })

test('C connects through the relation chooser: permitted first, refused collapsed at the bottom (DT-12)', async ({
  page,
}) => {
  const editor = await openEditor(page)
  const at = await inCard(card(editor, FRONTMATTER), 0.5)
  await page.mouse.click(at.x, at.y, { button: 'right' })
  const menu = page.getByTestId('canvas-add-menu')
  await menu.getByRole('menuitem', { name: /^Connect Frontmatter to…/ }).click()
  await page.getByTestId('canvas-add-menu').getByRole('menuitem', { name: 'Artifact', exact: true }).click()

  const chooser = page.getByText('Frontmatter → Artifact')
  await expect(chooser).toBeVisible()
  await expect(page.getByText(/Frontmatter is associated with Artifact · association/)).toBeVisible()
  await expect(page.getByText(/Not possible/)).toBeVisible()
  await page.screenshot({ path: 'test-results/dt-12-chooser.png' })
})

test('a new class is drawn and named in place (DT-5)', async ({ page }) => {
  const editor = await openEditor(page)
  const box = await editor.getByTestId('structure-canvas-picture').boundingBox()
  if (!box) throw new Error('no picture')
  await page.mouse.click(box.x + 12, box.y + 4, { button: 'right' })
  await page.getByTestId('canvas-add-menu').getByRole('menuitem', { name: 'Class here', exact: true }).click()

  const naming = page.getByTestId('canvas-in-place-name')
  await expect(naming).toBeVisible({ timeout: 30_000 })
  await page.keyboard.type('Revision')
  await page.keyboard.press('Enter')
  await expect(editor.locator('.svg-wrap svg')).toContainText('Revision', { timeout: 30_000 })
  await page.screenshot({ path: 'test-results/dt-5-named.png' })
})

test('deleting a classifier that types fields asks what they become, in a choice taken as one step (DT-23, CC-B11)',
  async ({ page }) => {
    const editor = await openEditor(page)
    const at = await inCard(card(editor, ARTIFACT_ID), 0.5)
    await page.mouse.click(at.x, at.y, { button: 'right' })
    await page.getByTestId('canvas-add-menu').getByRole('menuitem', { name: /^Delete ArtifactId…/ }).click()

    const prompt = page.getByTestId('canvas-choice-prompt')
    await expect(prompt.getByRole('heading', { name: 'Delete ArtifactId?' })).toBeVisible()
    await expect(prompt).toContainText(/\d+ fields? on this diagram (is|are) typed by it/)
    await expect(prompt).toContainText('identity key')
    await expect(prompt.getByRole('button', { name: 'Cancel' })).toBeFocused()
    await expect(prompt.getByText('Leave them untyped')).toBeVisible()
    await prompt.getByTestId('choice-value').selectOption({ label: 'Artifact' })
    await page.screenshot({ path: 'test-results/dt-23-choice.png' })

    await prompt.getByTestId('choice-action').click()
    await expect(prompt).toHaveCount(0)
    await expect(card(editor, ARTIFACT_ID)).toHaveCount(0, { timeout: 30_000 })
    await expect(page.getByText('1 change')).toBeVisible()
    await page.keyboard.press('Control+z')
    await expect(card(editor, ARTIFACT_ID)).toHaveCount(1, { timeout: 30_000 })
  })

test('fields left untyped read with no type, tagged amber, and Save stays open (DT-26)', async ({ page }) => {
  const editor = await openEditor(page)
  const at = await inCard(card(editor, ARTIFACT_ID), 0.5)
  await page.mouse.click(at.x, at.y, { button: 'right' })
  await page.getByTestId('canvas-add-menu').getByRole('menuitem', { name: /^Delete ArtifactId…/ }).click()
  const prompt = page.getByTestId('canvas-choice-prompt')
  await prompt.getByText('Leave them untyped').click()
  await prompt.getByTestId('choice-action').click()

  await expect(card(editor, ARTIFACT_ID)).toHaveCount(0, { timeout: 30_000 })
  await expect(editor.getByTestId('canvas-notice').filter({ hasText: 'artifact_id untyped' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Save', exact: true })).toBeEnabled()
  await page.screenshot({ path: 'test-results/dt-26-untyped.png' })
})

test('a kind change that would orphan fields asks once, listing them; Cancel keeps the kind (DT-7)', async ({
  page,
}) => {
  const editor = await openEditor(page)
  const at = await inCard(card(editor, FRONTMATTER), 0.2)
  await page.mouse.click(at.x, at.y)
  const kind = page.getByTestId('canvas-properties').locator('[data-field="classifier_kind"] select')
  await kind.selectOption('enumeration')

  const asked = page.getByTestId('canvas-counted-deletion')
  await expect(asked.getByRole('heading', { name: 'Make Frontmatter an enumeration?' })).toBeVisible()
  await expect(asked).toContainText(/An enumeration holds literals, not fields\. Frontmatter has \d+ fields:/)
  await expect(asked.getByRole('button', { name: 'Change kind and remove them' })).toBeVisible()
  await page.screenshot({ path: 'test-results/dt-7-asks.png' })
  await asked.getByRole('button', { name: 'Cancel' }).click()
  await expect(asked).toHaveCount(0)
  await expect(kind).toHaveValue('datatype')
  await expect(page.getByText('No changes')).toBeVisible()

  await kind.selectOption('enumeration')
  await asked.getByRole('button', { name: 'Change kind and remove them' }).click()
  await expect(editor.locator('.svg-wrap svg')).not.toContainText('keywords', { timeout: 30_000 })
  await expect(page.getByText('1 change')).toBeVisible()
  await expect(editor.getByRole('alert')).toHaveCount(0)
})

test('naming a card as a classifier the workspace has warns under the name, and Enter still names it (DT-6)',
  async ({ page }) => {
    const editor = await openEditor(page)
    const box = await editor.getByTestId('structure-canvas-picture').boundingBox()
    if (!box) throw new Error('no picture')
    await page.mouse.click(box.x + 12, box.y + 4, { button: 'right' })
    await page.getByTestId('canvas-add-menu').getByRole('menuitem', { name: 'Class here', exact: true }).click()

    const naming = page.getByTestId('canvas-in-place-name')
    await expect(naming).toBeVisible({ timeout: 30_000 })
    await page.keyboard.type('Entity')
    await expect(naming.getByTestId('label-form-warning')).toHaveText(/A classifier named Entity .*\(W333\)/)
    await page.screenshot({ path: 'test-results/dt-6-warning.png' })
    await page.keyboard.press('Enter')
    await expect(naming).toHaveCount(0)
    await expect(page.getByText('1 change')).toBeVisible()
  })

test('a composition\'s end multiplicity is typed in one field, "*" on the whole refused while typing (DT-14, DT-22)',
  async ({ page }) => {
    const editor = await openEditor(page)
    const line = editor.locator('g.link[data-link-type="composition"] path').first()
    const box = await line.boundingBox()
    if (!box) throw new Error('no composition drawn')
    await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2, { button: 'right' })
    const menu = page.getByTestId('canvas-add-menu')
    await expect(menu.getByRole('menuitem', { name: /^Attach an association class/ })).toBeVisible()
    const ends = menu.getByRole('menuitem', { name: /^Multiplicity at / })
    await expect(ends).toHaveCount(2)
    await ends.first().click()

    const entry = page.getByTestId('canvas-line-entry')
    await entry.getByRole('textbox').fill('')
    await expect(entry.getByTestId('line-entry-suggestions')).toContainText('n..m')
    await entry.getByRole('textbox').fill('1..0')
    await expect(entry.getByTestId('line-entry-refused')).toContainText('‘1..0’ is not a multiplicity')
    await entry.getByRole('textbox').fill('*')
    await expect(entry.getByTestId('line-entry-refused')).toContainText('at most 1')
    await page.screenshot({ path: 'test-results/dt-14-refused.png' })
    await page.keyboard.press('Enter')
    await expect(entry).toBeVisible()
    await entry.getByRole('textbox').fill('0..1')
    await expect(entry.getByTestId('line-entry-refused')).toHaveCount(0)
    await page.keyboard.press('Enter')
    await expect(entry).toHaveCount(0)
    await expect(page.getByText('1 change')).toBeVisible()
    await expect(editor.locator('g.link[data-link-type="composition"]').first()).toContainText('0..1', {
      timeout: 30_000 })
  })

test('a field goes at once, said in a notice whose Undo brings it back (DT-18, CC-B9)', async ({ page }) => {
  const editor = await openEditor(page)
  const at = await inCard(card(editor, ARTIFACT), 0.4)
  await page.mouse.click(at.x, at.y, { button: 'right' })
  const remove = page.getByTestId('canvas-add-menu').getByRole('menuitem', { name: /^Delete field / })
  const field = /^Delete field (\S+)/.exec(await remove.innerText())?.[1] ?? ''
  expect(field).not.toBe('')
  await remove.click()

  const notice = page.locator('.toast').filter({ hasText: `Field ${field} deleted` })
  await expect(notice).toBeVisible()
  await expect(notice).toContainText('Undo available.')
  await expect(editor.locator('.svg-wrap svg')).not.toContainText(field, { timeout: 30_000 })
  await page.screenshot({ path: 'test-results/dt-18-notice.png' })
  await notice.getByRole('button', { name: 'Undo' }).click()
  await expect(editor.locator('.svg-wrap svg')).toContainText(field, { timeout: 30_000 })
  await expect(page.getByText('No changes')).toBeVisible()
})
