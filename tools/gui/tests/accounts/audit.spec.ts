/**
 * The decision log and Check access (acceptance AU.1, AU.2, AU.3; 5.4): entries as sentences that open to
 * their fields, read counts, and "can this person do this here" answered with why — and for a refusal,
 * whom to ask and Give a role.
 */
import type { Page } from '@playwright/test'
import { chooseInAccountMenu, expect, shot, signedIn, test } from './deployment'

const section = async (page: Page, name: string): Promise<void> => {
  await chooseInAccountMenu(page, /^Administration/)
  await page.getByTestId('administration-nav').getByRole('link', { name, exact: true }).click()
}

test('the decision log reads as sentences; an entry opens to its fields and to Check access', async ({ page }) => {
  await signedIn(page)
  await section(page, 'Decision log')

  const first = page.getByTestId('decisions').locator('li').first()
  await expect(first).toContainText(/was (allowed|refused): /)
  await shot(page, '06-l-list')
  await first.getByRole('button').first().click()
  await expect(first).toContainText('operation_id')
  await shot(page, '06-l-open')
  await first.getByRole('button', { name: 'Check access for this' }).click()
  await expect(page.getByTestId('check-access')).toBeVisible()

  await section(page, 'Decision log')
  await page.getByRole('tab', { name: 'Reads' }).click()
  await expect(page.getByTestId('reads')).toBeVisible()
  await shot(page, '06-l-reads')
})

test('Check access answers yes with the policy that decided, and no with whom to ask and Give a role', async ({ page }) => {
  await signedIn(page)
  const made = await page.evaluate(async () => {
    const response = await fetch('/admin/api/access/accounts', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ login: 'nora@example.org', display_name: 'Nora Without Roles' }),
    })
    return response.status
  })
  expect([201, 409, 422]).toContain(made)
  await section(page, 'Check access')
  const form = page.getByTestId('check-access')

  // Asked about the caller by default — the system administrator, whatever an earlier spec renamed them.
  await form.getByRole('button', { name: 'Check' }).click()
  await expect(page.getByTestId('access-answer')).toContainText(' can write')
  await expect(page.getByTestId('access-answer')).toContainText('Decided by')
  await shot(page, '06-w-allow')

  await form.getByLabel('Who').selectOption({ label: 'Nora Without Roles' })
  await form.getByRole('button', { name: 'Check' }).click()
  await expect(page.getByTestId('access-answer')).toContainText('Nora Without Roles cannot write')
  await expect(page.getByRole('button', { name: 'Give a role…' })).toBeVisible()
  await shot(page, '06-w-deny')

  await form.getByLabel('Which kind').selectOption({ label: '(whole grid)' })
  await form.getByRole('button', { name: 'Check' }).click()
  await expect(page.getByTestId('access-answer').getByTestId('access-grid')).toBeVisible()
  await shot(page, '06-w-grid')
})
