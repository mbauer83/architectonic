/**
 * Driving the activity canvas in a browser spec: the diagram the canvas specs open, opening its editor, finding a drawn
 * label, right-clicking, and the menu that opens. PlantUML draws a wrapped label one `<a>` per word, so a step is
 * found by one of its words (`/^area$/`).
 */
import { expect, type Locator, type Page } from '@playwright/test'

export const activity = 'ACT@1786234873.w_H9LsR.working-in-a-scratchpad-area'

export const openEditor = async (page: Page): Promise<Locator> => {
  await page.addInitScript(() => window.localStorage.removeItem('arch.canvas.shapes-panel'))
  await page.goto(`/diagrams/${encodeURIComponent(activity)}`)
  await expect(page.locator('.svg-wrap svg')).toBeVisible({ timeout: 30_000 })
  await page.getByTestId('diagram-edit').click()
  const editor = page.getByTestId('structure-canvas-editor')
  await expect(editor).toHaveAttribute('data-ready', 'true', { timeout: 30_000 })
  await expect(editor.locator('.svg-wrap svg')).toBeVisible()
  return editor
}

/** The drawn text of a label, inside the editor's picture. */
export const label = (editor: Locator, text: RegExp): Locator =>
  editor.locator('.svg-wrap svg a').filter({ hasText: text }).first()

/**
 * Right-click a point of a target, the point brought to the middle of the window first: a tall picture scrolled
 * only into view can leave its top under the page's sticky header, where a press reaches the header instead.
 */
export const rightClick = async (page: Page, target: Locator, dx = 0.5, dy = 0.5): Promise<void> => {
  await target.scrollIntoViewIfNeeded()
  const first = await target.boundingBox()
  if (!first) throw new Error('not drawn')
  await page.evaluate((y) => window.scrollBy(0, y - window.innerHeight / 2), first.y + first.height * dy)
  const box = (await target.boundingBox())!
  await page.mouse.click(box.x + box.width * dx, box.y + box.height * dy, { button: 'right' })
}

export const menu = (page: Page): Locator => page.getByRole('menu')

/** Any drawn text of the picture: an arm's label is no link, so `label` does not find it. */
export const drawn = (editor: Locator, text: RegExp): Locator =>
  editor.locator('.svg-wrap svg text').filter({ hasText: text }).first()

/** Wait until the picture is redrawn from the last step: the count of changes moves first, the picture after it. */
export const settled = async (editor: Locator): Promise<void> => {
  await expect(editor.getByTestId('structure-canvas-picture')).not.toHaveClass(/drawing/, { timeout: 20_000 })
}
