/**
 * Credentials across the deployment (acceptance TK.1, TK.3; 1.4c): every token in the one token table,
 * with its owner, revoked one or several at once, and no way to make a token for someone else; connected
 * apps explained by how they come to be listed.
 */
import type { Page } from '@playwright/test'
import { chooseInAccountMenu, expect, shot, signedIn, test } from './deployment'

const section = async (page: Page, name: string): Promise<void> => {
  await chooseInAccountMenu(page, /^Administration/)
  await page.getByTestId('administration-nav').getByRole('link', { name, exact: true }).click()
}

test('every token is listed with its owner and revoked after a confirmation; none is made here', async ({ page }) => {
  await signedIn(page)
  const made = await page.evaluate(async () => {
    const response = await fetch('/api/access/tokens', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: 'to be revoked', write: false, assurance: false, destructive: false, lifetime_days: 3 }),
    })
    return response.status
  })
  expect(made).toBe(201)
  await section(page, 'Tokens')

  const row = page.getByRole('row', { name: /to be revoked/ })
  await expect(row).toContainText('admin')
  await expect(page.getByRole('button', { name: /Make token|New token/ })).toHaveCount(0)
  await row.getByRole('checkbox').check()
  await shot(page, '08-k-list')
  await page.getByRole('button', { name: 'Revoke 1…' }).click()
  await expect(page.getByRole('dialog')).toContainText('refused from now on')
  await page.getByRole('dialog').getByRole('button', { name: 'Revoke' }).click()

  await expect(page.getByRole('row', { name: /to be revoked/ })).toHaveCount(0)
})

test('connected apps say how an app comes to be listed', async ({ page }) => {
  await signedIn(page)
  await section(page, 'Connected apps')

  await expect(page.getByText('You allow it on the consent page.')).toBeVisible()
  await shot(page, '08-o-list')
})
