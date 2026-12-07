/**
 * One backend, two engagements: each is a place of its own in the address, and the page says which it
 * is in.
 *
 * The second engagement holds one entity whose name nothing in the first has, so what a page lists
 * shows which repository answered it.
 */
import type { Page } from '@playwright/test'

import { chooseInAccountMenu, expect, getFromThePage, logIn, test } from '../accounts/deployment'

const ONLY_IN_THE_SECOND = 'Only In The Second Engagement'

const engagements = (): string[] => (process.env.E2E_ACCOUNTS_ENGAGEMENTS ?? '').split(',')

/** Logged in, and arrived: the login leads to the first engagement, and a spec goes on from there. */
const loggedIn = async (page: Page): Promise<void> => {
  await logIn(page)
  await expect(page).toHaveURL(new RegExp(`/e/${engagements()[0]}/`))
}

test('an address that names no engagement leads to the first one the reader may open', async ({ page }) => {
  const [first] = engagements()
  await loggedIn(page)

  await page.goto('/entities')

  await expect(page).toHaveURL(new RegExp(`/e/${first}/entities`))
  await expect(page.getByTestId('engagement-switcher').getByRole('button')).toContainText(first)
})

test('each engagement lists its own content at its own address', async ({ page }) => {
  const [first, second] = engagements()
  await loggedIn(page)

  await page.goto(`/e/${second}/entities`)
  await expect(page.getByText(ONLY_IN_THE_SECOND).first()).toBeVisible()

  await page.goto(`/e/${first}/entities`)
  await expect(page.getByTestId('engagement-switcher').getByRole('button')).toContainText(first)
  await expect(page.getByText(ONLY_IN_THE_SECOND)).toHaveCount(0)
})

test('choosing another engagement opens it, and every request the page then makes is under it', async ({ page }) => {
  const [first, second] = engagements()
  await loggedIn(page)
  await page.goto(`/e/${first}/entities`)
  const asked: string[] = []
  page.on('request', (request) => {
    const path = new URL(request.url()).pathname
    if (path.includes('/api/')) asked.push(path)
  })

  await page.getByTestId('engagement-switcher').getByRole('button').click()
  await page.getByRole('menuitem', { name: second }).click()

  await expect(page).toHaveURL(new RegExp(`/e/${second}/`))
  await page.goto(`/e/${second}/entities`)
  await expect(page.getByText(ONLY_IN_THE_SECOND).first()).toBeVisible()
  const afterTheSwitch = asked.filter((path) => !path.startsWith(`/e/${first}/`))
  expect(afterTheSwitch.length).toBeGreaterThan(0)
  expect(afterTheSwitch.filter((path) => !path.startsWith(`/e/${second}/`))).toEqual([])
})

test('a link within an engagement stays in it, and so does a reload', async ({ page }) => {
  const [, second] = engagements()
  await loggedIn(page)
  await page.goto(`/e/${second}/entities`)

  await chooseInAccountMenu(page, /Access tokens/)
  await expect(page).toHaveURL(new RegExp(`/e/${second}/account/tokens`))

  await page.reload()
  await expect(page).toHaveURL(new RegExp(`/e/${second}/account/tokens`))
  await expect(page.getByTestId('engagement-switcher').getByRole('button')).toContainText(second)
})

test('an engagement that is not served is not found, and the plain content address is not either', async ({ page }) => {
  await loggedIn(page)
  await page.goto(`/e/${engagements()[0]}/entities`)

  expect((await getFromThePage(page, '/e/ENG-NOWHERE/api/entities')).status).toBe(404)
  expect((await getFromThePage(page, '/api/entities')).status).toBe(404)
  expect((await getFromThePage(page, '/api/access/me')).status).toBe(200)
})

test('at 1440 px, with the engagement switcher and the account control, the sync status reads whole', async ({ page }) => {
  // The search gives way before the status: the status read "Enterprise up t…" here (B176.7).
  await loggedIn(page)
  await page.goto(`/e/${engagements()[0]}/entities`)
  const status = page.locator('.nav__status .cluster__status')
  await expect(status).toBeVisible()
  await expect(page.getByTestId('account-control')).toBeVisible()

  const fits = await status.evaluate((chip) => ({
    text: chip.textContent?.trim(), shown: chip.clientWidth, needs: chip.scrollWidth,
  }))
  expect(fits.needs, `"${fits.text}" is cut`).toBeLessThanOrEqual(fits.shown)
  await page.screenshot({ path: `${process.env.E2E_SHOTS_DIR ?? 'test-results/shots'}/b176-7-nav-at-1440.png` })
})
