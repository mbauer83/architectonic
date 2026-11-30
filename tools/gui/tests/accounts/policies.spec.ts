/**
 * Policies (acceptance PO.1, PO.4, PO.5, PO.6; 6.3): the set in force read only, a text with a problem
 * refused at preview with nothing activated, an activation that names its counts, and an earlier
 * activation compared and its text used again. The text activated is the one in force, so nothing this
 * spec does changes what the other specs may do.
 */
import type { Page } from '@playwright/test'
import { chooseInAccountMenu, expect, shot, signedIn, test } from './deployment'

const openPolicies = async (page: Page): Promise<void> => {
  await signedIn(page)
  await chooseInAccountMenu(page, /^Administration/)
  await page.getByTestId('administration-nav').getByRole('link', { name: 'Policies', exact: true }).click()
  await expect(page.getByTestId('policies-in-force')).toBeVisible()
}

test.describe.serial('policies', () => {
  test('the set in force is shown read only, with its roles and the floor', async ({ page }) => {
    await openPolicies(page)

    await expect(page.getByTestId('policies-in-force')).toContainText('Reader')
    await expect(page.getByTestId('policies-in-force')).toContainText('System administrators reach everything')
    // The fixture's deployment writes no policies of its own; the shipped ones hold.
    await expect(page.getByTestId('policy-text')).toContainText('the shipped policies hold')
    await shot(page, '05-p-active')
  })

  test('a text with a problem is refused at preview, and the text in force activates with its counts', async ({ page }) => {
    await openPolicies(page)
    await page.getByRole('button', { name: 'Edit' }).click()
    const text = page.getByLabel('Policy text')
    const inForce = await text.inputValue()

    await text.fill(`${inForce}\nthis is not a policy;`)
    await page.getByRole('button', { name: 'Preview changes' }).click()
    await expect(page.getByTestId('policy-preview')).toContainText('nothing can be activated')
    await expect(page.getByRole('button', { name: 'Activate…' })).toHaveCount(0)
    await shot(page, '05-p-problems')

    await text.fill(inForce)
    await page.getByRole('button', { name: 'Preview changes' }).click()
    await expect(page.getByTestId('policy-preview')).toContainText('Nothing changes')
    await page.getByRole('button', { name: 'Activate…' }).click()
    const confirm = page.getByRole('dialog').getByRole('button', { name: 'Activate: 0 gained, 0 lost' })
    await expect(confirm).toBeVisible()
    await shot(page, '05-p-confirm')
    await confirm.click()

    await expect(page.getByTestId('policy-activated')).toBeVisible()
    await shot(page, '05-p-done')
  })

  test('an earlier activation is compared with the set in force and its text used for a new preview', async ({ page }) => {
    await openPolicies(page)
    await page.getByRole('button', { name: /Activations/ }).click()

    await page.getByTestId('policy-history').getByRole('button', { name: 'Compare' }).first().click()
    await expect(page.getByTestId('policy-diff')).toBeVisible()
    await shot(page, '05-p-diff')
    await page.getByRole('button', { name: 'Use this text' }).click()

    await expect(page.getByTestId('policy-editor')).toBeVisible()
    await expect(page.getByRole('button', { name: 'Preview changes' })).toBeVisible()
  })
})
