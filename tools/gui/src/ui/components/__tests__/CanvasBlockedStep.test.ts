// @vitest-environment jsdom
//
// CC-B12: a refused step says what blocks it, each place a link opening its diagram in a new tab (the session is never
// left), the alternative; Close holds the focus, and Esc closes.

import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import type { BlockedStep } from '../../../domain/canvasMenu'
import CanvasBlockedStep from '../CanvasBlockedStep.vue'

let app: App | null = null
let host: HTMLDivElement
let closed = 0

const blocked: BlockedStep = { title: 'Id cannot be deleted', reason: '1 other diagram types fields by it (E334).',
  places: [{ diagram: { id: 'DATATY@2.cs', name: 'Change Set Model' }, detail: 'ChangeSet.target' }],
  alternative: 'Retype those first; each name opens the diagram.' }

const mount = async () => {
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(CanvasBlockedStep, { blocked, onClose: () => { closed += 1 } }) })
  app.mount(host)
  await nextTick()
  await nextTick()
}

afterEach(() => { app?.unmount(); app = null; host.remove(); closed = 0 })

describe('a refused step (CC-B12)', () => {
  it('links each place to its diagram in a new tab, and focuses Close', async () => {
    await mount()
    const link = host.querySelector<HTMLAnchorElement>('[data-testid="blocked-place"]')

    expect(link?.getAttribute('href')).toBe('/diagrams/DATATY%402.cs')
    expect(link?.target).toBe('_blank')
    expect(link?.parentElement?.textContent?.replace(/\s+/g, ' ').trim()).toBe('Change Set Model — ChangeSet.target')
    expect(document.activeElement?.textContent?.trim()).toBe('Close')
  })

  it('closes with Esc', async () => {
    await mount()
    host.querySelector('[role="alertdialog"]')?.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape',
      bubbles: true }))

    expect(closed).toBe(1)
  })
})
