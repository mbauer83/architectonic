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
const REASON = 'Isolation is tested per engagement; the enterprise does not hold engagement test suites.'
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

  test('its one user reviews it without admin mode: accepts one artifact and rejects the other', async ({ page }) => {
    await page.goto('/changes')
    await page.getByRole('button', { name: /Changes/ }).click()
    await expect(page.getByTestId('reviews-waiting')).toHaveText('1 open')
    await shoot(page, '05-changes-menu-reviews')
    await page.getByRole('menuitem', { name: /Reviews/ }).click()

    const row = page.getByTestId('review-row')
    await expect(row).toContainText('ENG-ARCH-REPO')
    await row.getByRole('link', { name: 'Review →' }).click()
    await expect(page.getByTestId('review-detail')).toBeVisible()

    await page.getByTestId('review-change').filter({ hasText: ACCEPTED.name }).getByRole('checkbox').click()
    await page.getByTestId('review-accept').click()
    const accept = page.getByRole('dialog')
    await expect(accept).toContainText('the repository verifies', { timeout: 60_000 })
    await shoot(page, '06-accept-dialog')
    await accept.getByRole('button', { name: /^Accept \d+ changes?$/ }).click()
    await expect(page.getByTestId('review-status')).toContainText('accepted into main', { timeout: 60_000 })

    await page.getByTestId('review-reject').click()
    const reject = page.getByRole('dialog')
    await expect(reject).toContainText(REJECTED.name)
    await page.getByTestId('reject-reason').fill(REASON)
    await reject.getByRole('button', { name: /^Reject \d+ changes?$/ }).click()
    await expect(page.getByText('Every change in this set has been decided.')).toBeVisible({ timeout: 60_000 })
    await expect(page.getByTestId('review-history')).toContainText(REASON)
    await shoot(page, '07-review-decided')
  })

  test('the engagement is shown the rejection and takes the rejected artifact back', async ({ page }) => {
    await page.goto('/changes')
    const notice = page.getByTestId('change-notice')
    await expect(notice).toContainText(REASON, { timeout: 90_000 })
    await expect(notice).toContainText(REJECTED.name)
    await shoot(page, '08-rejection-notice')

    await notice.getByTestId('take-back-ask').click()
    await expect(notice.getByTestId(`taken-back-${REJECTED.id}`)).toBeVisible({ timeout: 60_000 })
    await shoot(page, '09-take-back-plan')
    await notice.getByTestId('take-back-confirm').click()
    await expect(notice.getByText('Taken back into this engagement:')).toBeVisible({ timeout: 60_000 })
    await shoot(page, '10-taken-back')
    // The review is closed by the rejection: the take-back returns the enterprise checkout to main itself, without
    // waiting for the next poll, and nothing is left on the working branch.
    await expect(page.getByTestId('enterprise-branch-panel')).toHaveCount(0, { timeout: 15_000 })

    await page.goto(`/entities/${encodeURIComponent(REJECTED.id)}`)
    await expect(page.getByRole('heading', { name: REJECTED.name })).toBeVisible()
    await page.goto(`/entities/${encodeURIComponent(ACCEPTED.id)}`)
    await expect(page.getByRole('heading', { name: ACCEPTED.name })).toBeVisible()
    await shoot(page, '11-accepted-artifact')
  })
})
