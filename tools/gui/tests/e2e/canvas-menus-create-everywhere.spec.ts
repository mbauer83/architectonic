/**
 * @verifies REQ@1795678685.0iGUiHR  edit a diagram on its canvas
 *
 * Every canvas that offers a menu to create opens it and creates through it: an ArchiMate view in edit mode, a
 * candidate architecture's sketch, a stress analysis's naive architecture, and the activity, sequence and data-type
 * canvases by each of their openers — right-click, `N`, `Shift`+`F10` and the hover "+". One file, so a canvas that
 * stops answering one of them is found in one place, with a picture of the menu it opened.
 */
import { expect, test, type Locator, type Page } from '@playwright/test'
import { ownedDiagram } from './ownedDiagram'
import { writeToBroadcast } from './fixtures/sequenceWriteToBroadcast'

const SHOTS = process.env.E2E_SHOTS
const shoot = async (page: Page, name: string) => {
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}.png` })
}

const archimate = ownedDiagram({
  diagram_type: 'archimate-layered',
  name: 'Menus create everywhere',
  entity_ids: ['FNC@1777399927.g3H3mK.apply-operations-to-staging', 'FNC@1777399927.6PI0kV.verify-staged-repository'],
  connection_ids: ['FNC@1777399927.g3H3mK---FNC@1777399927.6PI0kV@@archimate-triggering'],
})
const sequence = ownedDiagram(writeToBroadcast)
const ACTIVITY = 'ACT@1786234873.w_H9LsR.working-in-a-scratchpad-area'
const DATATYPE = 'DATATY@1782085920.9Nrbqf.artifact-persistence-model'

/** In the element picker an ArchiMate menu opens: name something new, choose its type, and create it. */
const createInPicker = async (page: Page, name: string, type = 'goal') => {
  const search = page.getByRole('searchbox', { name: 'Search the model, or name something new' })
  await expect(search).toBeVisible()
  await search.fill(name)
  await page.locator(`.picker__opt[data-type="${type}"]`).click()
  await page.getByRole('button', { name: /^Create/ }).click()
}

/** A point of open paper on an ArchiMate canvas: below everything it draws. */
const belowTheDrawing = async (host: Locator): Promise<{ x: number; y: number }> => {
  const paper = (await host.locator('.content-canvas').boundingBox())!
  const window = (await host.boundingBox())!
  const bottom = Math.min(paper.y + paper.height, window.y + window.height)
  return { x: window.x + window.width * 0.4, y: Math.min(bottom - 30, window.y + window.height - 80) }
}

test.describe('ArchiMate canvases', () => {
  test('an ArchiMate view in edit mode creates an element from the right-click menu on its paper', async ({ page }) => {
    await page.goto(`/diagrams/${encodeURIComponent(archimate.id())}`)
    await page.getByTestId('diagram-edit').click()
    const canvas = page.getByTestId('layout-lab-canvas')
    await expect(canvas.locator('g.lab-element').first()).toBeVisible({ timeout: 30_000 })
    const host = page.getByTestId('diagram-canvas-host')
    const at = await belowTheDrawing(host)
    await page.mouse.click(at.x, at.y, { button: 'right' })
    await shoot(page, 'archimate-edit-menu')
    await createInPicker(page, 'Menu Created Goal')
    await expect(canvas.locator('g.lab-element', { hasText: 'Menu Created Goal' })).toBeAttached({ timeout: 20_000 })
    await shoot(page, 'archimate-edit-created')
  })

  test('a candidate architecture\'s sketch creates an element from the right-click menu', async ({ page, request }) => {
    const written = await request.post('/api/candidates', { data: { record: { name: 'Menus create — candidate' } } })
    expect(written.ok(), await written.text()).toBe(true)
    const candidate = ((await written.json()) as { record: { id: string } }).record.id
    try {
      await page.goto(`/candidates/${encodeURIComponent(candidate)}`)
      await page.getByTestId('sketch').click()
      const sketch = page.getByTestId('candidate-canvas')
      await expect(sketch.locator('.content-canvas')).toBeAttached({ timeout: 20_000 })
      const at = await belowTheDrawing(sketch.locator('.img-container'))
      await page.mouse.click(at.x, at.y, { button: 'right' })
      await shoot(page, 'candidate-sketch-menu')
      await createInPicker(page, 'Candidate Menu Goal')
      await expect(sketch.locator('g.lab-element', { hasText: 'Candidate Menu Goal' })).toBeAttached({ timeout: 20_000 })
      await shoot(page, 'candidate-sketch-created')
    } finally {
      await request.delete(`/api/candidates/${encodeURIComponent(candidate)}?dry_run=false`)
    }
  })

  test('a stress analysis\'s naive architecture creates an element from the right-click menu', async ({ page, request }) => {
    const started = await request.post('/api/stress-analyses', {
      data: { title: 'Stress analysis — menus create', naive: { name: 'Naive architecture' } },
    })
    expect(started.ok(), await started.text()).toBe(true)
    const body = await started.json() as { document: string; naive_candidate: { record: { id: string } } }
    try {
      await page.goto(`/documents/${encodeURIComponent(body.document)}/workspace?tab=naive`)
      await page.getByTestId('sketch').click()
      const sketch = page.getByTestId('candidate-canvas')
      await expect(sketch.locator('.content-canvas')).toBeAttached({ timeout: 20_000 })
      const at = await belowTheDrawing(sketch.locator('.img-container'))
      await page.mouse.click(at.x, at.y, { button: 'right' })
      await shoot(page, 'naive-sketch-menu')
      await createInPicker(page, 'Naive Menu Goal')
      await expect(sketch.locator('g.lab-element', { hasText: 'Naive Menu Goal' })).toBeAttached({ timeout: 20_000 })
      await shoot(page, 'naive-sketch-created')
    } finally {
      await request.delete(`/api/documents/${encodeURIComponent(body.document)}?dry_run=false`)
      await request.delete(`/api/candidates/${encodeURIComponent(body.naive_candidate.record.id)}?dry_run=false`)
    }
  })
})

/** The structure canvas of *diagram*, open for editing. */
const structureEditor = async (page: Page, diagram: string): Promise<Locator> => {
  await page.addInitScript(() => window.localStorage.removeItem('arch.canvas.shapes-panel'))
  await page.goto(`/diagrams/${encodeURIComponent(diagram)}`)
  await expect(page.locator('.svg-wrap svg')).toBeVisible({ timeout: 30_000 })
  await page.getByTestId('diagram-edit').click()
  const editor = page.getByTestId('structure-canvas-editor')
  await expect(editor).toHaveAttribute('data-ready', 'true', { timeout: 30_000 })
  await expect(editor.locator('.svg-wrap svg')).toBeVisible()
  return editor
}
const addMenu = (page: Page) => page.getByTestId('canvas-add-menu')
const oneChange = (page: Page) => expect(page.getByTestId('structure-changes')).toHaveText('1 change', { timeout: 20_000 })

type Opener = 'right-click' | 'N' | 'Shift+F10' | 'hover +'
const OPENERS: readonly Opener[] = ['right-click', 'N', 'Shift+F10', 'hover +']

/** Where on a target's box the pointer rests for its "+": each type draws its insertion points in a place of its own. */
type HoverAt = (box: { x: number; y: number; width: number; height: number }) => { x: number; y: number }

/** Open the menu at *target* by *opener*: a press selects it first for the keys, the pointer rests by it for "+". */
const openAt = async (page: Page, editor: Locator, target: Locator, opener: Opener, hoverAt: HoverAt) => {
  await target.scrollIntoViewIfNeeded()
  const box = (await target.boundingBox())!
  const at = { x: box.x + box.width / 2, y: box.y + box.height / 2 }
  if (opener === 'right-click') {
    await page.mouse.click(at.x, at.y, { button: 'right' })
  } else if (opener === 'hover +') {
    const near = hoverAt(box)
    await page.mouse.move(near.x - 30, near.y)
    await page.mouse.move(near.x, near.y, { steps: 4 })
    const plus = editor.getByTestId('insertion-plus').first()
    await expect(plus).toBeVisible()
    await plus.click()
  } else {
    await page.mouse.click(at.x, at.y)
    await page.keyboard.press(opener === 'N' ? 'n' : 'Shift+F10')
  }
  await expect(addMenu(page)).toBeVisible()
}

/** Choose *item*, through *via* when the menu opened at a part offers it one level down. */
const choose = async (page: Page, item: RegExp, via: RegExp) => {
  const direct = addMenu(page).getByRole('menuitem', { name: item }).first()
  if (!(await direct.isVisible())) await addMenu(page).getByRole('menuitem', { name: via }).first().click()
  await addMenu(page).getByRole('menuitem', { name: item }).first().click()
}

const slug = (opener: Opener) => opener.replace(/\W+/g, '-')

for (const opener of OPENERS) {
  test(`the activity canvas creates an action from the menu ${opener} opens`, async ({ page }) => {
    const editor = await structureEditor(page, ACTIVITY)
    // A step's label is drawn one link per word; its shape is the element before the first.
    const shape = editor.locator('.svg-wrap svg a').filter({ hasText: /^Drag$/ }).first()
      .locator('xpath=preceding-sibling::*[1]')
    await openAt(page, editor, shape, opener, (box) => ({ x: box.x + box.width / 2, y: box.y + box.height + 4 }))
    await shoot(page, `activity-menu-${slug(opener)}`)
    await choose(page, /^Action/, /^Insert after/)
    const naming = page.getByRole('textbox').last()
    await expect(naming).toBeFocused()
    await naming.fill(`Made by ${opener}`)
    await naming.press('Enter')
    await oneChange(page)
    await shoot(page, `activity-created-${slug(opener)}`)
  })

  test(`the sequence canvas creates a message from the menu ${opener} opens`, async ({ page }) => {
    const editor = await structureEditor(page, sequence.id())
    const stem = editor.locator('g.participant-lifeline[data-qualified-name="verifier"] line').first()
    await openAt(page, editor, stem, opener, (box) => ({ x: box.x + box.width / 2, y: box.y + box.height / 2 }))
    await shoot(page, `sequence-menu-${slug(opener)}`)
    await choose(page, /^Self message/, /^Message|^Add/)
    await oneChange(page)
    await shoot(page, `sequence-created-${slug(opener)}`)
  })

  test(`the data-type canvas creates a field from the menu ${opener} opens`, async ({ page }) => {
    const editor = await structureEditor(page, DATATYPE)
    const card = editor.locator('g.entity[data-qualified-name$="_CLF_1782085920_ShZ_Qq_artifact"] rect').first()
    // A card's "+"s are on its left edge, at the boundaries between its rows.
    await openAt(page, editor, card, opener, (box) => ({ x: box.x + 3, y: box.y + box.height * 0.55 }))
    await shoot(page, `datatype-menu-${slug(opener)}`)
    await addMenu(page).getByRole('menuitem', { name: /^Field here/ }).first().click()
    const entry = page.getByTestId('canvas-line-entry')
    await entry.getByRole('textbox').fill('revised_at : String [0..1]')
    await page.keyboard.press('Enter')
    await expect(entry).toHaveCount(0)
    await oneChange(page)
    await shoot(page, `datatype-created-${slug(opener)}`)
  })
}
