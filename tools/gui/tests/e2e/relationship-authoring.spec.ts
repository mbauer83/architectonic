import { expect, test } from '@playwright/test'

const BACKEND = 'APP@1777293133.OYEmP1.architecture-backend'

test('an existing relationship opens in the integrated editor', async ({ page }) => {
  await page.goto(`/entities/${encodeURIComponent(BACKEND)}`)

  const relationship = page.locator('.conn-item-wrap').filter({
    has: page.getByRole('link', { name: 'REST Interface', exact: true }),
  })
  await expect(relationship).toBeVisible()
  await relationship.locator('button[title="Edit relationship"]').click()

  // The wiring this covers: the form opens populated from the stored relationship, so a
  // description that never reached the form would show up here as an empty textbox. Asserted as
  // "carries the stored prose", never as the prose itself — rewording a description in the model
  // is authoring, and a test that fails on it reports a regression that did not happen.
  await expect(relationship.getByLabel('Description')).toHaveValue(/\S/)
  await expect(relationship.getByRole('button', { name: 'Save relationship' })).toBeVisible()

  // `serving` declares a metadata profile (the source evidence a relationship may state), so the
  // form renders its properties section with the profile's fields. The branch where a type declares
  // no profile, and renders no section at all, is held by the composable's unit tests.
  await expect(relationship.getByText('Relationship properties', { exact: true })).toBeVisible()
  await expect(relationship.getByText('Source Repository', { exact: true })).toBeVisible()
})

test('relationship target search offers candidates as soon as it receives focus', async ({ page }) => {
  await page.goto(`/entities/${encodeURIComponent(BACKEND)}`)

  const outgoing = page.locator('.conn-panel').filter({
    has: page.getByRole('heading', { name: 'Outgoing connections', exact: true }),
  })
  const targetGroup = outgoing.locator('.type-group').filter({
    has: page.getByText('application-interface', { exact: true }),
  })
  await targetGroup.locator('button[title="Add connection"]').click()
  const search = targetGroup.getByPlaceholder('Search target entity...')
  await search.focus()

  await expect(targetGroup.locator('.ep-drop')).toBeVisible()
  await expect(targetGroup.locator('.ep-drop').getByText('REST Interface', { exact: true })).toBeVisible()
})
