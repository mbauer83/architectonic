/**
 * An element on the edit canvas is never sized smaller than its label (owner walk 3, item 3).
 *
 * The narrowest it could be made was its longest word, but the least height was 24 units whatever the width: a
 * box narrowed to its longest word sets its label a word or two to a line, and lowered as well it drew those
 * lines across its own outline. The least height now follows the width (`least_heights`): taken in by a corner
 * the box keeps the lines its width needs, and narrowed by its side it stops where its height still holds them.
 *
 * On a diagram of its own.
 */
import { expect, test, type Page } from '@playwright/test'
import { ownedDiagram } from './ownedDiagram'

const EVENT = 'EVT@1777399929.BKj6NZ.staged-repository-committed'
const diagram = ownedDiagram({
  diagram_type: 'archimate-application',
  name: 'Boxes hold their label',
  entity_ids: [EVENT, 'FNC@1777399928.tRAV0x.commit-staged-repository'],
  connection_ids: [],
})
const SHOTS = process.env.U29_SHOTS

const canvas = (page: Page) => page.getByTestId('layout-lab-canvas')
const element = (page: Page) => canvas(page).locator('g.lab-element[data-alias="EVT_BKj6NZ"]')

const edit = async (page: Page) => {
  await page.goto(`/diagrams/${encodeURIComponent(diagram.id())}`)
  await page.getByTestId('diagram-edit').click()
  await expect(element(page).locator('.lab-grip')).toBeVisible({ timeout: 30_000 })
  await element(page).locator('.lab-grip').click()
  await expect(element(page)).toHaveAttribute('data-selected', '')
}

/** Press the selected element's *handle* and drag it by (dx, dy) on screen. */
const drag = async (page: Page, handle: string, dx: number, dy: number) => {
  const at = (await canvas(page).locator(`[data-handle="${handle}"]`).boundingBox())!
  const [x, y] = [at.x + at.width / 2, at.y + at.height / 2]
  await page.mouse.move(x, y)
  await page.mouse.down()
  await page.mouse.move(x + dx, y + dy, { steps: 10 })
  await page.mouse.up()
}

/** Where a word of the element's label is drawn outside its box, each as "word: x,y"; none once it is set. */
const wordsOutside = (page: Page): Promise<string[]> => element(page).evaluate((group) => {
  const box = group.querySelector('.lab-grip')!.getBoundingClientRect()
  return [...group.querySelectorAll('text')].filter((text) => (text.textContent ?? '').trim()).flatMap((text) => {
    const word = text.getBoundingClientRect()
    const inside = word.left >= box.left - 0.5 && word.right <= box.right + 0.5
      && word.top >= box.top - 0.5 && word.bottom <= box.bottom + 0.5
    return inside ? [] : [`${(text.textContent ?? '').trim()}: ${Math.round(word.left)},${Math.round(word.top)}`]
  })
})

const settled = async (page: Page) => {
  // The composer's drawing at the new size replaces the stand-in; read the words once it has.
  await expect.poll(() => wordsOutside(page), { timeout: 10_000 }).toEqual([])
}

test('an element taken in by its corner keeps the height its label needs at that width', async ({ page }) => {
  await edit(page)
  expect(await wordsOutside(page)).toEqual([])
  await drag(page, 'se', -600, -600)
  await settled(page)
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/item2-corner.png` })
  // Narrowed to its longest word, its label takes more lines than it was drawn with, so the box grew taller.
  const grip = (await element(page).locator('.lab-grip').boundingBox())!
  expect(grip.height).toBeGreaterThan(60)
})

test('an element narrowed by its side stops where its height still holds its label', async ({ page }) => {
  await edit(page)
  const before = (await element(page).locator('.lab-grip').boundingBox())!
  await drag(page, 'e', -600, 0)
  await settled(page)
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/item2-side.png` })
  const after = (await element(page).locator('.lab-grip').boundingBox())!
  expect(Math.abs(after.height - before.height)).toBeLessThan(1)
  expect(after.width).toBeLessThan(before.width)
})
