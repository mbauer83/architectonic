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

test('link validity is edited within its range; outside it the field names the range', async ({ page }) => {
  await signedIn(page)
  await section(page, 'E-mail')
  await expect(page.getByTestId('mail-state')).toContainText('No mail is sent')
  const form = page.getByTestId('link-validity')

  await form.getByLabel('A reset link, in minutes').fill('99999')
  await form.getByRole('button', { name: 'Save' }).click()
  await expect(form.getByRole('alert')).toContainText(/\d+/)
  await shot(page, '09-m-validity-refused')

  await form.getByLabel('A reset link, in minutes').fill('30')
  await form.getByRole('button', { name: 'Save' }).click()
  await expect(form.getByRole('status')).toContainText('Saved')
  await form.getByRole('button', { name: 'Use the settings file' }).click()
  await expect(form).toContainText('as the settings file says')
})

test('the plain-HTTP cap of the assurance store is raised after a confirmation and set back to the default', async ({ page }) => {
  await signedIn(page)
  await section(page, 'Assurance store')
  const card = page.getByTestId('assurance-transport')

  await expect(card.getByTestId('transport-level')).toHaveText('TLP:GREEN')
  await expect(card).toContainText('whatever a person’s clearance')
  await expect(card).toContainText('The default, TLP:GREEN.')

  await card.getByLabel('Most sensitive level served over plain HTTP').selectOption('TLP:AMBER')
  await card.getByRole('button', { name: 'Save' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toContainText('cross the network in cleartext')
  await shot(page, '09-a-transport-raise')
  await dialog.getByRole('button', { name: 'Raise to TLP:AMBER' }).click()
  await expect(card.getByTestId('transport-level')).toHaveText('TLP:AMBER')
  await expect(card).toContainText(/Set .+ by .+; the default is TLP:GREEN\./)

  await card.getByRole('button', { name: 'Use the default' }).click()
  await expect(card.getByTestId('transport-level')).toHaveText('TLP:GREEN')
  await expect(card).toContainText('The default, TLP:GREEN.')
})

test('the assurance items with no engagement are listed and given to an engagement after a confirmation', async ({ page }) => {
  await signedIn(page)
  const asThePage = (method: string, path: string, body?: unknown) => page.evaluate(async ({ verb, asked, sent }) => {
    const response = await fetch(asked, {
      method: verb, headers: { 'Content-Type': 'application/json' },
      body: sent === undefined ? undefined : JSON.stringify(sent),
    })
    return { status: response.status, body: await response.text() }
  }, { verb: method, asked: path, sent: body })
  const me = JSON.parse((await asThePage('GET', '/api/access/me')).body) as { principal: { id: string } }
  const clearance = { on: 'deployment', role: 'clearance-red', subject_kind: 'account', subject_id: me.principal.id }
  // The fixture's content was made before items recorded an engagement; reading all of it over plain HTTP
  // takes a clearance and the cap raised. Both are put back afterwards.
  const cleared = await asThePage('POST', '/admin/api/access/changes', { changes: [{ kind: 'assign_role', ...clearance }] })
  expect(cleared.status, cleared.body).toBe(200)
  expect((await asThePage('PUT', '/admin/api/access/assurance-transport', { level: 'TLP:RED' })).status).toBe(200)
  try {
    await section(page, 'Assurance store')
    const card = page.getByTestId('unassigned-assurance')
    await expect(card.getByTestId('unassigned-count')).toContainText('record no engagement')
    await expect(card.getByTestId('unassigned-analyses').getByRole('listitem').first()).toBeVisible()
    await shot(page, '09-a-unassigned')

    await card.getByRole('button', { name: /^Give them to / }).click()
    const dialog = page.getByRole('dialog')
    await expect(dialog).toContainText('cannot be taken back')
    await dialog.getByRole('button', { name: /^Give them to / }).click()
    await expect(card.getByRole('status')).toContainText(/Gave \d+ items? to /)
    await expect(card.getByTestId('unassigned-none')).toBeVisible()
  } finally {
    await asThePage('PUT', '/admin/api/access/assurance-transport', { level: null })
    await asThePage('POST', '/admin/api/access/changes', { changes: [{ kind: 'remove_role', ...clearance }] })
  }
})
