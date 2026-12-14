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

  // The reach, the flow and the list are offered in the diagram page's words.
  await stops.first().click({ force: true })
  const panel = file.locator('#pr-panel')
  await expect(panel.getByRole('group', { name: 'Incoming reach' }).getByRole('button', { name: '1 step' }))
    .toHaveAttribute('aria-pressed', 'true')
  await expect(panel.getByRole('group', { name: 'Outgoing reach' }).getByRole('button', { name: 'none' })).toBeVisible()
  await expect(panel.getByTestId('reader-flow')).toHaveText('▶ Animate')
  await expect(panel.getByTestId('reader-drawn')).toContainText(/Drawn here \d+ incoming · \d+ outgoing/)
  await expect(panel).not.toContainText('Leads here')
  await file.keyboard.press('Escape')

  // The window zooms by its cluster, the wheel and the keys, and pans by a drag, as the page's does.
  const percent = async () => Number((await file.getByTestId('zoom-percent').textContent())?.replace('%', ''))
  const opened = await percent()
  expect(opened).toBeGreaterThan(0)
  await file.getByTestId('zoom-in').click()
  expect(await percent()).toBeGreaterThan(opened)
  await file.getByTestId('zoom-fit').click()
  const window = (await file.locator('#pr-picture').boundingBox())!
  await file.mouse.move(window.x + window.width / 2, window.y + window.height / 2)
  const fitted = await percent()
  await file.mouse.wheel(0, -200)
  await expect.poll(percent).toBeGreaterThan(fitted)
  const canvas = file.locator('.pr-canvas')
  const before = (await canvas.boundingBox())!
  await file.mouse.move(window.x + 40, window.y + 40)
  await file.mouse.down()
  await file.mouse.move(window.x + 140, window.y + 90, { steps: 4 })
  await file.mouse.up()
  const after = (await canvas.boundingBox())!
  expect(Math.round(after.x - before.x)).toBe(100)
  expect(Math.round(after.y - before.y)).toBe(50)
  await file.locator('#pr-picture').focus()
  const zoomed = await percent()
  await file.keyboard.press('-')
  expect(await percent()).toBeLessThan(zoomed)
  // The window takes what the head and the foot leave, and the panel stands beside it.
  const viewport = file.viewportSize()!
  expect(window.height).toBeGreaterThan(viewport.height / 2)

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
