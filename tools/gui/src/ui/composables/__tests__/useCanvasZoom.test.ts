// @vitest-environment jsdom
//
// The edit canvas's zoom (owner, 2026-11-27): the picture fits the width beside the panels to begin with, never
// larger than its own size; − and + scale it from there, ⊙ fits it again, and the overlays are measured anew once the
// picture is drawn at a new size.

import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent, h, nextTick, ref, type App } from 'vue'
import { fittingScale, useCanvasZoom, type CanvasZoom } from '../useCanvasZoom'

beforeAll(() => {
  vi.stubGlobal('ResizeObserver', class { observe() {} disconnect() {} })
})

let app: App | null = null
afterEach(() => { app?.unmount(); app = null })

const mount = async (stageWidth: number, viewBox: string) => {
  const remeasured = vi.fn()
  let zoom: CanvasZoom | null = null
  const host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp(defineComponent({
    setup() {
      const stage = ref<HTMLElement | null>(null)
      const svg = `<svg viewBox="${viewBox}"></svg>`
      zoom = useCanvasZoom(stage, () => svg, remeasured)
      return () => h('div', { ref: (el) => {
        const element = el as HTMLElement | null
        if (element) element.getBoundingClientRect = () => ({ width: stageWidth, height: 400 }) as DOMRect
        stage.value = element
      }, innerHTML: svg })
    },
  }))
  app.mount(host)
  await nextTick()
  await nextTick()
  if (!zoom) throw new Error('not set up')
  return { zoom: zoom as CanvasZoom, remeasured }
}

describe('the edit canvas’s zoom', () => {
  it('fits the picture to the width beside the panels, never above its own size', () => {
    expect(fittingScale(1000, 800)).toBe(0.8)
    expect(fittingScale(400, 800)).toBe(1)
    expect(fittingScale(0, 800)).toBe(1)
  })

  it('opens fitted, zooms from the fitted scale, and fits again on ⊙', async () => {
    const { zoom, remeasured } = await mount(816, '0 0 1000 500')

    expect(zoom.scale.value).toBe(0.8)
    expect(zoom.width.value).toBeNull()
    zoom.zoomBy(1.25)
    await nextTick()
    await nextTick()
    expect(zoom.scale.value).toBe(1)
    expect(zoom.width.value).toBe('1000px')
    expect(remeasured).toHaveBeenCalled()
    zoom.fitWhole()
    expect(zoom.scale.value).toBe(0.8)
    expect(zoom.width.value).toBeNull()
  })
})
