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

test('checking an upgrade awaiting merge keeps the banner until the engagement reopens', async ({ page }) => {
  await signedIn(page)
  const name = 'ENG-WAITING'
  const branch = 'arch-upgrade/format-3'
  const commit = 'abcdef0123456789'
  const requests: string[] = []
  let reopened = false
  await page.route(/\/admin\/api\/engagements(?:\?|$)/, (route) => route.fulfill({
    json: {
      items: [{
        name, address: `/e/${name}/`, origin: 'attached', source: 'git (release)', read_only: !reopened,
        pending_upgrade: false, awaiting_merge: reopened ? null : { branch, commit, since: 1700000000 },
        format_contract: '3', spaces: [], administrators: [], attached_at: 1700000000, attached_by: null,
      }],
      next_cursor: null, total: 1,
    },
  }))
  await page.route(`**/admin/api/engagements/${name}/upgrade`, async (route) => {
    const request = route.request()
    requests.push(request.method())
    if (request.method() === 'GET') {
      await route.fulfill({
        json: { name, from_format: '3', to_format: '3', digest: `review-${requests.length}`, steps: [] },
      })
      return
    }
    expect(request.postDataJSON()).toEqual({ decision: 'accept', expected_digest: `review-${requests.length - 1}` })
    reopened = requests.length === 4
    await route.fulfill({
      json: {
        decision: 'accept', read_only: !reopened, published: reopened ? 'nothing' : 'branch',
        branch: reopened ? null : branch,
      },
    })
  })

  await section(page, 'Engagements')
  const row = page.getByTestId('engagements').getByRole('listitem').filter({ hasText: name })
  const rowBanner = row.getByTestId('awaiting-merge')
  await expect(rowBanner).toContainText(
    'Read-only: its upgrade waits on branch arch-upgrade/format-3 upstream; showing commit abcdef0 since 14 Nov 2023.',
  )
  await row.getByRole('button', { name, exact: true }).click()
  const detail = page.getByTestId('engagement-detail')
  const detailBanner = detail.getByTestId('awaiting-merge')
  await expect(detailBanner.getByText('abcdef0', { exact: true })).toHaveAttribute('title', commit)
  await shot(page, 'part-b-awaiting-merge')

  await detailBanner.getByRole('button', { name: 'Check again' }).click()
  await expect.poll(() => requests).toEqual(['GET', 'POST'])
  await expect(detailBanner.getByRole('button', { name: 'Check again' })).toBeEnabled()
  await expect(rowBanner).toBeVisible()

  await rowBanner.getByRole('button', { name: 'Check again' }).click()
  await expect(rowBanner).toHaveCount(0)
  await expect(detailBanner).toHaveCount(0)
  await expect(row.getByRole('button', { name: 'Detach…' })).toBeEnabled()
  await expect(detail.getByRole('link')).toHaveAttribute('href', `/e/${name}/`)
  expect(requests).toEqual(['GET', 'POST', 'GET', 'POST'])
  await shot(page, 'part-b-upgrade-open')
})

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

test('a space is made and filled; the same content group in a second space is refused, naming the first (4.1)', async ({ page }) => {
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

  await expect(page.getByTestId('space-refused')).toContainText('is already in the space storefront')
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
