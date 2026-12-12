import { expect, test } from '@playwright/test'

/**
 * Angle brackets in repository prose survive rendering.
 *
 * `marked` passes raw HTML through and DOMPurify removes any element its allowlist does not know,
 * keeping the children. An element with no children vanished completely — so an entity whose summary
 * reads `projects/<slug>/model/` (today the Artifact Grouping business object) rendered as
 * `projects//model/` with nothing to say that anything had been dropped. Angle brackets here are
 * placeholders: path shapes, type names, id forms.
 *
 * Asserted against a real entity of this repository rather than a fixture, because the defect was in
 * the pipeline that renders real content and a fixture would have to reproduce the shape to catch it.
 * Both halves: the placeholder present, and the collapsed form absent — a page can contain the text
 * somewhere and still show the mangled sentence.
 */

const ARTIFACT_GROUPING = 'BOB@1780547142.cyfMBB.artifact-grouping'

test('a placeholder in an entity summary is shown, not swallowed', async ({ page }) => {
  await page.goto(`/entities/${encodeURIComponent(ARTIFACT_GROUPING)}`)
  await expect(page.getByRole('heading', { name: 'Artifact Grouping' }).first()).toBeVisible()

  const body = page.locator('body')
  await expect(body).toContainText('<slug>')
  await expect(body).toContainText('<doc-type>')
  await expect(body).not.toContainText('projects//model')
})
