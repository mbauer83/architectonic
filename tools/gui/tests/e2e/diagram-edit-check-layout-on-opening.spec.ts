/**
 * @verifies REQ@1795725227.WvUvbkX  arrange a diagram by hand
 *
 * Check layout reads the picture as it was opened. A picture PlantUML still arranges has no routes of its own, and the
 * check read nothing until the first change took it over: it said no rule was broken on opening, and after any change
 * reported breaches that had been there from the start.
 *
 * On a diagram of its own, arranged automatically: an element drawn inside another, with a line between the two —
 * two connected elements drawn over each other, whatever GraphViz makes of the rest.
 */
import { expect, test, type Page } from '@playwright/test'
import { ownedDiagram } from './ownedDiagram'

const diagram = ownedDiagram({
  diagram_type: 'archimate-layered',
  name: 'Check layout on opening',
  entity_ids: ['APP@1777293133.OYEmP1.architecture-backend', 'APP@1712870400.ca3vm7.model-verifier'],
  connection_ids: [
    'APP@1777293133.OYEmP1---APP@1712870400.ca3vm7@@archimate-composition',
    'APP@1712870400.ca3vm7---APP@1777293133.OYEmP1@@archimate-serving',
  ],
})
const SHOTS = process.env.U31_SHOTS

const canvas = (page: Page) => page.getByTestId('layout-lab-canvas')

test('a breach the opened picture draws is reported before anything is touched', async ({ page }) => {
  await page.goto(`/diagrams/${encodeURIComponent(diagram.id())}`)
  await page.getByTestId('diagram-edit').click()
  await expect(canvas(page).locator('g.lab-element').first()).toBeVisible({ timeout: 30_000 })
  await expect(page.getByTestId('edit-undo')).toBeDisabled()

  await page.getByTestId('edit-check-layout').click()
  await expect(page.getByTestId('edit-check-count')).toHaveText('1')
  await expect(page.getByTestId('edit-check-layout')).toHaveAttribute('title', /joins two elements drawn over each other/)
  await expect(canvas(page).locator('.lab-breach-mark[data-rule="ends-overlap"]').first()).toBeAttached()
  // Still the picture as opened: checking it changed nothing.
  await expect(page.getByTestId('edit-undo')).toBeDisabled()
  await expect(page.getByRole('checkbox', { name: 'Arrange automatically' })).toBeChecked()
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/item1-check-layout-on-opening.png` })
})
