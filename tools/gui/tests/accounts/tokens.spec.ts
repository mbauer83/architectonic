/**
 * Making a personal access token on a page outside a secure context.
 *
 * The token is shown once and copied with a button. `navigator.clipboard` does not exist on an HTTP
 * intranet host, so the copy has to work through its fallback, and the page must not throw for want
 * of the API.
 */
import { chooseInAccountMenu, expect, getFromThePage, logIn, test } from './deployment'

test('a token is shown once, copied without the clipboard API, and works', async ({ page }) => {
  const failures: string[] = []
  page.on('pageerror', (error) => failures.push(error.message))
  await logIn(page)
  await chooseInAccountMenu(page, /Access tokens/)
  expect(await page.evaluate(() => 'clipboard' in navigator && navigator.clipboard !== undefined)).toBe(false)

  // With tokens already made the list comes first, and the form opens on New token.
  const newToken = page.getByRole('button', { name: 'New token' })
  await expect(page.getByTestId('token-form').or(newToken)).toBeVisible()
  if (await newToken.isVisible()) await newToken.click()
  await page.getByPlaceholder('what it is for, e.g. laptop agent').fill('browser run')
  await page.getByRole('button', { name: 'Make token' }).click()

  const shown = page.getByTestId('token-text')
  await expect(shown).toHaveText(/^arch_pat_[0-9a-f]{64}_[0-9a-f]{8}$/)
  const token = (await shown.textContent()) ?? ''
  await page.getByTestId('new-token').getByRole('button', { name: 'Copy' }).first().click()
  expect(failures).toEqual([])

  const asTheToken = await getFromThePage(page, '/api/access/me', { bearer: token })
  expect(asTheToken.status).toBe(200)
  expect((JSON.parse(asTheToken.body) as { principal: { credential: string } }).principal.credential).toBe('token')

  await page.getByRole('button', { name: 'I have stored it' }).click()
  await expect(page.getByTestId('token-text')).toHaveCount(0)
  await page.reload()
  await expect(page.getByText(token)).toHaveCount(0)
  await expect(page.getByText('browser run')).toBeVisible()
})
