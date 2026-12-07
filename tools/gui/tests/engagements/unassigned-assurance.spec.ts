/**
 * Assurance items with no engagement, where several engagements are served (7.5): nothing is assigned when the
 * store opens, so the items the fixture made before engagements were recorded are listed, and a system
 * administrator gives the ones within their view to one engagement after a confirmation.
 */
import type { Page } from '@playwright/test'

import { chooseInAccountMenu, expect, shot, signedIn, test } from '../accounts/deployment'

const section = async (page: Page, name: string): Promise<void> => {
  await chooseInAccountMenu(page, /^Administration/)
  await page.getByTestId('administration-nav').getByRole('link', { name, exact: true }).click()
}

test('an administrator without a clearance is told that a clearance is what is missing', async ({ page }) => {
  await signedIn(page)
  await section(page, 'Assurance store')

  // The server's refusal, as the card shows it: it was a bare "You are not permitted to do this." (B176.2).
  const refusal = page.getByTestId('unassigned-assurance').getByRole('alert')
  await expect(refusal).toContainText('clearance')
  await shot(page, 'b176-2-unassigned-without-clearance')
})

test('the assurance items with no engagement are listed and given to one after a confirmation', async ({ page }) => {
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
  // The fixture's content was made before items recorded an engagement; with two engagements served it keeps
  // none. Reading all of it over plain HTTP takes a clearance and the cap raised. Both are put back afterwards.
  const cleared = await asThePage('POST', '/admin/api/access/changes', {
    changes: [{ kind: 'assign_role', ...clearance }],
  })
  expect(cleared.status, cleared.body).toBe(200)
  expect((await asThePage('PUT', '/admin/api/access/assurance-transport', { level: 'TLP:RED' })).status).toBe(200)
  try {
    await section(page, 'Assurance store')
    const card = page.getByTestId('unassigned-assurance')
    await expect(card.getByTestId('unassigned-count')).toContainText('record no engagement')
    await expect(card.getByTestId('unassigned-analyses').getByRole('listitem').first()).toBeVisible()
    // A level stored by its TLP 1.0 name is shown by its 2.0 name (B176.3).
    await expect(card.getByTestId('unassigned-analyses')).not.toContainText('TLP:WHITE')
    await shot(page, '09-a-unassigned')

    await card.getByRole('button', { name: /^Give them to / }).click()
    const dialog = page.getByRole('dialog')
    await expect(dialog).toContainText('cannot be taken back')
    await dialog.getByRole('button', { name: /^Give them to / }).click()
    await expect(card.getByRole('status')).toContainText(/Gave \d+ [^.]+ to /)
    await expect(card.getByTestId('unassigned-none')).toBeVisible()
  } finally {
    await asThePage('PUT', '/admin/api/access/assurance-transport', { level: null })
    await asThePage('POST', '/admin/api/access/changes', { changes: [{ kind: 'remove_role', ...clearance }] })
  }
})
