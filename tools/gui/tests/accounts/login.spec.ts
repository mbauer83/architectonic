/**
 * Logging in to a deployment that serves accounts over plain HTTP.
 *
 * The reader is told that the connection is not encrypted before they type anything, and on every
 * page after; a wrong password says nothing about which half was wrong; logging out leaves nothing
 * of the application reachable.
 *
 * @verifies REQ@1796315253.gTbxSyo
 */
import { accountControl, administrator, chooseInAccountMenu, expect, getFromThePage, logIn, signOut, test } from './deployment'

test('the page is outside a secure context, as an intranet host over HTTP is', async ({ page }) => {
  await page.goto('/login')

  expect(await page.evaluate(() => window.isSecureContext)).toBe(false)
})

test('nobody logged in is taken to the login page and told the connection is not encrypted', async ({ page }) => {
  await page.goto('/entities')

  await expect(page).toHaveURL(/\/login\?next=/)
  await expect(page.getByTestId('unencrypted-warning')).toContainText('Not encrypted')
  await expect(accountControl(page)).toHaveCount(0)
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
  await page.getByLabel('E-mail').fill(administrator().login)
  await page.getByLabel('Password').fill(administrator().password)
  await page.getByRole('button', { name: 'Sign in' }).click()

  await expect(page).toHaveURL(/\/entities/)
  await expect(page.getByTestId('transport-state')).toContainText('Not encrypted (HTTP)')
  await chooseInAccountMenu(page, /Access tokens/)
  await expect(page.getByTestId('transport-state')).toBeVisible()
})

test('logging out leaves the login page and nothing else', async ({ page }) => {
  await logIn(page)
  await expect(accountControl(page)).toBeVisible()
  await page.evaluate(() => {
    localStorage.setItem('arch_group_model-project', 'a-project')
    sessionStorage.setItem('arch.diagram-return', '{}')
    localStorage.setItem('arch.preferences.theme', 'dark')
    localStorage.setItem('another-page-on-this-origin', 'kept')
  })

  await signOut(page)

  await expect(page).toHaveURL(/\/login/)
  await expect(page.getByTestId('sign-in-reason')).toHaveText('Signed out.')
  expect(await page.evaluate(() => [
    localStorage.getItem('arch_group_model-project'), sessionStorage.getItem('arch.diagram-return'),
    localStorage.getItem('arch.preferences.theme'), localStorage.getItem('another-page-on-this-origin'),
  ])).toEqual([null, null, 'dark', 'kept'])
  await page.goto('/entities')
  await expect(page).toHaveURL(/\/login\?next=/)
  expect((await getFromThePage(page, '/api/entities')).status).toBe(401)
})
