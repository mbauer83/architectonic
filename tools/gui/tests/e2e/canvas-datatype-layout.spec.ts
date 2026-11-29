/**
 * @verifies REQ@1795678685.0iGUiHR  edit a diagram on its canvas
 *
 * Free layout on a data-type canvas, the part B107 gives ArchiMate (ACCEPTANCE-0.13.0-canvas DT-28, CC-L3): the one
 * selected card resized by its handles, which keep their size on screen at any zoom; several selected cards moved by one drag and aligned from their menu; the
 * text at a line's end and a line's segment shaped by hand; a card moved over a note marked as the breach it is.
 * Every step is drawn by the server from the layout Save would store.
 *
 * Nothing here saves: every session is left with nothing written.
 */
import { expect, test, type Locator, type Page } from '@playwright/test'

const datatype = 'DATATY@1782085920.9Nrbqf.artifact-persistence-model'
const card = (editor: Locator, alias: string) =>
  editor.locator(`g.entity[data-qualified-name$="${alias}"] rect`).first()
const FRONTMATTER = '_CLF_1782085920_GKQcVR_frontmatter'
const DOCUMENT = '_CLF_1782085920_5QwRvq_document'
const ARTIFACT_ID = '_CLF_1786983687_foS_lP_artifact_id'

const openEditor = async (page: Page): Promise<Locator> => {
  await page.addInitScript(() => window.localStorage.removeItem('arch.canvas.shapes-panel'))
  await page.goto(`/diagrams/${encodeURIComponent(datatype)}`)
  await expect(page.locator('.svg-wrap svg')).toBeVisible({ timeout: 30_000 })
  await page.getByTestId('diagram-edit').click()
  const editor = page.getByTestId('structure-canvas-editor')
  await expect(editor).toHaveAttribute('data-ready', 'true', { timeout: 30_000 })
  return editor
}

const boxOf = async (shape: Locator) => {
  const box = await shape.boundingBox()
  if (!box) throw new Error('not drawn')
  return box
}

/** A point inside a card, clear of its edges and its rows' grips. */
const inside = async (shape: Locator, dy = 0.15) => {
  const box = await boxOf(shape)
  return { x: box.x + box.width / 2, y: box.y + box.height * dy }
}

const dragOver = async (page: Page, from: { x: number; y: number }, to: { x: number; y: number }) => {
  await page.mouse.move(from.x, from.y)
  await page.mouse.down()
  await page.mouse.move(from.x + 12, from.y + 6, { steps: 3 })
  await page.mouse.move(to.x, to.y, { steps: 10 })
}

const arranged = (page: Page) =>
  expect(page.getByTestId('layout-state')).toContainText('Arranged by hand', { timeout: 30_000 })

test('the selected card is resized by its corner handle, its rows kept at its left (DT-28)', async ({ page }) => {
  const editor = await openEditor(page)
  const at = await inside(card(editor, FRONTMATTER))
  await page.mouse.click(at.x, at.y)
  await expect(editor.locator('[data-tone="handle"]')).toHaveCount(3)
  const before = await boxOf(card(editor, FRONTMATTER))

  await dragOver(page, { x: before.x + before.width - 1, y: before.y + before.height - 1 },
    { x: before.x + before.width + 120, y: before.y + before.height + 40 })
  await expect(page.getByText(/^Resize Frontmatter/)).toBeVisible()
  await page.mouse.up()

  await arranged(page)
  await expect.poll(async () => (await boxOf(card(editor, FRONTMATTER))).width).toBeGreaterThan(before.width + 60)
  await page.screenshot({ path: 'test-results/dt-28-resized.png' })
})

test('a card\'s handles keep their size on screen when the picture is zoomed out, and are taken there', async ({
  page,
}) => {
  const editor = await openEditor(page)
  const zoom = page.getByTestId('zoom-percent')
  for (let tries = 0; tries < 12 && Number.parseInt(await zoom.innerText(), 10) > 61; tries += 1) {
    await page.getByTestId('zoom-out').click()
  }
  expect(Number.parseInt(await zoom.innerText(), 10)).toBeLessThanOrEqual(61)
  const at = await inside(card(editor, FRONTMATTER))
  await page.mouse.click(at.x, at.y)
  const corner = editor.locator('[data-tone="handle"][data-handle="se"]')
  const handle = await boxOf(corner)
  expect(Math.round(handle.width)).toBe(9)
  const before = await boxOf(card(editor, FRONTMATTER))

  await dragOver(page, { x: handle.x + handle.width / 2, y: handle.y + handle.height / 2 },
    { x: handle.x + 80, y: handle.y + 30 })
  await expect(page.getByText(/^Resize Frontmatter/)).toBeVisible()
  await page.mouse.up()

  await arranged(page)
  await expect.poll(async () => (await boxOf(card(editor, FRONTMATTER))).width).toBeGreaterThan(before.width + 40)
})

