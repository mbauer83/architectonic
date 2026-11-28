// @vitest-environment jsdom
/**
 * Naming in place stays on the screen (AC-11): a decision near the window's edge opens its strip — Condition, then,
 * else — over the decision, and the strip is moved in by what it would overhang, by the rule every canvas popup follows
 * (`useViewportFit`), rather than running off the window where its fields cannot be reached.
 */
import { afterEach, describe, expect, it, vi } from 'vitest'
import { computed, createApp, h, nextTick, shallowRef, type App } from 'vue'
import CanvasNamingPopover from '../CanvasNamingPopover.vue'
import type { InPlaceNaming } from '../../../domain/canvasProperties'
import type { StructureSelection } from '../../composables/useStructureSelection'
import type { useStructurePicture } from '../../composables/useStructurePicture'

let app: App | null = null
afterEach(() => { app?.unmount(); app = null; document.body.innerHTML = ''; vi.unstubAllGlobals() })

const strip: InPlaceNaming = {
  node: 'd1', value: '', choice: null, edit: () => [], label: 'Condition',
  also: [{ field: 'then_label', label: 'then', value: '' }, { field: 'else_label', label: 'else', value: '' }],
}

const mount = (corner: { x: number; y: number }) => {
  const selection = {
    nameNow: computed(() => strip), naming: shallowRef({ node: 'd1', joins: true }),
    sheet: computed(() => null), stopNaming: () => {}, name: () => {},
    placeOf: () => ({ node: 'd1', kind: 'decision', box: { x: 0, y: 0, width: 10, height: 10 } }),
  } as unknown as StructureSelection
  const picture = { toClient: () => corner } as unknown as ReturnType<typeof useStructurePicture>
  const host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(CanvasNamingPopover, { selection, picture,
    steps: { amend: () => {}, apply: () => {} } }) })
  app.mount(host)
}

describe('naming a part in place', () => {
  it('opens over the part where it fits', async () => {
    vi.stubGlobal('innerWidth', 1000)
    vi.stubGlobal('innerHeight', 600)
    mount({ x: 106, y: 206 })
    await nextTick()
    await nextTick()

    const pop = document.body.querySelector<HTMLElement>('[data-testid="canvas-in-place-name"]')
    expect(pop?.style.left).toBe('100px')
    expect(pop?.style.top).toBe('200px')
  })

  it('is moved in by what it would overhang near the edge of the window (AC-11)', async () => {
    vi.stubGlobal('innerWidth', 1000)
    vi.stubGlobal('innerHeight', 600)
    const measured = vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect')
      .mockImplementation(function (this: HTMLElement) {
        return this.dataset.testid === 'canvas-in-place-name'
          ? { width: 360, height: 180, right: 0, bottom: 0 } as DOMRect
          : Element.prototype.getBoundingClientRect.call(this)
      })
    try {
      mount({ x: 906, y: 556 })
      await nextTick()
      await nextTick()
      await nextTick()

      const pop = document.body.querySelector<HTMLElement>('[data-testid="canvas-in-place-name"]')
      expect(pop?.style.left).toBe(`${1000 - 360 - 8}px`)
      expect(pop?.style.top).toBe(`${600 - 180 - 8}px`)
    } finally {
      measured.mockRestore()
    }
  })
})
