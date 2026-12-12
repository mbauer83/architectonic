// @vitest-environment jsdom
//
// A box is moved by its header, the band along its top edge. The handles of a selected box stand on its
// outline, and the one in the middle of the top edge stood half inside that band: a press on the middle of
// the header of a selected box resized it instead of moving it.

import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, type App } from 'vue'
import CanvasSelection from '../CanvasSelection.vue'

let app: App | null = null
afterEach(() => { app?.unmount(); app = null })

const extent = { left: 100, top: 40, right: 300, bottom: 200 }
const HANDLE = 9

const handlesOfSelected = (kind: 'elements' | 'boxes') => {
  const placement = { elements: new Map(), boxes: new Map(), [kind]: new Map([['one', extent]]) }
  const host = document.createElementNS('http://www.w3.org/2000/svg', 'svg')
  document.body.append(host)
  app = createApp({
    render: () => h(CanvasSelection, { placement, selection: ['one'], rectangle: null, handleSide: HANDLE }),
  })
  app.mount(host)
  return new Map([...host.querySelectorAll('[data-handle]')].map((handle) => [
    handle.getAttribute('data-handle'),
    { top: Number(handle.getAttribute('y')), bottom: Number(handle.getAttribute('y')) + HANDLE },
  ]))
}

describe('the handles of a selected shape', () => {
  it('leave the header of a box free: the top one stands above the edge', () => {
    const handles = handlesOfSelected('boxes')

    expect(handles.size).toBe(8)
    expect(handles.get('n')?.bottom).toBeLessThanOrEqual(extent.top)
    expect(handles.get('s')).toEqual({ top: extent.bottom - HANDLE / 2, bottom: extent.bottom + HANDLE / 2 })
  })

  it('stand on the outline of an element, which is moved by any part of it', () => {
    const handles = handlesOfSelected('elements')

    expect(handles.get('n')).toEqual({ top: extent.top - HANDLE / 2, bottom: extent.top + HANDLE / 2 })
  })
})
