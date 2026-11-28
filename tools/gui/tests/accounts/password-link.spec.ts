/**
 * An account's holder sets their own password through a link.
 *
 * This deployment sends no mail, so the administrator who asks for the link is shown it once. The
 * spec asks the way the administration page will — as the administrator's session — then follows the
 * link as someone who is not logged in: the page takes the secret out of the address, says whose
 * password it sets, and the password chosen there is the one the account logs in with.
 */
import type { Page } from '@playwright/test'
import { expect, logIn, test } from './deployment'

const PASSWORD = 'nine amber lanterns over the weir'

/**
 * A request the page makes as its logged-in reader; the application's own `fetch` adds what a changing
 * request carries.
 */
const askAsThePage = (page: Page, path: string, body: unknown): Promise<{ status: number, body: string }> =>
  page.evaluate(async ({ path: asked, body: sent }) => {
    const response = await fetch(asked, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(sent),
    })
    return { status: response.status, body: await response.text() }
  }, { path, body })

const invited = async (page: Page, login: string): Promise<string> => {
  await logIn(page)
  await expect(page.getByRole('button', { name: 'Log out' })).toBeVisible()
  const made = await askAsThePage(page, '/admin/api/access/accounts', { login })
  expect(made.status, made.body).toBe(201)
  const account = JSON.parse(made.body) as { id: string }
  const asked = await askAsThePage(page, `/admin/api/access/accounts/${account.id}/password-links`, {})
  expect(asked.status, asked.body).toBe(201)
  const answer = JSON.parse(asked.body) as { kind: string, delivery: string, link: string }
  expect([answer.kind, answer.delivery]).toEqual(['invite', 'shown'])
  await page.getByRole('button', { name: 'Log out' }).click()
  await expect(page).toHaveURL(/\/login/)
  return answer.link
}

test('an invited person sets their password through the link and logs in with it', async ({ page }) => {
  const link = await invited(page, 'pat')

  await page.goto(link)

  await expect(page.getByTestId('link-account')).toContainText('pat')
  // The secret is gone from the address as soon as the page has it.
  expect(new URL(page.url()).hash).toBe('')
  await expect(page.getByTestId('unencrypted-warning')).toBeVisible()
  await page.getByLabel('New password').fill(PASSWORD)
  await page.getByLabel('The same again').fill(PASSWORD)
  await page.getByRole('button', { name: 'Set password' }).click()
  await expect(page.getByTestId('password-set')).toBeVisible()

  await page.getByRole('link', { name: 'Log in' }).click()
  await page.getByLabel('Name').fill('pat')
  await page.getByLabel('Password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Log in' }).click()
  await expect(page.getByRole('button', { name: 'Log out' })).toBeVisible()

  // Used once: the same link sets nothing a second time, for anyone.
  await page.getByRole('button', { name: 'Log out' }).click()
  await expect(page).toHaveURL(/\/login/)
  await page.goto(link)
  await expect(page.getByTestId('link-unusable')).toBeVisible()
})

test('a link nobody issued reads as a used one, and the page asks for no password', async ({ page }) => {
  await page.goto(`/access/set-password#arch_pwl_${'A'.repeat(43)}`)

  await expect(page.getByTestId('link-unusable')).toBeVisible()
  await expect(page.getByLabel('New password')).toHaveCount(0)
})

test('a deployment without mail tells a reader who forgot their password whom to ask', async ({ page }) => {
  await page.goto('/login')
  await page.getByLabel('Name').fill('nobody-of-that-name')

  await page.getByTestId('forgot-password').click()

  await expect(page.getByTestId('reset-asked')).toContainText('Ask an administrator')
  await expect(page).toHaveURL(/\/login/)
})
