/**
 * The owner's walk through promotion, review and take-back (0.14.0 walk 3), on one ordinary deployment: promote
 * "Activity Diagram" and "Diagram" with what they own, save and submit, accept "Diagram" and its relations, reject
 * "Activity Diagram" and its relation to "Diagram" with a reason, take the rejected one back, then promote it again
 * with its relation, which now names the enterprise's "Diagram" through the engagement's reference.
 *
 * It holds what that walk found: a long act shows that it is working; the accept dialog's choices are the
 * application's buttons; the take-back counts the relation it restored; and once taken back, the notice offers
 * nothing, even after the artifact is promoted again.
 *
 * Runs after `promotion-to-review.spec.ts`, under `playwright.loop.config.ts`, against its own scratch deployment.
 */
import { expect, test as base, type Locator, type Page } from '@playwright/test'

const test = base.extend({
  // eslint-disable-next-line no-empty-pattern -- Playwright's fixture signature
  baseURL: async ({}, use) => {
    const origin = process.env.E2E_LOOP_ORIGIN
    if (!origin) throw new Error('E2E_LOOP_ORIGIN is not set: this spec runs under playwright.loop.config.ts')
    await use(origin)
  },
})

const ACTIVITY = { id: 'BOB@1795183439.X6MpCGL.activity-diagram', name: 'Activity Diagram' }
const DIAGRAM = { id: 'BOB@1777230085.eGCeZq.diagram', name: 'Diagram' }
const RENDERED = { name: 'Rendered Diagram Representation' }
const REASON = 'Activity diagrams stay with the engagement for now.'
const SHOTS = process.env.E2E_LOOP_SHOTS

