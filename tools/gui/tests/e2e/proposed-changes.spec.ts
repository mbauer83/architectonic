import { test, expect } from './coverage-fixture'

/**
 * The proposed-changes surface, driven in a browser.
 *
 * Editing an artifact this repository does not own records a local change, which goes upstream
 * when it is submitted. What
 * this covers is everything a person does with one: see what they are holding, read what a stale
 * change would make the artifact say, bring it onto the current version, and take it back.
 *
 * The API is intercepted rather than driven, because the browser suite runs against the developer's
 * own repository and a spec that recorded a real change would write into it. The write path itself
 * is covered where it can be: the REST and MCP write walks drive it against a fixture backend, with
 * a real worktree and the real verifier. What only a browser can answer is what the page does with
 * the answer — which is what these assert.
 */

const CHANGE = {
  artifact_id: 'PCH@1780000900.SpecAaa.change-to-a-promoted-requirement',
  target_id: 'REQ@1712870400.SpecBbb.a-promoted-requirement',
  target_name: 'A promoted requirement',
  kind: 'entity' as const,
  changed_fields: ['summary'],
  state: 'draft' as const,
  condition: 'current' as const,
  divergence: [{ field: 'summary', proposed: 'My wording.', current: 'The enterprise wording.', moved_upstream: false }],
  rejection: null,
}

const serve = async (page: import('@playwright/test').Page, changes: unknown[]) => {
  await page.route('**/api/changes?*', async (route) => {
    if (route.request().method() !== 'GET') return route.fallback()
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ items: changes, next_cursor: null, total: changes.length }),
    })
  })
}

test.describe('what an author is holding', () => {
  test('says so plainly when nothing is proposed', async ({ page }) => {
    await serve(page, [])
    await page.goto('/changes')

    await expect(page.getByText(/Nothing changed yet/i)).toBeVisible()
  })

  test('names the artifact, not the change record', async ({ page }) => {
    await serve(page, [CHANGE])
    await page.goto('/changes')

    await expect(page.getByRole('link', { name: 'A promoted requirement' })).toBeVisible()
    await expect(page.getByText(CHANGE.artifact_id)).toHaveCount(0)
  })

  test('links the promoted artifact, never the internal reference', async ({ page }) => {
    await serve(page, [CHANGE])
    await page.goto('/changes')

    const href = await page.getByRole('link', { name: 'A promoted requirement' }).getAttribute('href')
    expect(href).toContain('REQ%40')
    expect(href).not.toContain('GAR%40')
  })

  test('says which fields it changes and whether anyone has been asked', async ({ page }) => {
    await serve(page, [CHANGE])
    await page.goto('/changes')

    await expect(page.getByText('summary', { exact: true }).first()).toBeVisible()
    await expect(page.getByText(/Not sent for review yet/i)).toBeVisible()
  })

  test('shows both values, so a reader sees what the change would make it say', async ({ page }) => {
    await serve(page, [CHANGE])
    await page.goto('/changes')

    await expect(page.getByText('The enterprise wording.')).toBeVisible()
    await expect(page.getByText('My wording.')).toBeVisible()
  })
})

test.describe('a change whose artifact has moved', () => {
  const stale = { ...CHANGE, condition: 'stale' as const }

  test('says the artifact moved, in words rather than by colour', async ({ page }) => {
    await serve(page, [stale])
    await page.goto('/changes')

    await expect(page.getByText(/has moved since this was written/i)).toBeVisible()
  })

  test('offers to bring it onto the current version', async ({ page }) => {
    await serve(page, [stale])
    await page.goto('/changes')

    await expect(page.getByRole('button', { name: /Bring onto the current version/i })).toBeVisible()
  })

  test('does not offer that on a change that already sits on it', async ({ page }) => {
    await serve(page, [CHANGE])
    await page.goto('/changes')

    await expect(page.getByRole('button', { name: /Bring onto the current version/i })).toHaveCount(0)
  })

  test('reports what the rebase concluded beside the row', async ({ page }) => {
    await serve(page, [stale])
    await page.route('**/api/changes/*/rebase', async (route) =>
      route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          changes: [{
            artifact_id: stale.artifact_id, target_id: stale.target_id,
            outcome: 'conflicting', reason: 'E031: the display section is missing', restamped: false,
          }],
          // A conflicting rebase publishes nothing, so there is no replacement branch to name.
          republished_branch: null,
          summary: '0 clean, 0 already upstream, 1 conflicting; 0 restamped',
        }),
      }))
    await page.goto('/changes')

    await page.getByRole('button', { name: /Bring onto the current version/i }).click()

    await expect(page.getByText(/E031: the display section is missing/)).toBeVisible()
    await expect(page.getByText(/nothing was written/i)).toBeVisible()
  })
})

