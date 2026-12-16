import { type APIRequestContext } from '@playwright/test'

import { test, expect } from './coverage-fixture'

/**
 * An element's advice is a summary that opens to the list. A well-connected element holding several derived
 * relationships (advice A127) opened its page on a paragraph per relationship, and what the page is for was below
 * the fold. Now each kind of advice is one line with its count, a real button that opens to the items — each in
 * words, the relation and its other end and the chain it stands for — and closes again, by mouse or keyboard.
 *
 * Over elements of its own, made here and removed after.
 */

const RUN = Date.now().toString(36)
const made: string[] = []
const TARGETS = ['Ledger', 'Archive', 'Mailer', 'Search', 'Audit']
let element = ''

const entity = async (request: APIRequestContext, name: string, more: Record<string, unknown> = {}) => {
  const answer = await request.post('/api/entities', { data: {
    artifact_type: 'application-component', name: `${name} ${RUN}`, dry_run: false, ...more,
  } })
  expect((await answer.json() as { wrote: boolean }).wrote, await answer.text()).toBe(true)
  const id = (await answer.json() as { artifact_id: string }).artifact_id
  made.push(id)
  return id
}

test.beforeAll(async ({ request }) => {
  element = await entity(request, 'Billing Engine', {
    status: 'active', summary: 'Raises the invoices and hands them on to the ledger, the archive and the mailer.',
  })
  for (const name of TARGETS) {
    const relation = {
      source_entity: element, connection_type: 'archimate-serving', target_entity: await entity(request, name),
    }
    // An element just written reaches the write path's index a moment later: asked as a dry run until it has.
    await expect.poll(async () => (await request.post('/api/connections', { data: { ...relation, dry_run: true } }))
      .ok()).toBe(true)
    expect((await request.post('/api/connections', { data: { ...relation, dry_run: false } })).ok()).toBe(true)
  }
})

test.afterAll(async ({ request }) => {
  // The source first: its relationships go with it, and each target is then free to go.
  for (const id of made) {
    await expect.poll(async () => (await request.delete(`/api/entities/${encodeURIComponent(id)}?dry_run=false`)).ok(),
      { timeout: 30_000 }).toBe(true)
  }
})

test('several derived relationships are one line, the page content is in view, and the line opens to them',
  async ({ page }) => {
    await page.goto(`/entities/${encodeURIComponent(element)}`)
    const advice = page.getByTestId('entity-advice')
    const kind = advice.locator('[data-testid="advice-kind"][data-code="A127"]')
    await expect(kind).toContainText(`${TARGETS.length} relationships stand for chains of direct ones`)
    await expect(advice.getByTestId('advice-item')).toHaveCount(0)

    const content = page.locator('.content-card')
    await expect(content).toBeVisible()
    const top = (await content.boundingBox())?.y ?? Number.POSITIVE_INFINITY
    expect(top, 'the page content starts in the first screen').toBeLessThan(450)
    await expect(content).toBeInViewport()
    await page.screenshot({ path: 'test-results/entity-advice-collapsed.png' })

    const line = kind.getByRole('button', { name: /relationships stand for chains/ })
    await line.focus()
    await page.keyboard.press('Enter')
    await expect(line).toHaveAttribute('aria-expanded', 'true')
    const items = advice.getByTestId('advice-item')
    await expect(items).toHaveCount(TARGETS.length)
    await expect(items.filter({ hasText: `serving → Ledger ${RUN}` })).toContainText('stands for')
    await expect(advice.getByRole('button', { name: /^Accept…/ })).toHaveCount(1)
    await page.screenshot({ path: 'test-results/entity-advice-opened.png' })

    await page.keyboard.press('Space')
    await expect(line).toHaveAttribute('aria-expanded', 'false')
    await expect(advice.getByTestId('advice-item')).toHaveCount(0)
  })

test('the promotion dry run lists the same advice the same way, each item naming its element', async ({ page }) => {
  await page.goto(`/promote?entity_id=${encodeURIComponent(element)}`)
  const advice = page.getByTestId('promotion-advice')
  const kind = advice.locator('[data-testid="advice-kind"][data-code="A127"]')
  await expect(kind).toContainText(`${TARGETS.length} relationships stand for chains of direct ones`, { timeout: 30_000 })
  await expect(advice.getByTestId('advice-item')).toHaveCount(0)

  await kind.getByRole('button', { name: /relationships stand for chains/ }).click()
  const items = advice.getByTestId('advice-item')
  await expect(items).toHaveCount(TARGETS.length)
  const ledger = items.filter({ hasText: `serving → Ledger ${RUN}` })
  await expect(ledger.getByTestId('advice-subject')).toHaveText(`Billing Engine ${RUN}`)
  await expect(ledger).toContainText('stands for')
  await expect(ledger).not.toContainText('archimate-')
  await page.screenshot({ path: 'test-results/promotion-advice-opened.png' })
})
