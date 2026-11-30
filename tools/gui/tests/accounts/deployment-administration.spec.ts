/**
 * Deployment (acceptance DE.1, DE.2, DE.3): system administrators added and removed after a preview, one's
 * own removal refused while nobody else is active, and the sign-in and network settings each named.
 */
import type { Page } from '@playwright/test'
import { chooseInAccountMenu, expect, shot, signedIn, test } from './deployment'

const section = async (page: Page, name: string): Promise<void> => {
  await chooseInAccountMenu(page, /^Administration/)
  await page.getByTestId('administration-nav').getByRole('link', { name, exact: true }).click()
}

test('a system administrator is added after a preview and removed again; one’s own removal waits for another', async ({ page }) => {
  await signedIn(page)
  const made = await page.evaluate(async () => (await fetch('/admin/api/access/accounts', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ login: 'sam@example.org', display_name: 'Sam Okafor' }),
  })).status)
  expect(made).toBe(201)
  await section(page, 'System administrators')
  const list = page.getByTestId('system-administrators')

  await expect(list.getByRole('button', { name: 'Remove my system administrator role' })).toBeDisabled()
  await expect(page.getByTestId('last-administrator')).toBeVisible()
  await shot(page, '09-d-self-last')

  await page.getByRole('button', { name: 'Add system administrator…' }).click()
  await page.getByRole('dialog').getByLabel('Account').selectOption({ label: 'Sam Okafor — sam@example.org' })
  await page.getByRole('dialog').getByRole('button', { name: 'Next' }).click()
  await expect(page.getByRole('dialog')).toContainText('They reach everything in every engagement')
  await shot(page, '09-d-add')
  await page.getByRole('dialog').getByRole('button', { name: 'Make system administrator' }).click()
  await expect(list).toContainText('Sam Okafor')
  await expect(list.getByRole('button', { name: 'Remove my system administrator role' })).toBeEnabled()
  await shot(page, '09-d-admins')

  await list.locator('li', { hasText: 'Sam Okafor' }).getByRole('button', { name: 'Remove system administrator role' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Remove system administrator role' }).click()
  await expect(list).not.toContainText('Sam Okafor')
})

test('sign-in and network name each setting that decides them', async ({ page }) => {
  await signedIn(page)
  await section(page, 'Sign-in and network')

  const settings = page.getByTestId('sign-in-settings')
  await expect(settings.getByRole('row', { name: /Transport/ })).toContainText('auth.transport')
  await expect(settings.getByRole('row', { name: /E-mail/ })).toContainText('shown to the administrator')
  await shot(page, '09-s-http')
})
