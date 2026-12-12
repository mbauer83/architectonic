import { test, expect } from './coverage-fixture'

/**
 * Cleaning up broken references from the Proposed changes page, driven in a browser.
 *
 * The cleanup endpoint is intercepted: the browser suite runs against the developer's own repository, and a
 * real run would delete from it. The REST and MCP answers are held to one owner in the backend suite; what
 * only a browser answers is that the page asks before it writes and shows a refusal as it is said.
 */

const PLAN = {
  dry_run: true, executed: false, errors: [], enterprise_behind: 0,
  broken_grfs: ['GAR@1780000950.SpecGon.gone-upstream'],
  actions: [
    { action: 'remove_connection', path: 'model/a.outgoing.md', detail: 'Remove archimate-serving from APP@1.a to GAR@1780000950.SpecGon' },
    { action: 'delete_grf', path: 'model/motivation/global-artifact-reference/GAR@1780000950.SpecGon.gone-upstream.md', detail: 'Delete broken GRF GAR@1780000950.SpecGon.gone-upstream' },
  ],
  awaiting_take_back: [],
}

const intercept = async (page: import('@playwright/test').Page, answer: (dryRun: boolean) => { status: number; body: unknown }) => {
  const asked: boolean[] = []
  await page.route('**/api/connections/cleanup-broken-refs', async (route) => {
    const dryRun = (route.request().postDataJSON() as { dry_run: boolean }).dry_run
    asked.push(dryRun)
    const { status, body } = answer(dryRun)
    await route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(body) })
  })
  return asked
}

test('asks what would be removed before it removes anything', async ({ page }) => {
  const asked = await intercept(page, (dryRun) => ({ status: 200, body: dryRun ? PLAN : { ...PLAN, dry_run: false, executed: true } }))
  await page.goto('/changes')
  const cleanup = page.getByRole('region', { name: 'Broken references' })

  await cleanup.getByRole('button', { name: 'Check for broken references…' }).click()
  await expect(cleanup).toContainText('Cleaning up would remove 1 broken reference')
  await expect(cleanup).toContainText('Delete broken GRF GAR@1780000950.SpecGon.gone-upstream')
  expect(asked).toEqual([true])

  await cleanup.getByRole('button', { name: 'Remove 1 broken reference' }).click()
  await expect(cleanup).toContainText('Removed 1 broken reference')
  expect(asked).toEqual([true, false])
})

test('says why it is refused while the enterprise checkout is behind its remote', async ({ page }) => {
  const refusal = 'The enterprise checkout is 2 commits behind its remote, so a reference to what only the remote '
    + 'holds reads as broken here and would be deleted. Cleanup refuses: update the enterprise copy first.'
  await intercept(page, () => ({ status: 409, body: { detail: refusal } }))
  await page.goto('/changes')
  const cleanup = page.getByRole('region', { name: 'Broken references' })

  await cleanup.getByRole('button', { name: 'Check for broken references…' }).click()
  await expect(cleanup.getByRole('alert')).toContainText('update the enterprise copy first')
  await expect(cleanup.getByRole('button', { name: /^Remove/ })).toHaveCount(0)
})
