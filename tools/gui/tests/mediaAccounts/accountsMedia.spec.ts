/**
 * The documentation's pictures of a deployment with accounts: who holds which role where, the settings
 * of the assurance store, a token being narrowed to spaces, and the way from one engagement to another.
 *
 * Run by `playwright.mediaAccounts.config.ts` against a backend the run starts for itself and removes
 * afterwards, so what is made here for the pictures is made nowhere else.
 */
import type { Page } from '@playwright/test'

import { administrator, expect, test } from '../accounts/deployment'
import { capture, watch, type CaptureProvenance } from '../media/mediaHelpers'
import {
  SECOND_SPACE, SPACE, administratorId, changeAccess, clearance, engagements, inTheFirst, makeSpace, populate,
  serveAssuranceUpTo,
} from './deploymentContent'

/** These figures show the deployment's own pages, not an artifact of the model. */
const provenance = (testName: string, route: string): CaptureProvenance => ({
  test_name: testName,
  artifact_ids: [],
  parameters: { route, deployment: 'accounts fixture' },
  synthetic_augmentation: false,
})

/** The browser's clock at the deployment's pinned instant: a page that counts from now counts from there. */
const atTheInstant = async (page: Page): Promise<void> => {
  const instant = process.env.E2E_FIXED_INSTANT
  if (instant) await page.clock.setFixedTime(new Date(instant))
}

const signIn = async (page: Page): Promise<void> => {
  await atTheInstant(page)
  const { login, password } = administrator()
  await page.goto('/login')
  await page.getByLabel('E-mail').fill(login)
  await page.getByLabel('Password').fill(password)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await page.getByTestId('account-control').waitFor()
}

test.describe.configure({ mode: 'serial' })

test.beforeAll(async ({ browser }) => {
  const page = await browser.newPage({ baseURL: process.env.E2E_ACCOUNTS_ORIGIN })
  await signIn(page)
  await populate(page)
  await page.close()
})

test.beforeEach(async ({ page }) => { await signIn(page) })

test('the roles of an engagement, by person and place', async ({ page }) => {
  const problems = watch(page)
  const route = '/administration/roles'
  await page.goto(inTheFirst(route), { waitUntil: 'load' })
  const matrix = page.getByTestId('role-matrix')
  await expect(matrix.getByRole('row', { name: /Lea Roth/ })).toBeVisible()
  await expect(matrix.getByRole('row', { name: /Architects/ })).toBeVisible()

  await capture(page, 'administration-roles.png', provenance('the roles of an engagement, by person and place', route))
  expect(problems, 'runtime problems while capturing administration-roles.png').toEqual([])
})

test('the assurance store page of Administration', async ({ page }) => {
  const problems = watch(page)
  const route = '/administration/assurance-store'
  const cleared = clearance(await administratorId(page), 'clearance-red')
  // A system administrator reads the store through a clearance like anyone else, and this run's plain HTTP
  // serves it only as far as the page's own first setting allows. Both are put back after the shot.
  await changeAccess(page, [cleared])
  await serveAssuranceUpTo(page, 'TLP:RED')
  try {
    await page.goto(inTheFirst(route), { waitUntil: 'load' })
    const unassigned = page.getByTestId('unassigned-assurance')
    await expect(unassigned.getByTestId('unassigned-count')).toContainText('record no engagement')
    await expect(unassigned.getByTestId('unassigned-analyses').getByRole('listitem').first()).toBeVisible()

    await capture(page, 'administration-assurance-store.png',
      provenance('the assurance store page of Administration', route))
  } finally {
    await serveAssuranceUpTo(page, null)
    await changeAccess(page, [{ ...cleared, kind: 'remove_role' }])
  }
  expect(problems, 'runtime problems while capturing administration-assurance-store.png').toEqual([])
})

test('a new access token, narrowed to spaces', async ({ page }) => {
  const problems = watch(page)
  const route = '/account/tokens'
  // A second space, so the group shows one chosen and one left. It is made here and not with the rest: the roles
  // matrix has a column per space, and at this window's width a third column pushes its last one out of view.
  await makeSpace(page, SECOND_SPACE, 'diagram')
  await page.goto(inTheFirst(route), { waitUntil: 'load' })
  const form = page.getByTestId('token-form')
  await expect(form).toBeVisible()
  await form.getByPlaceholder('what it is for, e.g. laptop agent').fill('laptop agent')
  const spaces = form.getByTestId('token-spaces')
  await expect(spaces).toContainText('Only these spaces')
  await spaces.getByLabel(SPACE).check()
  await expect(spaces.getByLabel(SECOND_SPACE)).not.toBeChecked()
  // The line above the button restates the reach, the space included, before anything is made.
  await expect(form).toContainText(`space ${SPACE} only`)
  await form.getByRole('button', { name: 'Make token' }).scrollIntoViewIfNeeded()

  await capture(page, 'account-access-token-spaces.png', provenance('a new access token, narrowed to spaces', route))
  expect(problems, 'runtime problems while capturing account-access-token-spaces.png').toEqual([])
})

test('the engagement switch, with two engagements', async ({ page }) => {
  const problems = watch(page)
  const [first, second] = engagements()
  const route = '/entities'
  await page.goto(inTheFirst(route), { waitUntil: 'load' })
  const switcher = page.getByTestId('engagement-switcher')
  await switcher.getByRole('button').click()
  await expect(switcher.getByRole('menuitem', { name: first })).toBeVisible()
  await expect(switcher.getByRole('menuitem', { name: second })).toBeVisible()

  await capture(page, 'engagement-switch.png', provenance('the engagement switch, with two engagements', route))
  expect(problems, 'runtime problems while capturing engagement-switch.png').toEqual([])
})
