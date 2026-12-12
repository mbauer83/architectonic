/**
 * A diagram's picture stays where it is, and stays selectable, while the page reads the diagram again.
 *
 * The page reads its diagram again after every write the server completes, whoever made it. The picture was
 * taken down for a placeholder while it was drawn again, and came back as a new element holding the same
 * text — which nothing mapped, because mapping followed the text. From then on no element could be selected,
 * the selection made before was no longer shown, and the window was back at its opening framing.
 *
 * The write is to another diagram, over REST, as another client's would be.
 *
 * And when the write is to this diagram, so that the picture read again is another picture, the window stays
 * where the reader put it: framing every new picture afresh undid the zoom, and with it hid the overview.
 */
import { expect, test, type Page } from '@playwright/test'
import { ownedDiagram } from './ownedDiagram'

const read = ownedDiagram({
  diagram_type: 'archimate-layered',
  name: 'Read while written elsewhere',
  entity_ids: ['ACT@1712870400.Pp8Qq8.developer', 'APP@1776149382.lmO0mp.gui-authoring-tool'],
})
const other = { diagram_type: 'archimate-layered', name: 'Written elsewhere', entity_ids: ['ACT@1712870400.Pp8Qq8.developer'] }
const written = ownedDiagram(other)
const redrawnFrom = {
  diagram_type: 'archimate-layered', name: 'Drawn again with more in it', entity_ids: ['ACT@1712870400.Pp8Qq8.developer'],
}
const redrawn = ownedDiagram(redrawnFrom)
const SHOTS = process.env.B221_SHOTS

const drawn = (page: Page, id: string) => page.locator(`.svg-wrap [data-entity-id^="${id}"]`).first()
const selected = (page: Page) => page.locator('.svg-wrap .svg-selected')

/** Another client writes another diagram; resolved once this page has read its own diagram and picture again. */
const writtenElsewhereAndReadAgain = async (page: Page) => {
  const own = encodeURIComponent(read.id())
  const contextRead = page.waitForResponse((answer) => answer.url().includes(`${own}/context`))
  const pictureRead = page.waitForResponse((answer) => answer.url().includes(own) && answer.url().includes('svg'))
  const answer = await page.request.put(`/api/diagrams/${encodeURIComponent(written.id())}`, {
    data: { ...other, connection_ids: [], name: 'Written elsewhere, again', dry_run: false },
  })
  expect(answer.ok(), await answer.text()).toBe(true)
  await contextRead
  await pictureRead
}

test('the picture is the one that was there, shows its selection, and still selects', async ({ page }) => {
  await page.goto(`/diagrams/${encodeURIComponent(read.id())}`)
  const developer = drawn(page, 'ACT@1712870400')
  await expect(developer).toBeVisible({ timeout: 30_000 })
  await developer.click({ position: { x: 20, y: 6 } })
  await expect(selected(page).first()).toBeVisible()
  const picture = await page.locator('.svg-wrap svg').elementHandle()

  await writtenElsewhereAndReadAgain(page)

  // Asked after the mapping that follows the read: a frame later, the picture is listened to as mapped now.
  await expect.poll(() => picture!.evaluate((element) => element.isConnected)).toBe(true)
  await expect(selected(page).first()).toBeVisible()
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/read-again-selected.png` })

  await drawn(page, 'APP@1776149382').click({ position: { x: 20, y: 6 } })
  await expect(page.locator('.svg-wrap .svg-selected[data-entity-id^="APP@1776149382"]').first()).toBeVisible()
  await expect(page.locator('.svg-wrap .svg-selected[data-entity-id^="ACT@1712870400"]')).toHaveCount(0)
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/read-again-selects.png` })
})

test('a window the reader moved stays where it is when the picture is drawn again with more in it', async ({ page }) => {
  await page.goto(`/diagrams/${encodeURIComponent(redrawn.id())}`)
  await expect(drawn(page, 'ACT@1712870400')).toBeVisible({ timeout: 30_000 })
  const host = (await page.getByTestId('diagram-canvas-host').boundingBox())!
  await page.mouse.move(host.x + 40, host.y + 40)
  for (let step = 0; step < 8; step += 1) await page.mouse.wheel(0, -300)
  const overview = page.getByTestId('diagram-overview')
  await expect(overview).toBeVisible()
  const zoom = () => page.getByTestId('zoom-percent').textContent()
  const zoomed = await zoom()

  const answer = await page.request.put(`/api/diagrams/${encodeURIComponent(redrawn.id())}`, {
    data: {
      ...redrawnFrom, connection_ids: [], dry_run: false,
      entity_ids: [...redrawnFrom.entity_ids, 'APP@1776149382.lmO0mp.gui-authoring-tool'],
    },
  })
  expect(answer.ok(), await answer.text()).toBe(true)

  // The picture now drawn holds what was added, so it is another picture than the one zoomed into.
  await expect(page.locator('.svg-wrap [data-entity-id^="APP@1776149382"]').first()).toBeAttached({ timeout: 30_000 })
  await expect(overview).toBeVisible()
  expect(await zoom()).toBe(zoomed)
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/drawn-again-window-kept.png` })
})
