/**
 * The account control (acceptance AC.1, AC.2, AC.5, AC.9; 5.3a): every signed-in user sees who they are
 * and their roles here, reaches their tokens in two steps, and only those who administer see
 * Administration.
 */
import { accountControl, chooseInAccountMenu, expect, logIn, signOut, test } from './deployment'

test('a system administrator sees their standing and Administration of the deployment', async ({ page }) => {
  await logIn(page)

  await accountControl(page).getByRole('button').first().click()

  await expect(page.getByTestId('roles-here')).toContainText('System administrator')
  await expect(page.getByRole('menuitem').first()).toHaveText(/Administration\s+deployment/)
  await page.screenshot({ path: 'test-results/shots/00-a-sysadmin.png' })
})

test('the account menu is operated from the keyboard and Escape returns the focus', async ({ page }) => {
  await logIn(page)
  const toggle = accountControl(page).getByRole('button').first()

  await toggle.focus()
  await page.keyboard.press('ArrowDown')
  await expect(page.getByRole('menuitem').first()).toBeFocused()
  await page.keyboard.press('Escape')

  await expect(page.getByRole('menu')).toHaveCount(0)
  await expect(toggle).toBeFocused()
})

test('menu › Access tokens reaches the token form in two steps', async ({ page }) => {
  await logIn(page)

  await chooseInAccountMenu(page, /Access tokens/)

  await expect(page.getByRole('button', { name: 'Make token' })).toBeVisible()
})

test('signing out says so on the sign-in page', async ({ page }) => {
  await logIn(page)

  await signOut(page)

  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible()
  await expect(page.getByTestId('sign-in-reason')).toHaveText('Signed out.')
  await page.screenshot({ path: 'test-results/shots/00-s-out.png' })
})
