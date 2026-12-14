/**
 * The enterprise loop on one ordinary deployment, driven as its one user does: promote two artifacts, save the
 * working branch and submit it for review from Proposed changes, open the review from the Changes menu, accept
 * one artifact and reject the other with a reason, and take the rejected one back into the engagement.
 *
 * The deployment is not in admin mode. Reviewing is the `enterprise-maintainer` role's, which the one user of an
 * installation without accounts holds, and this deployment can carry a decision out: its enterprise clone has a
 * remote it pushes to.
 */
import { expect, test as base, type Page } from '@playwright/test'

const test = base.extend({
  // eslint-disable-next-line no-empty-pattern -- Playwright's fixture signature
  baseURL: async ({}, use) => {
    const origin = process.env.E2E_LOOP_ORIGIN
    if (!origin) throw new Error('E2E_LOOP_ORIGIN is not set: this spec runs under playwright.loop.config.ts')
    await use(origin)
  },
})

const ACCEPTED = { id: 'ART@1796315360.6jdpURI.credential-lifecycle-test-suite', name: 'Credential Lifecycle Test Suite' }
const REJECTED = {
  id: 'ART@1796315360.2eJSLpY.engagement-and-space-isolation-test-suite',
  name: 'Engagement and Space Isolation Test Suite',
}
const SHOTS = process.env.E2E_LOOP_SHOTS

const shoot = async (page: Page, name: string) => {
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true })
}

const promote = async (page: Page, artifactId: string) => {
  await page.goto(`/promote?entity_id=${encodeURIComponent(artifactId)}`)
  const promoteButton = page.getByRole('button', { name: /^Promote 1 artifact/ })
  await expect(promoteButton).toBeEnabled({ timeout: 30_000 })
  await promoteButton.click()
  await expect(page.getByRole('heading', { name: 'Promotion complete' })).toBeVisible({ timeout: 60_000 })
}

test.describe.serial('from a promotion to a decided review', () => {
  test('a promotion leads to Proposed changes, where it is saved and submitted for review', async ({ page }) => {
    await promote(page, REJECTED.id)
    await promote(page, ACCEPTED.id)
    await expect(page.getByTestId('promotion-next-step')).toBeVisible()
    await shoot(page, '01-promotion-complete')

    await page.getByRole('link', { name: 'Save and submit for review' }).click()
    await expect(page).toHaveURL(/\/changes$/)
    const panel = page.getByTestId('enterprise-branch-panel')
    await expect(panel.getByTestId('enterprise-branch-state')).toHaveText('Unsaved enterprise changes')
    await shoot(page, '02-proposed-changes-unsaved')

    await panel.getByRole('button', { name: 'Save enterprise changes' }).click()
    const dialog = page.getByRole('dialog')
    await expect(dialog).toContainText(ACCEPTED.id)
    await expect(dialog).toContainText(REJECTED.id)
    await dialog.getByLabel('Commit message').fill('Promote two test suites')
    await dialog.getByRole('button', { name: 'Save & Commit' }).click()
    await expect(dialog).toContainText(/Committed [0-9a-f]{8} on branch arch\/work-/)
    await dialog.getByText('Close', { exact: true }).click()

    await expect(panel.getByTestId('enterprise-branch-state')).toHaveText('Ready to submit')
    await shoot(page, '03-proposed-changes-ready')
    await panel.getByRole('button', { name: 'Submit for review' }).click()
    await expect(dialog).toBeVisible()
    await dialog.getByRole('button', { name: 'Submit for Review' }).click()
    await expect(dialog).toContainText(/submitted/i, { timeout: 60_000 })
    await shoot(page, '04-submitted')
    await dialog.getByText('Close', { exact: true }).click()
    await expect(panel.getByTestId('enterprise-branch-state')).toHaveText('Awaiting review')
  })
})
