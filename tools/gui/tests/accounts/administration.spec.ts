/**
 * Administration (acceptance AH.1–AH.3, AG.1–AG.8; 5.3a, 5.4, 5.5): one entry from the account menu, its
 * own navigation by what the caller administers, accounts made with roles and an invitation, roles added
 * after a preview and removed with Undo, a removal reverted from Changes, a membership previewed with
 * what it widens, and the bulk bar.
 *
 * @verifies REQ@1796315253.x2Sg1yy
 */
import type { Page } from '@playwright/test'
import { accountControl, chooseInAccountMenu, expect, shot, signOut, signedIn, test } from './deployment'

const PASSWORD = 'eleven quiet herons by the mill'
const engagement = (): string => (process.env.E2E_ACCOUNTS_ENGAGEMENTS ?? '').split(',')[0] ?? ''

/** A request the page makes as its signed-in administrator, through the application's own `fetch`. */
const asThePage = (page: Page, method: string, path: string, body?: unknown) =>
  page.evaluate(async ({ method: verb, path: asked, body: sent }) => {
    const response = await fetch(asked, {
      method: verb, headers: { 'Content-Type': 'application/json' },
      body: sent === undefined ? undefined : JSON.stringify(sent),
    })
    return { status: response.status, body: await response.text() }
  }, { method, path, body })

const openAdministration = async (page: Page, section?: string): Promise<void> => {
  await chooseInAccountMenu(page, /^Administration/)
  await expect(page.getByTestId('administration-nav')).toBeVisible()
  if (section) await page.getByTestId('administration-nav').getByRole('link', { name: section, exact: true }).click()
}

test('a provider address conflict shows the kept address, mail hold, and change history', async ({ page }) => {
  await signedIn(page)
  const account = {
    id: 'conflicted-account', login: 'lea@example.test', display_name: 'Lea Meyer', email: 'lea@example.test',
    origin: 'provider', provider: 'Company sign-in', state: 'active', system_administrator: false,
    created_at: 1700000000, disabled_at: null, expires_at: null,
    address_conflict: { kept: 'lea@example.test', provider: 'claimed@example.test', since: 1700000000 },
  }
  const collection = (items: readonly unknown[]) => ({ items, next_cursor: null, total: items.length })
  await page.route(/\/admin\/api\/access\/accounts(?:\?|$)/, (route) =>
    route.fulfill({ json: collection([account]) }))
  await page.route(/\/admin\/api\/access\/account-names(?:\?|$)/, (route) =>
    route.fulfill({ json: collection([{ id: account.id, login: account.login, display_name: account.display_name }]) }))
  await page.route(`**/admin/api/access/accounts/${account.id}/grants`, (route) => route.fulfill({
    json: { system_administrator: false, direct: [], through_groups: [], groups: [], tokens: [] },
  }))
  await page.route(/\/admin\/api\/access\/changes(?:\?|$)/, (route) => route.fulfill({
    json: collection(['address-conflict-cleared', 'address-conflict-opened'].map((kind, index) => ({
      id: kind, kind, at: 1700000001 - index, by: account.id, subject: { account: account.id },
      batch: null, engagement: null, space: null, expires_at: null,
    }))),
  }))

  await openAdministration(page, 'Accounts')
  const row = page.getByRole('row', { name: /Lea Meyer/ })
  const tooltip = 'Kept address: lea@example.test. Provider address: claimed@example.test. Since 2023-11-14 22:13 UTC.'
  const marker = 'provider address conflict'
  const mail = 'Mail to this account is held until the conflict clears.'
  await expect(row.getByText(marker, { exact: true })).toHaveAttribute('title', tooltip)
  await expect(row.getByText(mail)).toBeVisible()
  await row.click()
  const panel = page.getByTestId('account-panel')
  await expect(panel.getByText(marker, { exact: true })).toHaveAttribute('title', tooltip)
  await expect(panel.getByText(mail)).toBeVisible()
  await shot(page, 'part-b-provider-address-conflict')

  await page.getByTestId('administration-nav').getByRole('link', { name: 'Changes', exact: true }).click()
  const changes = page.getByTestId('changes')
  await expect(changes).toContainText('Lea Meyer signed in with a conflicting provider address.')
  await expect(changes).toContainText('Lea Meyer signed in and the provider address conflict cleared.')
  await shot(page, 'part-b-address-conflict-history')
})

