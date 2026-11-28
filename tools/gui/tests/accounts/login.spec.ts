/**
 * Logging in to a deployment that serves accounts over plain HTTP.
 *
 * The reader is told that the connection is not encrypted before they type anything, and on every
 * page after; a wrong password says nothing about which half was wrong; logging out leaves nothing
 * of the application reachable.
 */
import { administrator, expect, getFromThePage, logIn, test } from './deployment'

test('the page is outside a secure context, as an intranet host over HTTP is', async ({ page }) => {
  await page.goto('/login')

  expect(await page.evaluate(() => window.isSecureContext)).toBe(false)
})

test('nobody logged in is taken to the login page and told the connection is not encrypted', async ({ page }) => {
  await page.goto('/entities')

  await expect(page).toHaveURL(/\/login\?next=/)
  await expect(page.getByTestId('unencrypted-warning')).toContainText('This connection is not encrypted')
  await expect(page.getByRole('button', { name: 'Log out' })).toHaveCount(0)
})

test('a wrong password and an unknown name are refused in the same words', async ({ page }) => {
  await logIn(page, administrator().login, 'not the password at all')
  await expect(page.getByRole('alert')).toBeVisible()
  const wrongPassword = await page.getByRole('alert').textContent()

  await logIn(page, 'nobody-of-that-name', administrator().password)
  await expect(page.getByRole('alert')).toBeVisible()

  expect(await page.getByRole('alert').textContent()).toBe(wrongPassword)
  await expect(page).toHaveURL(/\/login/)
})

test('the administrator logs in, is taken where they were going, and is still told on every page', async ({ page }) => {
  await page.goto('/entities')
  await expect(page).toHaveURL(/\/login\?next=/)
  await page.getByLabel('Name').fill(administrator().login)
  await page.getByLabel('Password').fill(administrator().password)
  await page.getByRole('button', { name: 'Log in' }).click()

  await expect(page).toHaveURL(/\/entities/)
  await expect(page.getByTestId('transport-state')).toContainText('Not encrypted (HTTP)')
  await page.getByRole('link', { name: 'Access tokens' }).click()
  await expect(page.getByTestId('transport-state')).toBeVisible()
})

test('logging out leaves the login page and nothing else', async ({ page }) => {
  await logIn(page)
  await expect(page.getByRole('button', { name: 'Log out' })).toBeVisible()

  await page.getByRole('button', { name: 'Log out' }).click()

  await expect(page).toHaveURL(/\/login/)
  await page.goto('/entities')
  await expect(page).toHaveURL(/\/login\?next=/)
  expect((await getFromThePage(page, '/api/entities')).status).toBe(401)
})