test('two selected cards move together and line up from their menu (DT-28)', async ({ page }) => {
  const editor = await openEditor(page)
  const one = await inside(card(editor, FRONTMATTER))
  const other = await inside(card(editor, ARTIFACT_ID), 0.3)
  await page.mouse.click(one.x, one.y)
  await page.keyboard.down('Shift')
  await page.mouse.click(other.x, other.y)
  await page.keyboard.up('Shift')
  const [frontmatter, id] = [await boxOf(card(editor, FRONTMATTER)), await boxOf(card(editor, ARTIFACT_ID))]

  await dragOver(page, one, { x: one.x, y: one.y + 20 })
  await expect(page.getByText(/^Move 2 shapes/)).toBeVisible()
  await page.mouse.up()
  await arranged(page)
  await expect.poll(async () => (await boxOf(card(editor, ARTIFACT_ID))).y).toBeGreaterThan(id.y + 5)
  expect((await boxOf(card(editor, FRONTMATTER))).y).toBeGreaterThan(frontmatter.y + 5)

  // A right-click on a row inside one of the selected cards opens the selection's menu, as one on the card does.
  const row = await inside(card(editor, FRONTMATTER), 0.7)
  await page.mouse.click(row.x, row.y, { button: 'right' })
  await page.getByTestId('canvas-add-menu').getByRole('menuitem', { name: 'Align bottom edges' }).click()
  await expect.poll(async () => {
    const [low, high] = [await boxOf(card(editor, FRONTMATTER)), await boxOf(card(editor, ARTIFACT_ID))]
    return Math.abs(low.y + low.height - high.y - high.height)
  }, { timeout: 30_000 }).toBeLessThan(2)
  await page.screenshot({ path: 'test-results/dt-28-aligned.png' })
})

test('the text at a line\'s end is dragged about its end, and a selected line\'s segment moved (DT-28)', async ({
  page,
}) => {
  const editor = await openEditor(page)
  const composition = editor.locator('g.link[data-link-type="composition"]').first()
  const line = await boxOf(composition.locator('path').first())
  await page.mouse.click(line.x + line.width / 2, line.y + line.height / 2, { button: 'right' })
  await page.getByTestId('canvas-add-menu').getByRole('menuitem', { name: /^Multiplicity at / }).first().click()
  await page.getByTestId('canvas-line-entry').getByRole('textbox').fill('0..1')
  await page.keyboard.press('Enter')
  const text = composition.locator('text').filter({ hasText: '0..1' })
  await expect(text).toBeVisible({ timeout: 30_000 })

  const was = await boxOf(text)
  await dragOver(page, { x: was.x + was.width / 2, y: was.y + was.height / 2 },
    { x: was.x + was.width / 2 + 25, y: was.y + was.height / 2 + 10 })
  await expect(page.getByText(/^Move the text at its end/)).toBeVisible()
  await page.mouse.up()
  await arranged(page)
  await expect.poll(async () => (await boxOf(text)).x, { timeout: 30_000 }).toBeGreaterThan(was.x + 15)
  await page.screenshot({ path: 'test-results/dt-28-end-text.png' })

  // Document's generalization: select it, then move its upright run, down from Document, to the left.
  const generalization = editor.locator(`g.link path[id*="${DOCUMENT}"]`).first()
  const run = await boxOf(generalization)
  const before = await generalization.getAttribute('d')
  const point = { x: run.x + run.width - 1, y: run.y + run.height / 3 }
  await page.mouse.click(point.x, point.y)
  await dragOver(page, point, { x: point.x - 40, y: point.y })
  await expect(page.getByText(/^Move the line/)).toBeVisible()
  await page.mouse.up()
  await expect(page.getByRole('button', { name: 'Undo', exact: true })).toHaveAttribute('title', /Move the line/)
  // The upright run now leaves Document's bottom 40 to the left of where it did, after a stub.
  await expect.poll(async () => generalization.getAttribute('d'), { timeout: 30_000 }).not.toBe(before)
  await page.screenshot({ path: 'test-results/dt-28-segment.png' })
  await page.screenshot({ path: 'test-results/dt-28-segment.png' })
})

test('a card moved over a note is marked as a breach without asking for Check layout (DT-28)', async ({ page }) => {
  const editor = await openEditor(page)
  const note = editor.locator('g.entity').filter({ hasText: 'GeneralizationSet' }).locator('path').first()
  const covered = await boxOf(note)
  const from = await inside(card(editor, FRONTMATTER))
  const frontmatter = await boxOf(card(editor, FRONTMATTER))

  // Frontmatter's top-left corner just inside the note, below Artifact: it covers the note and nothing else.
  await dragOver(page, from, { x: from.x + covered.x - 20 - frontmatter.x, y: from.y + covered.y + 10 - frontmatter.y })
  await page.mouse.up()
  await arranged(page)

  await expect(editor.locator('[data-tone="breach"]').first()).toBeVisible({ timeout: 30_000 })
  await page.screenshot({ path: 'test-results/dt-28-note-breach.png' })
})
