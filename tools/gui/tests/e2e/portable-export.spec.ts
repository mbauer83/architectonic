import { type Page } from '@playwright/test'

import { test, expect } from './coverage-fixture'

/**
 * A diagram leaves as a portable file (B101): one HTML file, offered in the diagram's download menu where its
 * type allows it, which reads without a backend. Opened from disk, where no served policy reaches: its reader
 * selects, dims what a selection does not reach along the drawn relations and reads by keyboard, and its own
 * policy lets no other script run.
 *
 * Asserted on invariants of a real export, never on what the diagram draws today.
 *
 * @verifies REQ@1796731524.nf1tXf0  export a diagram that reads without a backend
 */

const PORTABLE = '/diagrams/ARC@1783185029.4Ayzz3.one-enterprise-repository-many-engagements'
const SEQUENCE = '/diagrams/SEQ@1781338373.XPtsGv.from-a-write-to-a-consistent-broadcast-state'
const NOT_PORTABLE = '/diagrams/GSN@1790260149.eKxbkwa.assurance-case-rendering-author-supplied-diagram-bodies-gsn'

const openMenu = async (page: Page, address: string) => {
  await page.goto(address)
  await expect(page.locator('.svg-wrap svg')).toBeVisible({ timeout: 20_000 })
  await page.getByRole('button', { name: 'Download', exact: true }).click()
}

test('the portable file is offered where the type allows it, and nowhere else', async ({ page }) => {
  await openMenu(page, NOT_PORTABLE)
  await expect(page.getByRole('button', { name: 'SVG', exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Portable file (HTML)' })).toHaveCount(0)
})

const downloaded = async (page: Page, address: string, path: string): Promise<void> => {
  await openMenu(page, address)
  const [download] = await Promise.all([
    page.waitForEvent('download'),
    page.getByRole('button', { name: 'Portable file (HTML)' }).click(),
  ])
  expect(download.suggestedFilename()).toMatch(/\.html$/)
  await download.saveAs(path)
}

test('a sequence diagram\'s file reads a lifeline by the messages it sends and receives, as the page does', async ({ page, context }, testInfo) => {
  const path = testInfo.outputPath('sequence.html')
  await downloaded(page, SEQUENCE, path)

  const file = await context.newPage()
  await file.goto(`file://${path}`)
  const stops = file.locator('[data-reading-stop]')
  await expect.poll(() => stops.count()).toBeGreaterThan(1)
  // The first lifeline sends the first message and receives the last: a message is an element of the picture,
  // so those two stay lit and every other message is dimmed.
  await file.locator('[data-reading-stop][aria-label*=", lifeline, "]').first().click({ force: true })
  const messages = file.locator('g.message')
  await expect(messages.first()).not.toHaveClass(/reading-dim/)
  await expect(messages.last()).not.toHaveClass(/reading-dim/)
  await expect(messages.nth(1)).toHaveClass(/reading-dim/)
})

test('the portable file reads from disk, and runs no script but its reader', async ({ page, context }, testInfo) => {
  const path = testInfo.outputPath('portable.html')
  await downloaded(page, PORTABLE, path)

  const file = await context.newPage()
  const fetched: string[] = []
  file.on('request', (request) => { if (!request.url().startsWith('file:')) fetched.push(request.url()) })
  await file.goto(`file://${path}`)
  const stops = file.locator('[data-reading-stop]')
  await expect.poll(() => stops.count()).toBeGreaterThan(1)
  await expect(file.locator('.pr-terms').first()).toContainText('Reach follows only the relations this diagram draws')

  // Select: the panel names it, and what it does not reach steps back.
  const label = (await stops.first().getAttribute('aria-label'))!
  await stops.first().click({ force: true })
  await expect(file.locator('#pr-panel h2').first()).toHaveText(label.split(', ')[0])
  await expect.poll(() => file.locator('.reading-dim').count()).toBeGreaterThan(0)

  // The keyboard: Esc clears, Enter goes in to the elements, and Enter selects the focused one.
  await file.keyboard.press('Escape')
  await expect(file.locator('.reading-dim')).toHaveCount(0)
  await file.locator('#pr-picture').focus()
  await file.keyboard.press('Enter')
  await file.keyboard.press('Enter')
  await expect(file.locator('#pr-panel h2')).toHaveCount(1)

  // The file's own policy: a script added to it does not run, and nothing was fetched.
  const ran = await file.evaluate(() => {
    const script = document.createElement('script')
    script.textContent = 'window.__injected = true'
    document.body.append(script)
    return (window as unknown as { __injected?: boolean }).__injected ?? false
  })
  expect(ran).toBe(false)
  expect(fetched).toEqual([])
})
