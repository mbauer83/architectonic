// @vitest-environment jsdom
/**
 * While a relation is drawn, a line runs from where it was pressed to the pointer, and the element under the
 * pointer is outlined with words saying whether it may be joined; a refusal is said in words as well as colour.
 */
import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, nextTick } from 'vue'
import type { App } from 'vue'
import CanvasGestureCues from '../CanvasGestureCues.vue'
import type { ConnectVerdict } from '../../composables/useCanvasRelation'

let app: App | null = null
afterEach(() => {
  app?.unmount()
  app = null
  document.body.innerHTML = ''
})

const drawn = async (verdict: ConnectVerdict | null, words: string | null, over = true) => {
  const host = document.createElement('div')
  document.body.appendChild(host)
  const connecting = {
    source: 'A', from: { x: 10, y: 20 }, to: { x: 210, y: 120 }, verdict, words,
    target: over ? { alias: 'B', at: { left: 200, top: 100, right: 300, bottom: 150 } } : null,
  }
  app = createApp({ render: () => h(CanvasGestureCues, { side: null, lit: null, connecting }) })
  app.mount(host)
  await nextTick()
  return host
}

describe('the cue of a relation being drawn', () => {
  it('runs a line from where it was pressed to the pointer', async () => {
    const band = (await drawn(null, null, false)).querySelector('[data-testid="connect-band"]')
    expect([band?.getAttribute('x1'), band?.getAttribute('y1'), band?.getAttribute('x2'), band?.getAttribute('y2')])
      .toEqual(['10', '20', '210', '120'])
  })

  it('outlines nothing while the pointer is over no other element', async () => {
    expect((await drawn(null, null, false)).querySelector('[data-testid="connect-target"]')).toBeNull()
  })

  it('outlines an element it may join, saying so', async () => {
    const host = await drawn('joins', 'Connect to B')
    expect(host.querySelector('[data-testid="connect-target"]')?.getAttribute('data-verdict')).toBe('joins')
    expect(host.querySelector('[data-testid="connect-target-words"]')?.textContent).toBe('Connect to B')
  })

  it('says in words that an element may not be joined', async () => {
    const host = await drawn('refuses', 'No relationship from A to B')
    expect(host.querySelector('[data-testid="connect-target"]')?.classList.contains('cue-refuses')).toBe(true)
    expect(host.querySelector('[data-testid="connect-target-words"]')?.textContent).toBe('No relationship from A to B')
  })
})