const shoot = async (page: Page, name: string) => {
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/walk3-${name}.png`, fullPage: true })
}

/** A button of the application's own: the shared class, never the browser's native face. */
const expectStyled = async (button: Locator) => {
  await expect(button).toHaveClass(/\bbtn\b/)
  const padding = await button.evaluate((element) => getComputedStyle(element).paddingLeft)
  expect(Number.parseFloat(padding)).toBeGreaterThanOrEqual(6)
}

/**
 * Hold the answer to each request `url` matches that `held` picks until `release` is called, so a working state
 * that lasts a second is seen however fast the machine is. Nothing about the request is changed.
 */
const holdAnswers = async (page: Page, url: string, held: (body: Record<string, unknown>) => boolean) => {
  let release = (): void => undefined
  const released = new Promise<void>((resolve) => { release = resolve })
  const passed: Promise<void>[] = []
  await page.route(url, async (route) => {
    const holding = held((route.request().postDataJSON() ?? {}) as Record<string, unknown>)
    const going = (holding ? released : Promise.resolve()).then(() => route.continue())
    passed.push(going)
    await going
  })
  return async () => {
    release()
    await Promise.all(passed)
    await page.unroute(url)
  }
}

const promotionSet = async (page: Page, root: string) => {
  await page.goto(`/promote?entity_id=${encodeURIComponent(root)}`)
  await expect(page.getByRole('heading', { name: /Promotion set for/ })).toBeVisible({ timeout: 30_000 })
}

test.describe.serial('the owner walk: promote, decide in part, take back, promote again', () => {
  test('two entities and what they own are promoted, saved and submitted', async ({ page }) => {
    await promotionSet(page, ACTIVITY.id)
    const add = page.getByPlaceholder('Search entities, documents, or diagrams…')
    await add.fill(DIAGRAM.name)
    await page.locator('.dd-item').filter({ hasText: DIAGRAM.id }).click()
    const leaving = page.getByTestId('promotion-leaving-relations')
    await leaving.getByRole('button', { name: `+ Promote ${RENDERED.name} as well` }).click()
    const promote = page.getByRole('button', { name: /^Promote 3 artifacts/ })
    await expect(promote).toBeEnabled({ timeout: 30_000 })
    await shoot(page, '01-promotion-set')
    const promoted = await holdAnswers(page, '**/api/promote/execute', (body) => body.dry_run === false)
    await promote.click()
    await expect(page.getByRole('button', { name: 'Promoting…' })).toBeDisabled()
    await shoot(page, '01b-promoting')
    await promoted()
    await expect(page.getByRole('heading', { name: 'Promotion complete' })).toBeVisible({ timeout: 60_000 })

    await page.getByRole('link', { name: 'Save and submit for review' }).click()
    const panel = page.getByTestId('enterprise-branch-panel')
    await panel.getByRole('button', { name: 'Save enterprise changes' }).click()
    const dialog = page.getByRole('dialog')
    await dialog.getByLabel('Commit message').fill('Promote the diagram concepts')
    const saved = await holdAnswers(page, '**/api/sync/enterprise/save', () => true)
    await dialog.getByRole('button', { name: 'Save & Commit' }).click()
    await expect(dialog.getByRole('button', { name: 'Saving…' })).toBeDisabled()
    await shoot(page, '01c-saving')
    await saved()
    await expect(dialog).toContainText(/Committed [0-9a-f]{8}/, { timeout: 60_000 })
    await dialog.getByText('Close', { exact: true }).click()
    await panel.getByRole('button', { name: 'Submit for review' }).click()
    await dialog.getByRole('button', { name: 'Submit for Review' }).click()
    await expect(dialog).toContainText(/submitted/i, { timeout: 60_000 })
    await dialog.getByText('Close', { exact: true }).click()
    await expect(panel.getByTestId('enterprise-branch-state')).toHaveText('Awaiting review')
    await shoot(page, '02-submitted')
  })

  test('the review accepts "Diagram" with its relation and rejects "Activity Diagram"', async ({ page }) => {
    await page.goto('/reviews')
    await page.getByTestId('review-row').getByRole('link', { name: 'Review →' }).click()
    await expect(page.getByTestId('review-detail')).toBeVisible()

    await page.getByRole('checkbox', { name: `Select ${DIAGRAM.name}`, exact: true }).click()
    await page.getByTestId('review-accept').click()
    const accept = page.getByRole('dialog')
    const split = accept.getByTestId('accept-relation-split')
    await expect(split).toBeVisible({ timeout: 60_000 })
    await expect(accept.getByRole('alert')).toContainText('Accepting an entity takes the relations it owns')
    await expect(accept.getByRole('alert')).toContainText(`${DIAGRAM.name} → ${RENDERED.name}`)
    for (const name of ['Accept the relations too', 'Leave both for the rejection', 'Drop the relations']) {
      await expectStyled(split.getByRole('button', { name }))
    }
    await shoot(page, '03-accept-refused-with-choices')
    await split.getByRole('button', { name: 'Accept the relations too' }).click()
    await expect(accept).toContainText('the repository verifies', { timeout: 60_000 })
    await accept.getByRole('button', { name: /^Accept \d+ changes?$/ }).click()
    await expect(page.getByTestId('review-status')).toContainText('accepted into main', { timeout: 60_000 })

    await page.getByTestId('review-reject').click()
    const reject = page.getByRole('dialog')
    await expect(reject).toContainText(ACTIVITY.name)
    await page.getByTestId('reject-reason').fill(REASON)
    await reject.getByRole('button', { name: /^Reject \d+ changes?$/ }).click()
    await expect(page.getByText('Every change in this set has been decided.')).toBeVisible({ timeout: 60_000 })
    await shoot(page, '04-review-decided')
  })

  test('the rejected promotion is taken back, its relation counted, and the notice then offers nothing', async ({ page }) => {
    await page.goto('/changes')
    const notice = page.getByTestId('change-notice').filter({ hasText: REASON })
    await expect(notice).toBeVisible({ timeout: 90_000 })
    await expectStyled(notice.getByRole('button', { name: 'Dismiss' }))
    await expectStyled(notice.getByTestId('take-back-ask'))
    await shoot(page, '05-rejection-notice')

    await notice.getByTestId('take-back-ask').click()
    const taken = notice.getByTestId(`taken-back-${ACTIVITY.id}`)
    await expect(taken).toContainText('1 relation restored', { timeout: 60_000 })
    await expectStyled(notice.getByTestId('take-back-confirm'))
    await shoot(page, '06-take-back-plan')

    const takenBack = await holdAnswers(page, '**/api/change-notices/*/take-back', (body) => body.dry_run === false)
    const confirm = notice.getByTestId('take-back-confirm')
    await confirm.click()
    await expect(confirm).toBeDisabled()
    await expect(confirm).toHaveAccessibleName('Taking back…')
    await shoot(page, '07-take-back-working')
    await takenBack()
    await expect(notice.getByText('Taken back into this engagement:')).toBeVisible({ timeout: 60_000 })
    await shoot(page, '08-taken-back')

    // The rejection closed the review, so the take-back leaves the enterprise checkout on `main` itself rather
    // than removing the artifact from the rejected branch and leaving it dirty — "Manual recovery needed" —
    // until the next poll.
    const status = await (await page.request.get('/api/sync/status')).json() as {
      enterprise: { status: string, has_uncommitted_changes: boolean },
    }
    expect(status.enterprise).toMatchObject({ status: 'synced', has_uncommitted_changes: false })
    await expect(page.getByTestId('enterprise-branch-panel')).toHaveCount(0, { timeout: 15_000 })
    await page.goto('/changes')
    await expect(page.getByRole('heading', { name: 'Proposed changes' })).toBeVisible()
    await expect(page.getByTestId('enterprise-branch-panel')).toHaveCount(0)
    await shoot(page, '08b-branch-after-take-back')

    await page.reload()
    await expect(page.getByTestId('change-notice').filter({ hasText: REASON })).toHaveCount(0)
  })

  test('the broken-reference check offers its choices through the shared button', async ({ page }) => {
    // The walk leaves no reference broken, so the deployment's own answer gets one added, to show the choice
    // to remove it; nothing is removed.
    await page.route('**/api/connections/cleanup-broken-refs', async (route) => {
      const answer = await (await route.fetch()).json() as Record<string, unknown>
      await route.fulfill({ json: {
        ...answer,
        broken_grfs: ['GAR@1784369464.Moqja7'],
        actions: [{ action: 'delete_grf', path: 'model/GAR@1784369464.Moqja7.md', detail: 'Delete broken GRF GAR@1784369464.Moqja7', artifact_id: null }],
      } })
    })
    await page.goto('/changes')
    const cleanup = page.getByTestId('reference-cleanup')
    await expectStyled(cleanup.getByTestId('cleanup-ask'))
    await cleanup.getByTestId('cleanup-ask').click()
    await expect(cleanup.getByTestId('cleanup-confirm')).toHaveText('Remove 1 broken reference')
    await expectStyled(cleanup.getByTestId('cleanup-confirm'))
    await expectStyled(cleanup.getByRole('button', { name: 'Cancel' }))
    await shoot(page, '09-broken-references')
    await cleanup.getByRole('button', { name: 'Cancel' }).click()
    await expect(cleanup.getByTestId('cleanup-confirm')).toHaveCount(0)
    await page.unroute('**/api/connections/cleanup-broken-refs')
  })

  test('promoted again, its relation names the enterprise "Diagram", and the old notice stays quiet', async ({ page }) => {
    // The take-back left the enterprise checkout on `main`: nothing waits for the poll.
    const status = await (await page.request.get('/api/sync/status')).json() as { enterprise: { status: string } }
    expect(status.enterprise.status).toBe('synced')
    const plan = await page.request.post('/api/promote/plan', { data: { entity_ids: [ACTIVITY.id] } })
    const planned = await plan.json() as { entities_to_add: string[], connection_ids: string[] }
    expect(planned.entities_to_add).toEqual([ACTIVITY.id])
    expect(planned.connection_ids).toEqual([expect.stringMatching(/^BOB@1795183439\.X6MpCGL\.activity-diagram---GAR@/)])
    await promotionSet(page, ACTIVITY.id)
    const promote = page.getByRole('button', { name: /^Promote 1 artifact/ })
    await expect(promote).toBeEnabled({ timeout: 30_000 })
    await expect(page.getByTestId('promotion-leaving-relations')).toHaveCount(0)
    await shoot(page, '10-promoted-again-set')
    await promote.click()
    await expect(page.getByRole('heading', { name: 'Promotion complete' })).toBeVisible({ timeout: 60_000 })

    await page.goto('/changes')
    await expect(page.getByTestId('enterprise-branch-state')).toHaveText('Unsaved enterprise changes')
    await expect(page.getByTestId('notice-take-back')).toHaveCount(0)
    await expect(page.getByTestId('change-notice').filter({ hasText: REASON })).toHaveCount(0)
    await shoot(page, '11-promoted-again-changes')
  })
})
