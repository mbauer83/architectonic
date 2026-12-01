import { chooseInAccountMenu, expect, shot, signedIn, test } from './deployment'

const detached = { engagement: 'ENG-DETACHED', since: 1700000000 }
const group = {
  id: 'detached-group', name: 'Detached Architects', scope: 'engagement', engagement: detached.engagement,
  members: [{ account_id: 'detached-account', expires_at: null }], holds_roles_on: [], deactivated: detached,
}
const account = {
  id: 'detached-account', login: 'detached@example.test', display_name: 'Detached Reader',
  email: 'detached@example.test', origin: 'local', provider: null, address_conflict: null,
  state: 'active', system_administrator: false, created_at: 1700000000, disabled_at: null, expires_at: null,
}
const assignments = [
  {
    id: 'detached-direct', subject_kind: 'account', subject_id: account.id, role: 'reader',
    engagement: detached.engagement, space: null, expires_at: null, deactivated: detached,
  },
  {
    id: 'detached-through-group', subject_kind: 'group', subject_id: group.id, role: 'writer',
    engagement: detached.engagement, space: null, expires_at: null, deactivated: detached,
  },
]
const collection = (items: readonly unknown[]) => ({ items, next_cursor: null, total: items.length })

test('a detached engagement’s groups and assignments are visibly deactivated', async ({ page }) => {
  await signedIn(page)
  await page.route(/\/admin\/api\/access\/groups(?:\?|$)/, (route) =>
    route.fulfill({ json: collection([group]) }))
  await page.route(/\/admin\/api\/access\/assignments(?:\?|$)/, (route) =>
    route.fulfill({ json: collection(assignments) }))
  await page.route(/\/admin\/api\/access\/accounts(?:\?|$)/, (route) =>
    route.fulfill({ json: collection([account]) }))
  await page.route(`**/admin/api/access/accounts/${account.id}/grants`, (route) => route.fulfill({
    json: { system_administrator: false, direct: [], through_groups: [], groups: [group.id], tokens: [] },
  }))

  await chooseInAccountMenu(page, /^Administration/)
  const nav = page.getByTestId('administration-nav')
  const marker = 'Deactivated'
  const details = 'Engagement ENG-DETACHED was detached on 2023-11-14 22:13 UTC.'
  await nav.getByRole('link', { name: 'Groups', exact: true }).click()
  const groupRow = page.getByRole('row', { name: /Detached Architects/ })
  await expect(groupRow.getByText(marker, { exact: true })).toHaveAttribute('title', details)
  await groupRow.click()
  await expect(page.getByTestId('group-detail').getByText(marker, { exact: true })).toHaveAttribute('title', details)
  await shot(page, 'part-b-deactivated-group')

  await nav.getByRole('link', { name: 'Roles', exact: true }).click()
  const matrix = page.getByTestId('role-matrix')
  await expect(matrix.getByRole('columnheader', { name: /ENG-DETACHED/ })).toBeVisible()
  const groupRole = matrix.getByRole('row', { name: /Detached Architects/ }).getByRole('button', {
    name: 'Writer Deactivated',
  })
  await expect(groupRole.getByText(marker, { exact: true })).toHaveAttribute('title', details)
  await groupRole.click()
  const cell = page.getByTestId('role-cell')
  await expect(cell.getByText(marker, { exact: true })).toHaveAttribute('title', details)
  await expect(cell.getByRole('button', { name: /Remove|Add role/ })).toHaveCount(0)
  await shot(page, 'part-b-deactivated-role')

  await nav.getByRole('link', { name: 'Accounts', exact: true }).click()
  await page.getByRole('row', { name: /Detached Reader/ }).click()
  const panel = page.getByTestId('account-panel')
  const roles = panel.locator('p').filter({ hasText: /(?:Reader|Writer) on ENG-DETACHED/ })
  await expect(roles.getByText(marker, { exact: true })).toHaveCount(2)
  await expect(roles.getByRole('button', { name: 'Remove' })).toHaveCount(0)
  await shot(page, 'part-b-deactivated-account-grants')
})