test.describe.serial('administration', () => {
  test('a system administrator reaches Administration from the account menu, and the overview leads', async ({ page }) => {
    await signedIn(page)
    await openAdministration(page)

    const nav = page.getByTestId('administration-nav')
    for (const section of ['Overview', 'Accounts', 'Groups', 'Changes']) await expect(nav.getByRole('link', { name: section, exact: true })).toBeVisible()
    await expect(page.getByTestId('needs-attention')).toBeVisible()
    await expect(page.getByTestId('this-deployment')).toContainText('Not encrypted (HTTP).')
    await expect(page.getByRole('navigation', { name: 'Primary' })).toHaveCount(0)
    await shot(page, '02-h-sysadmin')
  })

  test('a new account is made with a role in one previewed batch, and its invitation is shown once', async ({ page }) => {
    await signedIn(page)
    await openAdministration(page, 'Accounts')

    await page.getByRole('button', { name: 'New account' }).click()
    const form = page.getByTestId('new-account')
    await form.getByLabel('Name').fill('Tom Becker')
    await form.getByLabel('E-mail').fill('tom@example.org')
    await form.getByRole('button', { name: '+ another role' }).click()
    // The fixture's deployment gives no first password: the invitation is the only way in.
    await expect(page.getByTestId('first-password')).toHaveCount(0)
    await shot(page, '03-a-new')
    await page.getByRole('dialog').getByRole('button', { name: 'Preview' }).click()
    await expect(page.getByTestId('change-preview')).toContainText('Tom Becker gains')
    await page.getByRole('dialog').getByRole('button', { name: 'Make account' }).click()

    await expect(page.getByTestId('invitation-link')).toContainText('/access/set-password#')
    await shot(page, '03-a-made')
    await page.getByRole('button', { name: 'Done' }).click()
    await page.getByLabel('Name or e-mail').fill('tom@')
    await page.getByText('Tom Becker').first().click()
    await expect(page.getByTestId('account-panel')).toContainText(`Reader on ${engagement()}`)
  })

  test('a role is added after a preview, removed at once, and Undo gives it back', async ({ page }) => {
    await signedIn(page)
    await openAdministration(page, 'Accounts')
    await page.getByLabel('Name or e-mail').fill('tom@')
    await page.getByText('Tom Becker').first().click()
    const panel = page.getByTestId('account-panel')

    await panel.getByRole('button', { name: '+ Add role' }).click()
    await page.getByRole('combobox', { name: 'Role' }).selectOption('writer')
    await page.getByRole('button', { name: 'Preview' }).click()
    await expect(page.getByTestId('change-preview')).toContainText('gains')
    await shot(page, '03-a-addrole')
    await page.getByRole('button', { name: 'Give roles' }).click()
    await expect(panel).toContainText(`Writer on ${engagement()}`)
    await shot(page, '03-a-detail')

    await panel.locator('p', { hasText: 'Writer on' }).getByRole('button', { name: 'Remove' }).click()
    await expect(panel).not.toContainText('Writer on')
    await page.getByRole('button', { name: 'Undo' }).click()
    await expect(panel).toContainText(`Writer on ${engagement()}`)

    await panel.getByRole('button', { name: 'Send password link' }).click()
    await expect(panel.getByTestId('password-link')).toContainText('/access/set-password#')
  })

  test('Changes lists the removal as a sentence, and Revert previews and makes the inverse (5.5)', async ({ page }) => {
    await signedIn(page)
    await openAdministration(page, 'Changes')

    const removal = page.getByTestId('changes').locator('li', { hasText: 'took Writer' }).first()
    await expect(removal).toContainText('from Tom Becker')
    await shot(page, '02-c-list')
    await removal.getByRole('button', { name: 'Revert…' }).click()
    await expect(page.getByTestId('change-preview')).toBeVisible()
    await shot(page, '02-c-revert')
    await page.getByRole('dialog').getByRole('button', { name: 'Revert' }).click()

    await expect(page.getByTestId('changes').locator('li').first()).toContainText('gave Tom Becker Writer')
  })

  test('adding a member to a group with a role previews the cell it widens (5.4)', async ({ page }) => {
    await signedIn(page)
    await openAdministration(page, 'Groups')
    await page.getByRole('button', { name: 'New group' }).click()
    await page.getByRole('dialog').getByLabel('Name').fill('Architects')
    await page.getByRole('button', { name: 'Make group' }).click()
    await expect(page.getByTestId('group-detail')).toContainText(`Belongs to ${engagement()}`)
    const groups = JSON.parse((await asThePage(page, 'GET', '/admin/api/access/groups')).body) as { items: { id: string, name: string }[] }
    const group = groups.items.find((candidate) => candidate.name === 'Architects')
    const given = await asThePage(page, 'POST', '/admin/api/access/changes', { changes: [
      { kind: 'assign_role', on: 'engagement', role: 'admin', subject_kind: 'group', subject_id: group?.id },
    ] })
    expect(given.status, given.body).toBe(200)
    // Somebody with no role yet, so that the membership widens what they may do.
    const lea = await asThePage(page, 'POST', '/admin/api/access/accounts', { login: 'lea@example.org', display_name: 'Lea Roth' })
    expect(lea.status, lea.body).toBe(201)
    await page.reload()
    await page.getByRole('row', { name: /Architects/ }).click()

    await page.getByTestId('group-detail').getByRole('button', { name: '+ Add members' }).click()
    await page.getByLabel('Find an account').fill('lea')
    await page.getByRole('checkbox', { name: /Lea Roth/ }).check()
    await page.getByRole('button', { name: 'Preview' }).click()

    await expect(page.getByTestId('change-preview')).toContainText('Lea Roth gains')
    await shot(page, '03-g-add')
    await page.getByRole('dialog').getByRole('button', { name: 'Add' }).click()
    await expect(page.getByTestId('group-detail')).toContainText('Members · 1')
  })

  test('the bulk bar disables the accounts chosen after a preview, and enables them again', async ({ page }) => {
    await signedIn(page)
    await openAdministration(page, 'Accounts')
    await page.getByLabel('Name or e-mail').fill('tom@')
    await page.getByRole('checkbox', { name: 'Choose Tom Becker' }).check()

    await page.getByTestId('bulk-bar').getByRole('button', { name: 'Disable' }).click()
    await expect(page.getByTestId('change-preview')).toBeVisible()
    await shot(page, '03-b-disable')
    await page.getByRole('dialog').getByRole('button', { name: 'Disable' }).click()
    await expect(page.getByRole('row', { name: /Tom Becker/ })).toContainText('disabled')

    await page.getByRole('checkbox', { name: 'Choose Tom Becker' }).check()
    await page.getByTestId('bulk-bar').getByRole('button', { name: 'Enable' }).click()
    await page.getByRole('dialog').getByRole('button', { name: 'Enable' }).click()
    await expect(page.getByRole('row', { name: /Tom Becker/ })).toContainText('active')
  })

  test('an engagement admin sees only the sections they administer (AH.1, 5.3a)', async ({ page }) => {
    await signedIn(page)
    const made = await asThePage(page, 'POST', '/admin/api/access/accounts', { login: 'eva@example.org', display_name: 'Eva Admin' })
    expect(made.status, made.body).toBe(201)
    const eva = JSON.parse(made.body) as { id: string }
    await asThePage(page, 'POST', '/admin/api/access/changes', { changes: [
      { kind: 'assign_role', on: 'engagement', role: 'admin', subject_kind: 'account', subject_id: eva.id },
    ] })
    const link = JSON.parse((await asThePage(page, 'POST', `/admin/api/access/accounts/${eva.id}/password-links`, {})).body) as { link: string }
    await signOut(page)
    await page.goto(link.link)
    await page.getByLabel('New password').fill(PASSWORD)
    await page.getByLabel('The same again').fill(PASSWORD)
    await page.getByRole('button', { name: 'Set password' }).click()
    await page.getByRole('link', { name: 'Sign in' }).click()
    await page.getByLabel('E-mail').fill('eva@example.org')
    await page.getByLabel('Password').fill(PASSWORD)
    await page.getByRole('button', { name: 'Sign in' }).click()
    await expect(accountControl(page)).toBeVisible()

    await openAdministration(page)
    const nav = page.getByTestId('administration-nav')
    await expect(nav.getByRole('link', { name: 'Groups', exact: true })).toBeVisible()
    await expect(nav.getByRole('link', { name: 'Changes', exact: true })).toBeVisible()
    await expect(nav.getByRole('link', { name: 'Accounts', exact: true })).toHaveCount(0)
    await expect(nav.getByRole('link', { name: 'Assurance store', exact: true })).toHaveCount(0)
    await expect(nav.getByRole('link', { name: 'Roles', exact: true })).toBeVisible()
    await shot(page, '02-h-eadmin')
    await page.goto('/administration/accounts')
    await expect(page).toHaveURL(/\/administration$/)
    await page.goto('/administration/assurance-store')
    await expect(page).toHaveURL(/\/administration$/)
    await expect(page.getByTestId('assurance-transport')).toHaveCount(0)

    // 5.6: an engagement admin is offered only their engagement (and its spaces), never the deployment.
    await nav.getByRole('link', { name: 'Roles', exact: true }).click()
    await page.getByRole('button', { name: 'Give roles' }).click()
    await page.getByRole('dialog').getByLabel('Find a person or group').fill('lea')
    await page.getByTestId('subject-picker').getByRole('radio', { name: /Lea Roth/ }).check()
    await page.getByRole('button', { name: 'Next' }).click()
    const offered = await page.getByRole('combobox', { name: 'Place' }).locator('option').allTextContents()
    expect(offered).toContain(`All of ${engagement()}`)
    expect(offered).not.toContain('Every engagement')
    await shot(page, '04-r-give')
  })

  test('change history names who disabled an account and who redeemed a password link', async ({ page }) => {
    await signedIn(page)
    const menuToggle = accountControl(page).getByRole('button')
    await menuToggle.click()
    const administrator = await page.getByRole('menu', { name: 'Your account' }).locator('strong').innerText()
    await menuToggle.click()
    await openAdministration(page, 'Changes')

    const history = page.getByTestId('changes')
    await expect(history.getByText(`${administrator} disabled Tom Becker.`, { exact: true })).toBeVisible()
    await expect(history.getByText('Eva Admin set a password by link.', { exact: true })).toBeVisible()
    await shot(page, 'part-a-change-history-authors')
  })

  test('the roles matrix shows every role per subject and place; a cell removes one with Undo (RO.1, RO.4)', async ({ page }) => {
    await signedIn(page)
    await openAdministration(page, 'Roles')

    const matrix = page.getByTestId('role-matrix')
    await expect(matrix.getByRole('row', { name: /Tom Becker/ })).toContainText('Reader')
    await expect(matrix.getByRole('row', { name: /Architects/ })).toContainText('Admin')
    // With no cell open the matrix has the whole width: no column is kept for a panel that is not there (B176.1).
    const body = await page.getByTestId('roles-body').boundingBox()
    const table = await page.locator('.roles__table').boundingBox()
    expect(Math.abs((table?.width ?? 0) - (body?.width ?? -1))).toBeLessThanOrEqual(1)
    await shot(page, '04-r-matrix')

    await matrix.getByRole('button', { name: `Tom Becker in All of ${engagement()}` }).click()
    const cell = page.getByTestId('role-cell')
    await expect(cell).toContainText('Writer')
    await shot(page, '04-r-cell')
    await cell.locator('p', { hasText: 'Writer' }).getByRole('button', { name: 'Remove' }).click()
    await expect(matrix.getByRole('row', { name: /Tom Becker/ })).not.toContainText('Writer')
    await page.getByRole('button', { name: 'Undo' }).click()
    await expect(matrix.getByRole('row', { name: /Tom Becker/ })).toContainText('Writer')
  })

  test('Give roles: a subject is chosen, several roles previewed and given in one batch (RO.2, RO.5)', async ({ page }) => {
    await signedIn(page)
    await openAdministration(page, 'Roles')

    await page.getByRole('button', { name: 'Give roles' }).click()
    await page.getByRole('dialog').getByLabel('Find a person or group').fill('eva')
    await page.getByTestId('subject-picker').getByRole('radio', { name: /Eva Admin/ }).check()
    await page.getByRole('button', { name: 'Next' }).click()
    await expect(page.getByRole('combobox', { name: 'Place' }).locator('option')).toContainText(['Every engagement'])
    await page.getByRole('button', { name: '+ another role' }).click()
    await page.getByRole('combobox', { name: 'Role' }).nth(1).selectOption('reader')
    await page.getByRole('combobox', { name: 'Place' }).nth(1).selectOption({ label: 'Every engagement' })
    await page.getByRole('button', { name: 'Preview' }).click()
    await expect(page.getByTestId('change-preview')).toBeVisible()
    await shot(page, '04-r-preview')
    await page.getByRole('button', { name: 'Give roles' }).last().click()

    await expect(page.getByTestId('role-matrix').getByRole('row', { name: /Eva Admin/ })).toContainText('in every engagement')

    // Two roles given in one act are one row of Changes, with its count, which opens to both (AH.3).
    await page.getByTestId('administration-nav').getByRole('link', { name: 'Changes', exact: true }).click()
    const batch = page.getByTestId('changes').locator('li', { hasText: 'made 2 changes at once' }).first()
    await batch.getByRole('button', { name: /made 2 changes at once/ }).click()
    await expect(batch).toContainText('gave Eva Admin Reader in every engagement')
    await shot(page, '02-c-batch')
  })
})
