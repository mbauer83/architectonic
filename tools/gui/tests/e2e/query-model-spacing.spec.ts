import { expect, test, type Page } from '@playwright/test'

/**
 * The query and presentation editors' "+ Add …" buttons keep their distance from what stands above and below
 * them: a list, the note an empty list shows, the next section's heading. They sat flush against each of those
 * on the Query model page and on a viewpoint's editor, which share the same editors.
 */

/** The least room, in pixels, between a "+ Add …" button and anything laid out above or below it. */
const LEAST = 6

/** Each "+ Add …" button in *editor*, named, with the room left above and below it, where that is too little. */
const crowded = (page: Page, editor: string): Promise<string[]> => page.locator(editor).first().evaluate((root, least) => {
  const blocks = [...root.querySelectorAll<HTMLElement>('h3, h4, p, ul, ol, li, table, label, select, input, button, .empty-state, .empty-hint')]
    .filter((one) => one.getClientRects().length > 0)
  const found: string[] = []
  for (const button of root.querySelectorAll<HTMLButtonElement>('button')) {
    if (!button.textContent?.trim().startsWith('+ Add') || button.getClientRects().length === 0) continue
    const at = button.getBoundingClientRect()
    const beside = (box: DOMRect) => box.left < at.right && box.right > at.left
    const others = blocks.filter((one) => !one.contains(button) && !button.contains(one) && beside(one.getBoundingClientRect()))
    const above = Math.min(...others.map((one) => at.top - one.getBoundingClientRect().bottom).filter((gap) => gap > -1))
    const below = Math.min(...others.map((one) => one.getBoundingClientRect().top - at.bottom).filter((gap) => gap > -1))
    const name = button.textContent.trim()
    if (above < least) found.push(`${name}: ${Math.round(above)} above`)
    if (below < least) found.push(`${name}: ${Math.round(below)} below`)
  }
  return found
}, LEAST)

const openQueryModel = async (page: Page) => {
  await page.setViewportSize({ width: 1440, height: 1000 })
  await page.goto('/viewpoints/query')
  await expect(page.getByRole('button', { name: '+ Add parameter' })).toBeVisible({ timeout: 20_000 })
}

test('on the Query model page each add button stands clear of the empty note above it and the heading below', async ({ page }) => {
  await openQueryModel(page)
  expect(await crowded(page, '.editor')).toEqual([])
})

test('with one of each added, each add button stands clear of the list above it', async ({ page }) => {
  await openQueryModel(page)
  for (const name of ['+ Add parameter', '+ Add binding', '+ Add derived attribute', '+ Add trace pattern', '+ Add neighbor inclusion']) {
    await page.getByRole('button', { name, exact: true }).first().click()
  }
  expect(await crowded(page, '.editor')).toEqual([])
})

test('on the Presentation tab each add button stands clear of what is around it', async ({ page }) => {
  await openQueryModel(page)
  await page.locator('.editor .tabs').getByRole('button', { name: 'Presentation' }).click()
  await expect(page.locator('.editor button', { hasText: '+ Add' }).first()).toBeVisible()
  expect(await crowded(page, '.editor')).toEqual([])
})
