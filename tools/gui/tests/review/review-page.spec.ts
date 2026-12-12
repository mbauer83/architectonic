/**
 * The Review page, driven as a maintainer does: open the review from the Changes menu, choose an entity alone and
 * be refused for leaving the relation it owns behind, leave both, choose a relation and see the requirement it
 * needs included, accept that consistent part after the dry run, then reject the rest with
 * a reason. The review then reads as decided.
 */
import { expect, test as base } from '@playwright/test'

const stated = (name: string): string => {
  const value = process.env[name]
  if (!value) throw new Error(`${name} is not set: this spec runs under playwright.review.config.ts`)
  return value
}

const test = base.extend({
  // eslint-disable-next-line no-empty-pattern -- Playwright's fixture signature
  baseURL: async ({}, use) => { await use(stated('E2E_REVIEW_ORIGIN')) },
})

const SHOTS = process.env.E2E_REVIEW_SHOTS

test('a maintainer accepts a consistent part of a review and rejects the rest', async ({ page }) => {
  const gateway = stated('E2E_REVIEW_GATEWAY')
  const ledger = stated('E2E_REVIEW_LEDGER')
  await page.goto('/')
  await expect(page.getByTestId('changes-waiting')).toContainText('1')
  await page.getByRole('button', { name: /Changes/ }).click()
  await expect(page.getByTestId('reviews-waiting')).toHaveText('1 open')
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/changes-menu-waiting.png` })
  await page.getByRole('menuitem', { name: 'Reviews' }).click()

  const row = page.getByTestId('review-row')
  await expect(row).toContainText('ENG-PAYMENTS')
  await expect(row).toContainText('submitted by m.keller')
  await expect(row).toContainText('4 open')
  await row.getByRole('link', { name: 'Review →' }).click()

  // An added requirement is shown by the fields it fills, not by every field it could have.
  await expect(page.getByTestId('review-detail')).toContainText('Proposed by an engagement for review.')
  await expect(page.getByTestId('review-detail')).not.toContainText('not shown here')

  // An entity is accepted with the relation it owns: chosen alone, the dry run refuses naming the relation, from
  // the typed refusal, and offers the three ways on. Leaving both for the rejection clears the owner.
  const owner = page.getByTestId('review-change').filter({ hasText: gateway }).filter({ hasNotText: '→' })
  await owner.getByRole('checkbox').click()
  await page.getByTestId('review-accept').click()
  const refused = page.getByRole('dialog')
  await expect(refused.getByRole('alert')).toContainText('Accepting an entity takes the relations it owns')
  await expect(refused.getByRole('alert')).toContainText(`owned by ${gateway}, which is chosen`)
  const ways = refused.getByTestId('accept-relation-split')
  await expect(ways.getByRole('button', { name: 'Accept the relations too' })).toBeVisible()
  await expect(ways.getByRole('button', { name: 'Drop the relations' })).toBeVisible()
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/review-accept-relation-split.png`, fullPage: true })
  await ways.getByRole('button', { name: 'Leave both for the rejection' }).click()
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(owner.getByRole('checkbox')).not.toBeChecked()

  const relation = page.getByTestId('review-change').filter({ hasText: `${gateway} → ${ledger}` })
  await relation.getByRole('checkbox').click()
  const included = page.getByTestId('review-change').filter({ hasText: 'included: needed by' })
  await expect(included).toHaveCount(2)
  await expect(page.getByTestId('review-select-all')).not.toBeChecked()
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/review-page-selected.png`, fullPage: true })

  await page.getByTestId('review-accept').click()
  const accept = page.getByRole('dialog')
  await expect(accept).toContainText('Included because something you chose needs them')
  await expect(accept).toContainText('the repository verifies')
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/review-accept-dialog.png`, fullPage: true })
  await accept.getByRole('button', { name: 'Accept 3 changes' }).click()
  await expect(page.getByTestId('review-status')).toContainText('3 changes accepted into main')

  await page.getByTestId('review-reject').click()
  const reject = page.getByRole('dialog')
  await expect(reject).toContainText(stated('E2E_REVIEW_VAULT'))
  await expect(reject.getByRole('button', { name: 'Reject 1 change' })).toBeDisabled()
  await page.getByTestId('reject-reason').fill('The vault is modelled in another engagement.')
  await reject.getByRole('button', { name: 'Reject 1 change' }).click()
  await expect(page.getByText('Every change in this set has been decided.')).toBeVisible()
  const decided = async (): Promise<void> => {
    await expect(page.getByTestId('review-counts')).toHaveText('0 open · 3 accepted · 1 rejected')
    await expect(page.getByTestId('review-history').getByRole('listitem')).toHaveCount(2)
    await expect(page.getByTestId('review-history')).toContainText('The vault is modelled in another engagement.')
  }
  await decided()
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/review-decided.png`, fullPage: true })

  // The branch went with the last decision; the review is still read by its id, from its decisions.
  await expect(page.getByTestId('changes-waiting')).toHaveCount(0)
  await page.reload()
  await decided()
  await expect(page.getByTestId('review-reject')).toHaveCount(0)
})
