// @vitest-environment jsdom
/**
 * A selected card's resize handles keep one size on screen however far the picture is zoomed, so they can be taken
 * at 61 % as at 200 %: each is drawn `HANDLE_PIXELS` across, centred on its point, as ArchiMate's are, and names the
 * node and the handle a press on it takes.
 */
import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import type { PictureBox } from '../../../domain/canvasPicture'
import CanvasStructureOverlay from '../CanvasStructureOverlay.vue'
import { HANDLE_PIXELS } from '../canvas/canvasDrawing'

let app: App | null = null
afterEach(() => { app?.unmount(); app = null; document.body.innerHTML = '' })

/** The picture drawn at `zoom`: a box of the picture framed on the stage at that scale. */
const framedAt = (zoom: number) => (box: PictureBox, pad: number) => ({
  left: `${box.x * zoom - pad}px`, top: `${box.y * zoom - pad}px`,
  width: `${box.width * zoom + 2 * pad}px`, height: `${box.height * zoom + 2 * pad}px`,
})

const handleDrawnAt = async (zoom: number): Promise<HTMLElement | null> => {
  const host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(CanvasStructureOverlay, {
    outlines: [], said: null, sayAt: {}, opens: null, notices: [], frame: framedAt(zoom),
    marks: [{ handle: { node: 'art', handle: 'se', at: { x: 200, y: 100 } }, tone: 'handle' }],
  }) })
  app.mount(host)
  await nextTick()
  return host.querySelector<HTMLElement>('[data-tone="handle"]')
}

describe('a card\'s resize handles on a structure canvas', () => {
  it.each([0.61, 1, 2])('are the same size on screen at %s', async (zoom) => {
    const handle = await handleDrawnAt(zoom)

    expect(handle?.style.width).toBe(`${HANDLE_PIXELS}px`)
    expect(handle?.style.height).toBe(`${HANDLE_PIXELS}px`)
    expect(handle?.style.left).toBe(`${200 * zoom - HANDLE_PIXELS / 2}px`)
    expect(handle?.style.top).toBe(`${100 * zoom - HANDLE_PIXELS / 2}px`)
  })

  it('names the node and the handle a press on it takes', async () => {
    const handle = await handleDrawnAt(0.61)

    expect(handle?.dataset.handle).toBe('se')
    expect(handle?.dataset.handleNode).toBe('art')
  })
})
