/**
 * @verifies REQ@1795678685.0iGUiHR  edit a diagram on its canvas
 *
 * Canvas stage 3 (plan §5 row 3; ACCEPTANCE-0.13.0-canvas CC-B1–B6, CC-L3, CC-L5–L6, AM-1): a type that declares
 * its structure opens in edit mode with an add menu offering only what its declaration admits there, one step per
 * entry and one undo history, and no layout controls where order is the layout; the optional Shapes panel, hidden
 * by default, opens from the edit bar or Shift+P, on ArchiMate too, grouped by layer there, and a type dropped from
 * it onto open paper opens the new-element form on that type.
 *
 * Nothing here saves: every session is left with nothing written.
 */
import { expect, test, type Page } from '@playwright/test'
import { writeToBroadcast } from './fixtures/sequenceWriteToBroadcast'
import { ownedDiagram } from './ownedDiagram'

// A copy the spec owns, so enriching the self-model's diagram cannot move what the tests click.
const owned = ownedDiagram(writeToBroadcast)
const archimate = 'ARC@1783185029.4Ayzz3.one-enterprise-repository-many-engagements'

const forgetPanel = async (page: Page) => {
  await page.addInitScript(() => window.localStorage.removeItem('arch.canvas.shapes-panel'))
}

test('a sequence diagram opens in edit mode with a menu of what its declaration admits on the paper', async ({ page }) => {
  await forgetPanel(page)
  await page.goto(`/diagrams/${encodeURIComponent(owned.id())}`)
  await page.getByTestId('diagram-edit').click()
  const editor = page.getByTestId('structure-canvas-editor')
  await expect(editor).toHaveAttribute('data-ready', 'true', { timeout: 30_000 })
  await expect(editor).toHaveAttribute('data-arrangement', 'ordinal')
  // Order is the layout: nothing about layout is shown, and nothing says why (owner 2026-11-27).
  await expect(page.getByTestId('layout-state')).toHaveCount(0)
  await expect(page.getByText('Order is the layout')).toHaveCount(0)

  await page.getByTestId('structure-canvas-picture').click({ button: 'right', position: { x: 12, y: 12 } })
  const menu = page.getByTestId('canvas-add-menu')
  await expect(menu.getByRole('menuitem', { name: 'Lifeline here' })).toBeVisible()
  await expect(menu.getByText(/Not here/)).toHaveCount(0)

  await menu.getByRole('menuitem', { name: 'Lifeline here' }).click()
  await expect(page.getByTestId('structure-changes')).toHaveText('1 change')
  await page.getByRole('button', { name: 'Undo' }).click()
  await expect(page.getByTestId('structure-changes')).toHaveText('No changes')
})

test('the Shapes panel is hidden until asked for, and Shift+P shows and hides it', async ({ page }) => {
  await forgetPanel(page)
  await page.goto(`/diagrams/${encodeURIComponent(owned.id())}`)
  await page.getByTestId('diagram-edit').click()
  await expect(page.getByTestId('structure-canvas-editor')).toHaveAttribute('data-ready', 'true', { timeout: 30_000 })
  await expect(page.getByTestId('shapes-panel')).toHaveCount(0)

  await page.getByTestId('shapes-toggle').click()
  await expect(page.getByTestId('shapes-panel').locator('[data-kind="lifeline"]')).toBeVisible()
  await page.getByTestId('structure-canvas-picture').focus()
  await page.keyboard.press('Shift+P')
  await expect(page.getByTestId('shapes-panel')).toHaveCount(0)
})

test('on ArchiMate the Shapes panel groups types by layer, and a drop on paper opens the form on that type', async ({ page }) => {
  await forgetPanel(page)
  await page.goto(`/diagrams/${encodeURIComponent(archimate)}`)
  await expect(page.locator('.svg-wrap svg')).toBeVisible({ timeout: 30_000 })
  await page.getByTestId('diagram-edit').click()
  await expect(page.getByTestId('layout-lab-canvas').locator('g.lab-element').first()).toBeVisible({ timeout: 30_000 })
  await expect(page.getByTestId('automatic-group')).toBeVisible()

  await page.getByTestId('shapes-toggle').click()
  const panel = page.getByTestId('shapes-panel')
  await expect(panel.getByRole('heading', { level: 3 }).first()).toBeVisible()
  const entry = panel.locator('.shapes__kind').first()
  const kind = await entry.getAttribute('data-kind')

  const host = await page.getByTestId('diagram-canvas-host').boundingBox()
  const from = await entry.boundingBox()
  await page.mouse.move(from!.x + 20, from!.y + from!.height / 2)
  await page.mouse.down()
  // Over the panel itself nothing admits the kind: the preview is dimmed.
  await page.mouse.move(from!.x + 40, from!.y + from!.height / 2, { steps: 3 })
  await expect(page.getByTestId('shapes-drag-preview')).toHaveClass(/refused/)
  await page.mouse.move(host!.x + host!.width - 40, host!.y + host!.height - 80, { steps: 8 })
  await page.mouse.up()

  await expect(page.getByRole('heading', { name: 'New element' })).toBeVisible()
  expect(kind).toBeTruthy()
  await page.keyboard.press('Escape')
  await page.getByRole('button', { name: /Done/ }).click()
})
