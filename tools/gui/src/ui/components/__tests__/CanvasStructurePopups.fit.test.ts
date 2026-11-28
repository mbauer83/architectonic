// @vitest-environment jsdom
/**
 * A structure canvas's popup stays inside the window by the rule the ArchiMate popover follows (`useViewportFit`):
 * moved left and up by what it would overhang, at least 8 px from the edge — and fitted again when it grows within
 * itself, as the link form does when its matches arrive. The structure popup once fitted only when it opened.
 */
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import CanvasStructurePopups from '../CanvasStructurePopups.vue'
import { fittedAt } from '../../composables/useViewportFit'
import type { OpenAtPointer } from '../../composables/useCanvasMenus'

let app: App | null = null
afterEach(() => { app?.unmount(); app = null; document.body.innerHTML = ''; vi.unstubAllGlobals() })

describe('where a canvas popup is placed', () => {
  it('stays where it was asked for while it fits, and is moved in by what it would overhang', () => {
    const room = { width: 1000, height: 600 }
    expect(fittedAt({ x: 100, y: 100 }, { width: 200, height: 100 }, room)).toEqual({ x: 100, y: 100 })
    expect(fittedAt({ x: 900, y: 550 }, { width: 200, height: 100 }, room)).toEqual({ x: 792, y: 492 })
    expect(fittedAt({ x: -20, y: 2 }, { width: 200, height: 100 }, room)).toEqual({ x: 8, y: 8 })
  })
})

describe("a structure canvas's popup", () => {
  it('is fitted into the window again when what it shows grows', async () => {
    const seen: { resized?: () => void } = {}
    vi.stubGlobal('ResizeObserver', class {
      constructor(callback: () => void) { seen.resized = callback }
      observe() {}
      unobserve() {}
      disconnect() {}
    })
    vi.stubGlobal('innerHeight', 600)
    vi.stubGlobal('innerWidth', 1000)
    let height = 100
    const original = HTMLElement.prototype.getBoundingClientRect
    HTMLElement.prototype.getBoundingClientRect = function (this: HTMLElement) {
      return this.classList.contains('menu-at')
        ? { width: 300, height, right: 0, bottom: 0 } as DOMRect : original.call(this)
    }
    try {
      const open: OpenAtPointer = { x: 100, y: 400, menu: { heading: 'Here', entries: [] } }
      const host = document.createElement('div')
      document.body.appendChild(host)
      app = createApp({ render: () => h(CanvasStructurePopups, { open, preview: null }) })
      app.mount(host)
      await nextTick()
      await nextTick()
      const popup = () => document.body.querySelector<HTMLElement>('.menu-at')
      expect(popup()?.style.top).toBe('400px')

      height = 300
      seen.resized?.()
      await nextTick()

      expect(popup()?.style.top).toBe(`${600 - 300 - 8}px`)
    } finally {
      HTMLElement.prototype.getBoundingClientRect = original
    }
  })
})
