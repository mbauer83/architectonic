/**
 * Engagements and spaces (acceptance EN.1, EN.2, EN.4; 4.1): the engagements served, a repository looked
 * at before anything is attached — and refused where it cannot be — and spaces made, filled and held to
 * one space per content group. No address on the page is a path on the server's disk.
 */
import type { Page } from '@playwright/test'
import { chooseInAccountMenu, expect, shot, signedIn, test } from './deployment'

const engagement = (): string => (process.env.E2E_ACCOUNTS_ENGAGEMENTS ?? '').split(',')[0] ?? ''

const section = async (page: Page, name: string): Promise<void> => {
  await chooseInAccountMenu(page, /^Administration/)
  await page.getByTestId('administration-nav').getByRole('link', { name, exact: true }).click()
}

test('the engagements served are listed by address; a folder that is not there is refused at the check', async ({ page }) => {
  await signedIn(page)
  await section(page, 'Engagements')

  const listed = page.getByTestId('engagements')
  await expect(listed).toContainText(`/e/${engagement()}/`)
  await expect(listed).not.toContainText(/\/(home|tmp|var)\//)
  await shot(page, '07-g-list')

  await page.getByRole('button', { name: 'Add engagement' }).click()
  const form = page.getByTestId('attach-engagement')
  await form.getByLabel('Name').fill('NOT-THERE')
  await form.getByLabel('A folder on the server').check()
  await form.getByLabel('Folder', { exact: true }).fill('no-such-folder')
  await page.getByRole('dialog').getByRole('button', { name: 'Check repository' }).click()

  await expect(form.getByRole('alert').or(page.getByTestId('engagement-check'))).toBeVisible()
  await shot(page, '07-g-refused')
  await expect(page.getByRole('dialog').getByRole('button', { name: 'Attach' })).toHaveCount(0)
})

test('a space is made and filled; the same content group in a second space is refused (4.1)', async ({ page }) => {
  await signedIn(page)
  await section(page, 'Spaces')

  for (const name of ['storefront', 'second']) {
    await page.getByRole('button', { name: 'New space' }).click()
    await page.getByRole('dialog').getByLabel('Name').fill(name)
    await page.getByRole('dialog').getByRole('button', { name: 'Make space' }).click()
    await expect(page.getByTestId('space-detail')).toContainText(name)
    await page.getByRole('button', { name: '+ Add content' }).click()
    const picker = page.getByTestId('space-content-picker')
    await expect(picker).toContainText(`The whole of ${engagement()}`)
    // A content group, not the whole engagement: a group is in one space at most.
    await picker.getByRole('radio').nth(1).check()
    await page.getByRole('dialog').getByRole('button', { name: 'Add' }).click()
  }

  // The server refuses the overlap; naming the space that holds the group is the server's message to add.
  await expect(page.getByTestId('space-refused')).toContainText('Already in another space')
  await shot(page, '07-s-overlap')
  await page.getByRole('dialog').getByRole('button', { name: 'Cancel' }).click()
  await expect(page.getByTestId('spaces')).toContainText(engagement())
  await shot(page, '07-s-list')

  for (const name of ['second', 'storefront']) {
    await page.getByTestId('spaces').getByRole('button', { name: new RegExp(name) }).click()
    await page.getByRole('button', { name: 'Delete space…' }).click()
    await page.getByRole('dialog').getByRole('button', { name: 'Delete space' }).click()
    await expect(page.getByTestId('spaces')).not.toContainText(name)
  }
})
