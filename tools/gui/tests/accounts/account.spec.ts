/**
 * Your account (acceptance SS.1–SS.7, SS.10, SS.11): one tab per need at its own address, the name edited
 * in place, sessions with *Sign out everywhere*, tokens, what the account may do here and why, and how to
 * connect an agent.
 *
 * @verifies REQ@1796315253.x2Sg1yy
 */
import { accountControl, chooseInAccountMenu, expect, shot, signedIn, test } from './deployment'

test('each tab is its own address, and the profile edits the name in place', async ({ page }) => {
  await signedIn(page)
  await chooseInAccountMenu(page, 'Your account')
  await expect(page).toHaveURL(/\/account$/)

  await page.getByTestId('profile').getByRole('button', { name: /none yet|Administrator|admin/ }).click()
  await page.getByRole('textbox', { name: 'Name' }).fill('Ada Brandt')
  await page.getByRole('button', { name: 'Save' }).click()

  await expect(accountControl(page)).toContainText('Ada Brandt')
  await expect(page.getByTestId('profile-origin')).toContainText('local, with a password')
  await shot(page, '01-acct-profile')
  await page.goto('/account/sessions')
  await expect(page.getByRole('link', { name: 'Sessions' })).toHaveClass(/tab--current/)
})

test('a wrong current password is refused on its field', async ({ page }) => {
  await signedIn(page)
  await page.goto('/account/password')
  await expect(page.getByTestId('password-rule')).toHaveText(/^Between \d+ and \d+ characters\.$/)

  await page.getByLabel('Current password').fill('not the current password')
  await page.getByLabel('New password').fill('a long enough new password')
  await page.getByLabel('The same again').fill('a long enough new password')
  await page.getByRole('button', { name: 'Change password' }).click()

  await expect(page.getByRole('alert')).toContainText('current password')
  await shot(page, '01-w-wrong')
})

test('sessions list this browser first; signing out everywhere asks first, with the count', async ({ page }) => {
  await signedIn(page)
  await page.goto('/account/sessions')

  await expect(page.getByTestId('sessions').locator('li').first()).toContainText('This browser')
  await page.getByRole('button', { name: 'Sign out everywhere' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toContainText('access tokens keep working')
  await expect(dialog.getByRole('button', { name: /^End \d+ session/ })).toBeVisible()
  await expect(dialog.getByRole('button', { name: 'Cancel' })).toBeFocused()
  await shot(page, '01-x-confirm')
  await page.keyboard.press('Escape')
  await expect(dialog).toHaveCount(0)
})

test('a token past the limit is refused on its field, naming the limit; a new one is shown once', async ({ page }) => {
  await signedIn(page)
  await page.goto('/account/tokens')
  const newToken = page.getByRole('button', { name: 'New token' })
  await expect(page.getByTestId('token-form').or(newToken)).toBeVisible()
  if (await newToken.isVisible()) await newToken.click()

  await page.getByPlaceholder('what it is for, e.g. laptop agent').fill('too long lived')
  await page.getByLabel('Lives for (days)').fill('9999')
  await expect(page.getByTestId('token-summary')).toContainText('for 9999 days')
  await page.getByRole('button', { name: 'Make token' }).click()
  await expect(page.getByTestId('lifetime-refused')).toContainText(/between 1 and \d+ days/)
  await shot(page, '01-t-refused')

  await page.getByLabel('Lives for (days)').fill('7')
  await page.getByRole('button', { name: 'Make token' }).click()
  const text = (await page.getByTestId('token-text').textContent()) ?? ''
  await expect(page.getByTestId('new-token').getByRole('button', { name: 'Copy' }).first()).toBeFocused()
  for (const snippet of await page.locator('[data-snippet]').allTextContents()) expect(snippet).not.toContain(text)
  await shot(page, '01-t-minted')
  await page.getByRole('button', { name: 'I have stored it' }).click()
  await expect(page.getByText('too long lived').first()).toBeVisible()
  await shot(page, '01-t-list')
})

test('what I can do here draws the grid, and a cell says why', async ({ page }) => {
  await signedIn(page)
  await chooseInAccountMenu(page, 'What I can do here')

  const grid = page.getByTestId('access-grid')
  await expect(grid).toContainText('read · write')
  await grid.getByRole('button').first().click()

  await expect(page.getByTestId('access-explanation')).toContainText('Policies')
  await shot(page, '01-c-why')
})

test('connect an agent gives the addresses and leads to a token in two steps', async ({ page }) => {
  await signedIn(page)
  await chooseInAccountMenu(page, 'Connect an agent')

  const help = page.getByTestId('connect-agent')
  await expect(help).toContainText('/mcp/read')
  await expect(help).toContainText('/mcp/write')
  await shot(page, '01-n-help')
  // The step offers a token already made or a link to make one, once the tokens are read; which of the two
  // depends on whether an earlier spec left this account a token, so the spec waits for either.
  const make = help.getByRole('link', { name: 'Make a token' })
  await expect(help.getByRole('combobox', { name: 'Token' }).or(make)).toBeVisible()
  if (await make.isVisible()) {
    await make.click()
    await expect(page.getByRole('button', { name: 'Make token' })).toBeVisible()
  }
})
