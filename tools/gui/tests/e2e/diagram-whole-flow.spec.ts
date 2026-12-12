import { type Page } from '@playwright/test'

import { test, expect } from './coverage-fixture'

/**
 * The flow on the whole diagram (option A, owner 2026-12-12): a switch in the Reading note, shown where the
 * diagram type's reading offers a flow, off until the reader turns it on. On, every drawn relation carries the
 * flow and a chip on the canvas says so and stops it; a selection narrows the flow to its reach and clearing
 * the selection returns to the whole; the choice is remembered. Under reduced motion no flow is offered or drawn
 * (owner, 2026-12-12): no still or thicker substitute either.
 *
 * Asserted on invariants of a real render, never on what the diagram draws today.
 */

const DIAGRAM = '/diagrams/ARC@1783185029.4Ayzz3.one-enterprise-repository-many-engagements'
const SELECTED = '.svg-wrap [data-entity-id*="enterprise-repository"]'
const SHOTS = process.env.WHOLE_FLOW_SHOTS

test.beforeEach(async ({ context }) => {
  await context.addInitScript(() => {
    if (sessionStorage.getItem('whole-flow-spec')) return
    sessionStorage.setItem('whole-flow-spec', '1')
    localStorage.setItem('arch_diagram_reading_flow', '0')
    localStorage.removeItem('arch_diagram_reading_whole_flow')
  })
})

const open = async (page: Page) => {
  await page.goto(DIAGRAM)
  await expect(page.locator('.svg-wrap svg')).toBeVisible({ timeout: 20_000 })
  await expect.poll(() => page.locator('.svg-wrap [data-entity-id]').count(), { timeout: 20_000 }).toBeGreaterThan(1)
}

const flows = (page: Page) => page.locator('.svg-wrap [data-reading-flow]').count()

test('the whole diagram carries the flow once switched on, a selection narrows it, and the chip stops it',
  async ({ page }) => {
    await open(page)
    const toggle = page.getByTestId('reader-whole-flow')
    const chip = page.getByTestId('whole-flow-chip')
    await expect(toggle).not.toBeChecked()
    await expect(chip).toHaveCount(0)
    expect(await flows(page)).toBe(0)

    await toggle.check()
    await expect(chip).toContainText('Flow: all relations')
    await expect.poll(() => flows(page)).toBeGreaterThan(1)
    const whole = await flows(page)
    await expect(page.locator('.svg-wrap .reading-dim')).toHaveCount(0)
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/whole-flow-on.png` })

    await page.locator(SELECTED).first().click()
    await expect(page.getByTestId('diagram-reader')).toBeVisible()
    await expect(chip).toHaveCount(0)
    await expect.poll(() => flows(page)).toBeLessThan(whole)
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/whole-flow-narrowed.png` })

    await page.getByRole('button', { name: 'Clear the reading' }).click()
    await expect(chip).toBeVisible()
    await expect.poll(() => flows(page)).toBe(whole)

    await page.reload()
    await expect(page.locator('.svg-wrap svg')).toBeVisible({ timeout: 20_000 })
    await expect(chip).toBeVisible()
    await expect(page.getByTestId('reader-whole-flow')).toBeChecked()

    await page.getByTestId('whole-flow-stop').click()
    await expect(chip).toHaveCount(0)
    await expect.poll(() => flows(page)).toBe(0)
    await expect(page.getByTestId('reader-whole-flow')).not.toBeChecked()
  })

test('under reduced motion no flow is offered or drawn: not on the whole diagram, not on a selection',
  async ({ page, context }) => {
    // Remembered on from an earlier visit: the preference for less motion still wins.
    await context.addInitScript(() => {
      localStorage.setItem('arch_diagram_reading_flow', '1')
      localStorage.setItem('arch_diagram_reading_whole_flow', '1')
    })
    await page.emulateMedia({ reducedMotion: 'reduce' })
    await open(page)

    await expect(page.getByTestId('reader-hint')).toBeVisible()
    await expect(page.getByTestId('reader-whole-flow')).toHaveCount(0)
    await expect(page.getByTestId('whole-flow-chip')).toHaveCount(0)
    expect(await flows(page)).toBe(0)

    await page.locator(SELECTED).first().click()
    await expect(page.getByTestId('diagram-reader')).toBeVisible()
    await expect(page.getByTestId('reader-flow')).toHaveCount(0)
    expect(await flows(page)).toBe(0)
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/whole-flow-reduced-motion.png` })
  })