test.describe('putting changes in front of a reviewer', () => {
  test('offers to submit what is still a draft, and says how many', async ({ page }) => {
    await serve(page, [CHANGE, { ...CHANGE, artifact_id: 'PCH@2.SpecCcc.second', target_name: 'Another' }])
    await page.goto('/changes')

    await expect(page.getByRole('button', { name: /Submit 2 changes for review/i })).toBeVisible()
  })

  test('offers nothing where everything is already under review', async ({ page }) => {
    await serve(page, [{ ...CHANGE, state: 'submitted' }])
    await page.goto('/changes')

    await expect(page.getByRole('button', { name: /Submit .* for review/i })).toHaveCount(0)
  })

  test('reports the branch a reviewer will read', async ({ page }) => {
    await serve(page, [CHANGE])
    await page.route('**/api/changes/submit', async (route) =>
      route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          branch: 'arch/work-20260910-010203', commit: 'abc1234',
          submitted: [CHANGE.artifact_id], pushed_now: true,
          summary: "1 change submitted on 'arch/work-20260910-010203'.",
        }),
      }))
    await page.goto('/changes')

    await page.getByRole('button', { name: /Submit 1 change for review/i }).click()

    await expect(page.getByText(/arch\/work-20260910-010203/)).toBeVisible()
  })

  test('shows the refusal rather than pretending it went', async ({ page }) => {
    await serve(page, [CHANGE])
    await page.route('**/api/changes/submit', async (route) =>
      route.fulfill({
        status: 409,
        contentType: 'application/json',
        body: JSON.stringify({
          detail: {
            code: 'conflict',
            message: "'REQ@1.b' already says what 'PCH@1.a' asks for.",
            details: null, request_id: 'r1',
          },
        }),
      }))
    await page.goto('/changes')

    await page.getByRole('button', { name: /Submit 1 change for review/i }).click()

    await expect(page.getByRole('alert')).toBeVisible()
  })
})

test.describe('taking a change back', () => {
  test('discards the one that was asked for, and stops listing it', async ({ page }) => {
    let discarded: string | null = null
    await page.route('**/api/changes/*', async (route) => {
      if (route.request().method() !== 'DELETE') return route.fallback()
      discarded = route.request().url()
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ artifact_id: CHANGE.artifact_id, discarded: true, state: 'abandoned' }),
      })
    })
    let served = [CHANGE] as unknown[]
    await page.route('**/api/changes?*', async (route) => {
      if (route.request().method() !== 'GET') return route.fallback()
      const body = JSON.stringify({ items: served, next_cursor: null, total: served.length })
      served = []
      await route.fulfill({ status: 200, contentType: 'application/json', body })
    })
    await page.goto('/changes')

    await page.getByRole('button', { name: 'Discard' }).click()

    await expect(page.getByText(/Nothing changed yet/i)).toBeVisible()
    expect(discarded).toContain('PCH%40')
  })
})

