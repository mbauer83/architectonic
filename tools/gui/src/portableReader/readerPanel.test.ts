// @vitest-environment jsdom
/**
 * The portable file's panel and window controls are the diagram page's, in the page's words: the file had its
 * own for each ("Leads here", "Show flow", a bare step count) and no zoom at all.
 */
import { describe, expect, it, vi } from 'vitest'
import { BUTTON_STEP } from '../ui/lib/pictureWindow'
import { DRAWN_HERE, FLOW_WORDS, REACH_WAYS, VIEW_HINT, ZOOM_WORDS, stepsWord } from '../ui/lib/readingWords'
import { renderPanel, windowControls, type PanelState } from './readerPanel'

const element = (id: string, name: string) =>
  ({ artifact_id: id, name, artifact_type: 'action', summary: '', attributes: {}, display_alias: id })
const STATE: PanelState = {
  selected: [element('a', 'Ship parcel')], incoming: [element('b', 'Wrap gift')], outgoing: [],
  reach: { incoming: 1, outgoing: 'all' }, flowOn: false, flowOffered: true, follows: 'Reach follows.', terms: 'Terms.',
}

describe('the portable panel', () => {
  it('offers the reach, the flow and what it finds in the diagram page\'s words', () => {
    const panel = document.createElement('aside')
    renderPanel(panel, STATE, { select: vi.fn(), reach: vi.fn(), toggleFlow: vi.fn() })
    for (const [, label] of REACH_WAYS) {
      const group = panel.querySelector(`[role="group"][aria-label="${label} reach"]`)
      expect([...group?.querySelectorAll('button') ?? []].map((one) => one.textContent))
        .toEqual([0, 1, 2, 'all'].map((steps) => stepsWord(steps as 0 | 1 | 2 | 'all')))
    }
    expect(panel.querySelector('[data-reach="incoming:1"]')?.getAttribute('aria-pressed')).toBe('true')
    expect(panel.querySelector('[data-reach="outgoing:all"]')?.getAttribute('aria-pressed')).toBe('true')
    expect(panel.querySelector('[data-testid="reader-flow"]')?.textContent).toBe(FLOW_WORDS.off)
    expect(panel.querySelector('[data-testid="reader-drawn"]')?.textContent)
      .toBe(`${DRAWN_HERE} 1 incoming · 0 outgoingIncomingWrap giftaction`)
    expect(panel.textContent).not.toContain('Leads')
  })

  it('sets the reach each way from its own row', () => {
    const panel = document.createElement('aside')
    const reach = vi.fn()
    renderPanel(panel, STATE, { select: vi.fn(), reach, toggleFlow: vi.fn() })
    panel.querySelector<HTMLButtonElement>('[data-reach="outgoing:0"]')?.click()
    expect(reach).toHaveBeenCalledWith({ incoming: 1, outgoing: 0 })
  })
})

describe('the portable window\'s controls', () => {
  it('zoom by the page\'s step, fit the whole picture, and report the zoom', () => {
    const host = document.createElement('div')
    const zoomBy = vi.fn()
    const fitWhole = vi.fn()
    const controls = windowControls(host, { zoomBy, fitWhole })
    controls.show(1.234, 'qwertz')
    const cluster = host.querySelector('[role="group"]')
    expect(cluster?.getAttribute('aria-label')).toBe(ZOOM_WORDS.group)
    host.querySelector<HTMLButtonElement>(`[aria-label="${ZOOM_WORDS.in.label}"]`)?.click()
    host.querySelector<HTMLButtonElement>(`[aria-label="${ZOOM_WORDS.out.label}"]`)?.click()
    host.querySelector<HTMLButtonElement>(`[aria-label="${ZOOM_WORDS.fit.label}"]`)?.click()
    expect(zoomBy.mock.calls).toEqual([[BUTTON_STEP], [1 / BUTTON_STEP]])
    expect(fitWhole).toHaveBeenCalledOnce()
    expect(host.querySelector('[data-testid="zoom-percent"]')?.textContent).toBe('123%')
    expect(host.querySelector(`[aria-label="${ZOOM_WORDS.in.label}"]`)?.getAttribute('title')).toBe('Zoom in (+)')
    expect(host.querySelector('[data-testid="viewport-hint"]')?.textContent).toBe(VIEW_HINT)
  })
})
