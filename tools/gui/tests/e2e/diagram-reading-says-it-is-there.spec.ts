/**
 * The Reading panel is said to exist before it does (B221 a): with nothing selected the sidebar says that a
 * click on an element reads the diagram from it; the panel takes the note's place once one is clicked, and
 * the note is back when the selection is cleared. In edit mode, where a click selects a shape, it is not said.
 *
 * The panel — focus, reach, flow — appeared only with a selection, and nothing said so.
 *
 * On a diagram of its own.
 */
import { expect, test } from '@playwright/test'
import { ownedDiagram } from './ownedDiagram'

const diagram = ownedDiagram({
  diagram_type: 'archimate-layered',
  name: 'Reading says it is there',
  entity_ids: [
    'FNC@1777399926.DrKMhV.resolve-operation-idempotency', 'FNC@1777399927.hbgFU3.create-staging-repository',
    'FNC@1777399927.g3H3mK.apply-operations-to-staging',
  ],
  connection_ids: ['FNC@1777399926.DrKMhV---FNC@1777399927.hbgFU3@@archimate-triggering'],
})
const SHOTS = process.env.B221_SHOTS

test('the sidebar says what a click on an element opens, until one is clicked', async ({ page }) => {
  await page.goto(`/diagrams/${encodeURIComponent(diagram.id())}`)
  const element = page.locator('.svg-wrap [data-entity-id]').first()
  await expect(element).toBeVisible({ timeout: 30_000 })

  const hint = page.getByTestId('reader-hint')
  await expect(hint).toContainText('Click an element to read the diagram from it')
  await expect(page.getByTestId('diagram-reader')).toHaveCount(0)
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/8-reading-hint.png` })

  await element.click()
  await expect(page.getByTestId('diagram-reader')).toBeVisible()
  await expect(hint).toHaveCount(0)

  await page.getByRole('button', { name: 'Clear the reading' }).click()
  await expect(page.getByTestId('diagram-reader')).toHaveCount(0)
  await expect(hint).toBeVisible()

  await page.getByTestId('diagram-edit').click()
  await expect(page.getByTestId('layout-lab-canvas').locator('g.lab-element').first()).toBeVisible({ timeout: 30_000 })
  await expect(hint).toHaveCount(0)
})
