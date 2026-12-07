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
  await expect(page.getByTestId('structure-canvas-hint')).toContainText('Drag a card to move it')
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

test('Enter goes into a card\'s rows, the arrows walk them, Alt+↓ moves one, Esc goes back out (DT-27, DT-11)',
  async ({ page }) => {
    const editor = await openEditor(page)
    const head = await inCard(card(editor, ARTIFACT), 0.08)
    await page.mouse.click(head.x, head.y)
    await page.keyboard.press('Enter')

    const said = editor.getByTestId('canvas-said')
    await expect(said).toHaveText(/^In Artifact, field 1 of \d+: artifact_id/)
    await page.keyboard.press('ArrowDown')
    await expect(said).toHaveText(/^In Artifact, field 2 of \d+: name/)
    await page.keyboard.press('Alt+ArrowDown')
    await expect(said).toHaveText('name → 3rd (was 2nd)')
    await expect(page.getByText('1 change')).toBeVisible()
    await page.screenshot({ path: 'test-results/dt-27-rows.png' })
    await page.keyboard.press('Escape')
    await expect(page.getByTestId('canvas-properties-heading')).toHaveText('Artifact')
  })

test('Shift-click picks rows of one card, whose menu does to them together what may be done (DT-16)', async ({
  page,
}) => {
  const editor = await openEditor(page)
  const rect = card(editor, ARTIFACT)
  const first = await inCard(rect, 0.45)
  const second = await inCard(rect, 0.6)
  await page.keyboard.down('Shift')
  await page.mouse.click(first.x, first.y)
  await page.mouse.click(second.x, second.y)
  await page.keyboard.up('Shift')
  await expect(page.getByTestId('canvas-properties-heading')).toHaveText('2 selected')
  await page.mouse.click(second.x, second.y, { button: 'right' })

  const menu = page.getByTestId('canvas-add-menu')
  await expect(menu.locator('.canvas-menu__heading')).toHaveText(/2 fields of Artifact/i)
  await expect(menu.getByRole('menuitem', { name: /^Make identity/ })).toBeVisible()
  await expect(menu.getByRole('menuitem', { name: /^Delete 2 fields/ })).toBeVisible()
  await page.screenshot({ path: 'test-results/dt-16-rows.png' })
})

/** Press on `from`, move over `to` in steps, and leave the pointer there pressed. */
const dragOver = async (page: Page, from: { x: number; y: number }, to: { x: number; y: number }) => {
  await page.mouse.move(from.x, from.y)
  await page.mouse.down()
  await page.mouse.move(from.x + 12, from.y + 6, { steps: 3 })
  await page.mouse.move(to.x, to.y, { steps: 10 })
}

test('a Field dragged over a primitive is refused with a short text, and dropped on a card it opens there (DT-4)',
  async ({ page }) => {
    const editor = await openEditor(page)
    await page.getByTestId('shapes-toggle').click()
    const field = page.getByTestId('shapes-panel').locator('[data-kind="attribute"]')
    const from = await field.boundingBox()
    if (!from) throw new Error('no Field in the Shapes panel')

    await dragOver(page, { x: from.x + 20, y: from.y + from.height / 2 }, await inCard(card(editor, ARTIFACT_ID), 0.6))
    await expect(page.getByTestId('shapes-drag-preview')).toHaveClass(/refused/)
    await expect(page.getByTestId('shapes-drag-reason')).toHaveText(/a primitive holds no fields/)
    await page.screenshot({ path: 'test-results/dt-4-refused.png' })
    const onto = await inCard(card(editor, FRONTMATTER), 0.7)
    await page.mouse.move(onto.x, onto.y, { steps: 6 })
    await expect(page.getByTestId('shapes-drag-reason')).toHaveCount(0)
    await page.mouse.up()
    await expect(page.getByTestId('canvas-line-entry')).toBeVisible()
    await expect(page.getByText('No changes')).toBeVisible()
  })