test.describe('a rejected promotion', () => {
  const NOTICE = {
    notice_id: '20261208T112044Z-8c21', shown: true, take_back_left: true, review_id: '20261208-091402',
    decided_by: 'r.hahn',
    decided_at: '2026-12-08T11:20:44.000Z', reason: 'The ledger is being remodelled.',
    expires_at: '2027-03-08T11:20:44Z',
    changes: [
      { kind: 'entity', artifact_id: 'REQ@1.a.settle-in-a-day', name: 'Settle in a day', rejected_as: 'promotion' },
    ],
  }
  const OUTCOME = {
    notice_id: NOTICE.notice_id, dry_run: true, executed: false, skipped: [], verification_errors: [],
    notice_dismissed: true,
    taken_back: [{
      artifact_id: 'REQ@1.a.settle-in-a-day', kind: 'entity', name: 'Settle in a day',
      reference_id: 'GAR@2.b.settle-in-a-day', restored_to: 'model/motivation/requirement/REQ@1.a.settle-in-a-day.md',
      origin: 'recorded', relations_restored: ['REQ@1.a---REQ@3.c@@archimate-influence'], stand_ins_removed: [],
      not_restored: [], removed_from_enterprise_checkout: true,
    }],
  }

  test('is taken back from its notice: shown first, written on confirmation', async ({ page }) => {
    await serve(page, [])
    await page.route('**/api/change-notices?*', (route) => route.fulfill({
      status: 200, contentType: 'application/json',
      body: JSON.stringify({ items: [NOTICE], next_cursor: null, total: 1 }),
    }))
    const asked: boolean[] = []
    await page.route('**/api/change-notices/*/take-back', async (route) => {
      const dryRun = (route.request().postDataJSON() as { dry_run: boolean }).dry_run
      asked.push(dryRun)
      await route.fulfill({
        status: 200, contentType: 'application/json',
        body: JSON.stringify(dryRun ? OUTCOME : { ...OUTCOME, dry_run: false, executed: true }),
      })
    })
    await page.goto('/changes')

    await page.getByRole('button', { name: 'Take back into this engagement' }).click()

    const offer = page.getByTestId('notice-take-back')
    await expect(offer).toContainText('Taking back would restore:')
    await expect(offer).toContainText('model/motivation/requirement/REQ@1.a.settle-in-a-day.md')
    await expect(offer).toContainText('Nothing else is left on this notice: taking back dismisses it.')
    expect(asked).toEqual([true])

    await page.getByTestId('take-back-confirm').click()

    await expect(offer).toContainText('Taken back into this engagement:')
    expect(asked).toEqual([true, false])
    // The notice went with the act: it says so, and offers neither a dismissal nor a date it would go on.
    const notice = page.getByTestId('change-notice')
    await expect(notice).toContainText('Nothing else is left on this notice, so it is dismissed.')
    await expect(notice.getByRole('button', { name: 'Dismiss' })).toHaveCount(0)
    await expect(notice).not.toContainText('This notice goes on')
    await page.screenshot({ path: 'test-results/notice-dismissed-by-take-back.png' })
  })
})

test.describe('the page is reachable the way a person finds it', () => {
  test('the Changes menu opens it, with nothing to save and nothing to submit', async ({ page }) => {
    await serve(page, [])
    // The state that matters: the reducer offers no verb at all. It is fail-closed on an
    // unreadable status, and the same emptiness arrives whenever the lifecycle offers nothing —
    // which is how a repository sits while a submission waits on review. The control used to
    // disable itself there, taking the page with it.
    await page.route('**/api/sync/status', (route) => route.fulfill({ status: 503, body: '{}' }))
    await page.goto('/entities')

    const changes = page.getByRole('button', { name: /^Changes/ })
    await expect(changes).toBeEnabled()
    await changes.click()
    await page.getByRole('menuitem', { name: 'Proposed changes' }).click()

    await expect(page).toHaveURL(/\/changes$/)

    // The page is not on the artifact axis the primary navigation carries, and a second control
    // called "Changes" on the left is what made the two indistinguishable at the moment of
    // clicking when this page did live there.
    const nav = page.locator('nav[aria-label="Primary"]')
    await expect(nav.getByRole('link', { name: /change/i })).toHaveCount(0)
  })
})
