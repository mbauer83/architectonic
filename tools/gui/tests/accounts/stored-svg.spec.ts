/**
 * A stored picture opened directly runs no script in the application's origin. [1.11]
 *
 * An SVG is a document: opened by its own address, its `<script>` and its `onload` run with the
 * origin's cookies unless the response says otherwise. The backend sends every image with
 * `Content-Security-Policy: sandbox`. This serves a hostile body under the headers the backend really
 * sends for a diagram's picture and watches for the request its script would make — and, as a
 * control, shows that the same body without those headers does make it.
 *
 * @verifies REQ@1796315253.bECNX9D
 */
import type { Page } from '@playwright/test'

import { accountControl, expect, getFromThePage, logIn, test } from './deployment'

const RAN = '/__the-script-ran'
const HOSTILE = `<?xml version="1.0"?>
<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10" onload="fetch('${RAN}?by=onload')">
  <script>fetch('${RAN}?by=script')</script>
  <rect width="10" height="10"/>
</svg>`

const pictureAddress = async (page: Page): Promise<string> => {
  const listed = await getFromThePage(page, '/api/diagrams')
  expect(listed.status).toBe(200)
  const body = JSON.parse(listed.body) as { items: readonly { artifact_id: string }[] }
  expect(body.items.length).toBeGreaterThan(0)
  return `/api/diagrams/${encodeURIComponent(body.items[0].artifact_id)}/svg`
}

const scriptRequestsAfterOpening = async (page: Page, address: string): Promise<string[]> => {
  const made: string[] = []
  await page.route(`**${RAN}*`, async (route) => {
    made.push(route.request().url())
    await route.fulfill({ status: 204 })
  })
  await page.goto(address)
  // Nothing to wait *for* when the script is blocked; give one that is not blocked time to be seen.
  await page.waitForTimeout(750)
  return made
}

test('the backend sends a picture sandboxed', async ({ page }) => {
  await logIn(page)
  await expect(accountControl(page)).toBeVisible()

  const picture = await getFromThePage(page, await pictureAddress(page))

  expect(picture.status).toBe(200)
  expect(picture.headers['content-type']).toContain('image/svg+xml')
  expect(picture.headers['content-security-policy']).toContain('sandbox')
  expect(picture.headers['x-content-type-options']).toBe('nosniff')
})

test('a hostile picture under those headers runs nothing, and without them it would', async ({ page }) => {
  await logIn(page)
  await expect(accountControl(page)).toBeVisible()
  const address = await pictureAddress(page)

  // The headers the backend really sends for this picture, read by the page; the body is replaced.
  const real = await getFromThePage(page, address)
  const sent = Object.fromEntries(
    Object.entries(real.headers).filter(([name]) => !['content-length', 'content-encoding', 'etag'].includes(name)),
  )
  expect(sent['content-security-policy']).toContain('sandbox')
  await page.route(`**${address}`, async (route) => {
    await route.fulfill({ status: 200, headers: sent, body: HOSTILE })
  })
  const underTheRealHeaders = await scriptRequestsAfterOpening(page, address)

  await page.unroute(`**${address}`)
  await page.route(`**${address}`, async (route) => {
    await route.fulfill({ status: 200, contentType: 'image/svg+xml', body: HOSTILE })
  })
  const withoutThem = await scriptRequestsAfterOpening(page, address)

  expect(underTheRealHeaders).toEqual([])
  expect(withoutThem.length).toBeGreaterThan(0)
})