test('a card dragged into a package becomes its member, and dragged out onto the paper leaves it (DT-20)', async ({
  page,
}) => {
  const editor = await openEditor(page)
  const paper = await editor.getByTestId('structure-canvas-picture').boundingBox()
  if (!paper) throw new Error('no picture')
  await page.mouse.click(paper.x + 12, paper.y + 4, { button: 'right' })
  await page.getByTestId('canvas-add-menu').getByRole('menuitem', { name: 'Package here', exact: true }).click()
  await expect(page.getByTestId('canvas-in-place-name')).toBeVisible({ timeout: 30_000 })
  await page.keyboard.type('Storage')
  await page.keyboard.press('Enter')
  const pkg = editor.locator('g.entity, g.cluster').filter({ hasText: 'Storage' }).first()
  await expect(pkg).toBeVisible({ timeout: 30_000 })

  const into = await pkg.boundingBox()
  if (!into) throw new Error('package not drawn')
  await dragOver(page, await inCard(card(editor, FRONTMATTER), 0.5), { x: into.x + into.width / 2,
    y: into.y + into.height / 2 })
  await expect(page.getByText('Into Storage')).toBeVisible()
  await page.mouse.up()
  const member = editor.locator(`g.entity[data-qualified-name$="${FRONTMATTER}"]`)
  await expect(member).toHaveAttribute('data-qualified-name', /_package/, { timeout: 30_000 })
  // The package, the membership, and where the card was dropped (DT-28).
  await expect(page.getByText('3 changes')).toBeVisible()
  await page.screenshot({ path: 'test-results/dt-20-member.png' })

  await dragOver(page, await inCard(card(editor, FRONTMATTER), 0.5), { x: paper.x + paper.width - 30,
    y: paper.y + paper.height - 30 })
  await expect(page.getByText('Out of Storage')).toBeVisible()
  await page.mouse.up()
  await expect(member).not.toHaveAttribute('data-qualified-name', /_package/, { timeout: 30_000 })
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

/** Where a card's outline is drawn on the screen. */
const boxOf = async (rect: Locator) => {
  const box = await rect.boundingBox()
  if (!box) throw new Error('not drawn')
  return box
}

test('a card dragged on the paper moves there, the picture arranged by hand; Undo puts it back (DT-28, CC-L3)',
  async ({ page }) => {
    const editor = await openEditor(page)
    const bar = page.getByTestId('layout-state')
    await expect(bar).toHaveText('Automatic layout')
    const before = await boxOf(card(editor, FRONTMATTER))

    await dragOver(page, await inCard(card(editor, FRONTMATTER), 0.5),
      { x: before.x + before.width + 200, y: before.y + 120 })
    await expect(page.getByText(/^Move Frontmatter/)).toBeVisible()
    await page.mouse.up()

    await expect(bar).toContainText('Arranged by hand', { timeout: 30_000 })
    const after = await boxOf(card(editor, FRONTMATTER))
    expect(after.x - before.x).toBeGreaterThan(150)
    await expect(page.getByText('1 change')).toBeVisible()
    await page.getByTestId('structure-changes').click()
    await expect(page.getByText('Layout changed')).toBeVisible()
    await page.screenshot({ path: 'test-results/dt-28-moved.png' })

    await page.getByRole('button', { name: 'Undo', exact: true }).click()
    await expect(bar).toHaveText('Automatic layout', { timeout: 30_000 })
    expect(Math.abs((await boxOf(card(editor, FRONTMATTER))).x - before.x)).toBeLessThan(2)
  })

test('a card being moved is outlined as a selected card is, at the same contrast (B176.5)', async ({ page }) => {
  const editor = await openEditor(page)
  const middle = await inCard(card(editor, FRONTMATTER), 0.5)
  await page.mouse.click(middle.x, middle.y)
  const selected = page.getByTestId('canvas-selected').first()
  await expect(selected).toBeVisible()
  const lookOf = (mark: Locator) => mark.evaluate((element) => {
    const style = getComputedStyle(element)
    return { width: style.borderTopWidth, colour: style.borderTopColor, line: style.borderTopStyle }
  })
  const selection = await lookOf(selected)
  const before = await boxOf(card(editor, FRONTMATTER))

  await dragOver(page, middle, { x: before.x + 120, y: before.y + 60 })
  const carried = editor.locator('[data-tone="carried"]')
  await expect(carried).toHaveCount(1)
  expect(await lookOf(carried)).toEqual(selection)
  await page.screenshot({ path: 'test-results/b176-5-carried.png' })
  await page.mouse.up()
})

test('at fit zoom a finding\'s mark beside the rightmost card is inside the picture (B176.4)', async ({ page }) => {
  const editor = await openEditor(page)
  const marks = editor.locator('[data-testid^="finding-mark-"]')
  await expect(marks.first()).toBeVisible()
  const picture = await boxOf(page.getByTestId('structure-canvas-picture'))
  for (const mark of await marks.all()) {
    const box = await boxOf(mark)
    expect(box.x + box.width).toBeLessThanOrEqual(picture.x + picture.width)
    expect(box.y).toBeGreaterThanOrEqual(picture.y)
  }
  await page.screenshot({ path: 'test-results/b176-4-marks.png' })
})

test('Return to automatic gives the picture back to PlantUML, as one step (CC-L3)', async ({ page }) => {
  const editor = await openEditor(page)
  const before = await boxOf(card(editor, FRONTMATTER))
  await dragOver(page, await inCard(card(editor, FRONTMATTER), 0.5),
    { x: before.x + before.width + 200, y: before.y + 120 })
  await page.mouse.up()
  await expect(page.getByTestId('layout-state')).toContainText('Arranged by hand', { timeout: 30_000 })

  await page.getByTestId('return-to-automatic').click()

  await expect(page.getByTestId('layout-state')).toHaveText('Automatic layout', { timeout: 30_000 })
  expect(Math.abs((await boxOf(card(editor, FRONTMATTER))).x - before.x)).toBeLessThan(2)
})

test('the arrows move a selected card one grid step, and Check layout counts what breaks the rules (DT-28)',
  async ({ page }) => {
    const editor = await openEditor(page)
    const before = await boxOf(card(editor, FRONTMATTER))
    const head = await inCard(card(editor, FRONTMATTER), 0.15)
    await page.mouse.click(head.x, head.y)

    await page.keyboard.press('ArrowRight')
    await expect(page.getByTestId('layout-state')).toContainText('Arranged by hand', { timeout: 30_000 })
    await expect.poll(async () => (await boxOf(card(editor, FRONTMATTER))).x).toBeGreaterThan(before.x + 2)

    await page.getByTestId('edit-check-layout').click()
    await expect(page.getByTestId('edit-check-count')).toHaveText(/^\d+$/)
    await page.screenshot({ path: 'test-results/dt-28-check.png' })
  })

test('a row dragged by its grip moves along its card, tagged with its new place (DT-11)', async ({ page }) => {
  const editor = await openEditor(page)
  // The grip of the fifth row, path: the visibility mark drawn at the card's left, on that row.
  const marks = editor.locator(`g.entity[data-qualified-name$="${ARTIFACT}"] g[data-visibility-modifier] ellipse`)
  const fifth = await marks.nth(4).boundingBox()
  const second = await marks.nth(1).boundingBox()
  if (!fifth || !second) throw new Error('no grips drawn')
  const grip = { x: fifth.x + fifth.width / 2, y: fifth.y + fifth.height / 2 }

  await dragOver(page, grip, { x: grip.x, y: second.y })
  await expect(page.getByText(/^path → \d(st|nd|rd|th) \(was 5th\)/)).toBeVisible()
  await page.screenshot({ path: 'test-results/dt-11-grip.png' })
  await page.mouse.up()

  await expect(page.getByText('1 change')).toBeVisible({ timeout: 30_000 })
  await expect(editor.locator(`g.entity[data-qualified-name$="${ARTIFACT}"] text`).filter({ hasText: /^path/ }))
    .toHaveCount(1)
})
