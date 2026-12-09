// @vitest-environment jsdom
//
// B200 test 13 (marks): while a diagram is edited every grouping box says which it is — "automatic" for one
// the renderer computes, "own" for one the diagram states, "empty — not saved" for one the session keeps though
// nothing is in it — and an element drawn holding its parts says nothing.

import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, ref, type App } from 'vue'
import CanvasBoxMarks from '../CanvasBoxMarks.vue'
import type { ArrangementSession } from '../../../composables/useArrangementSession'

let app: App | null = null
afterEach(() => { app?.unmount(); app = null })

const extent = { left: 0, top: 0, right: 100, bottom: 50 }
const box = (alias: string, kind: string, over: Record<string, unknown> = {}) => ({ alias, kind, label: alias, ...over })

describe('the marks on the boxes of a diagram being edited', () => {
  it('say automatic, own, and empty — not saved, and nothing on an element holding its parts', () => {
    const boxes = [
      box('DOM_business', 'domain'), box('GRPT_1', 'type'), box('GRPA_1', 'authored-grouping'),
      box('GRPE_g_1', 'authored-grouping', { holds_nothing: true }), box('PRC_a', 'element'),
    ]
    const session = {
      geometry: ref({ boxes }),
      placement: ref({ boxes: new Map(boxes.map((one) => [one.alias, extent])) }),
    } as unknown as ArrangementSession
    const host = document.createElementNS('http://www.w3.org/2000/svg', 'svg')
    document.body.append(host)
    app = createApp({ render: () => h(CanvasBoxMarks, { session }) })
    app.mount(host)
    const said = [...host.querySelectorAll('.box-mark')]
      .map((mark) => [mark.getAttribute('data-box'), mark.textContent.trim()])
    expect(said).toEqual([
      ['DOM_business', 'automatic'], ['GRPT_1', 'automatic'], ['GRPA_1', 'own'], ['GRPE_g_1', 'empty — not saved'],
    ])
  })
})
