// @vitest-environment jsdom
/**
 * One preview follows the pointer for every drag on a canvas — the ArchiMate Shapes dock's, a structure canvas's
 * Shapes drag and its drags of parts: the kind's glyph and name, dimmed where it may not drop, the short text under
 * it saying why or where it goes; and one rule tells a press that became a drag from a click.
 */
import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, nextTick } from 'vue'
import type { App } from 'vue'
import CanvasDragPreview from '../CanvasDragPreview.vue'
import type { DragPreview } from '../../composables/useShapesDrag'
import { hasTravelled } from '../../composables/usePanGesture'

let app: App | null = null
const screenHeldBy = (value: Element | null) => {
  Object.defineProperty(window.document, 'fullscreenElement', { value, configurable: true, writable: true })
  window.document.dispatchEvent(new Event('fullscreenchange'))
}

afterEach(() => {
  app?.unmount()
  app = null
  screenHeldBy(null)
  document.body.innerHTML = ''
})

const drawn = async (preview: DragPreview | null) => {
  const host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(CanvasDragPreview, { preview }) })
  app.mount(host)
  await nextTick()
  return {
    ghost: document.body.querySelector<HTMLElement>('[data-testid="shapes-drag-preview"]'),
    reason: document.body.querySelector<HTMLElement>('[data-testid="shapes-drag-reason"]'),
  }
}

describe('the preview that follows a drag', () => {
  it('draws the kind dimmed where it may not drop, with the reason under it', async () => {
    const { ghost, reason } = await drawn({ kind: 'note', label: 'Note', x: 100, y: 50, admitted: false,
      reason: 'A note goes beside a lifeline' })
    expect(ghost?.textContent).toContain('Note')
    expect(ghost?.querySelector('svg')).not.toBeNull()
    expect(ghost?.classList.contains('refused')).toBe(true)
    // The shape is centred under the pointer.
    expect(ghost?.style.left).toBe('40px')
    expect(ghost?.style.top).toBe('24px')
    expect(reason?.textContent?.trim()).toBe('A note goes beside a lifeline')
    expect(reason?.classList.contains('says')).toBe(false)
  })

  it('draws the kind undimmed and says nothing where it may drop', async () => {
    const { ghost, reason } = await drawn({ kind: 'lifeline', label: 'Lifeline', x: 0, y: 0, admitted: true,
      reason: null })
    expect(ghost?.classList.contains('refused')).toBe(false)
    expect(reason).toBeNull()
  })

  it('draws only the tag for a drag of a part, which has no kind to show', async () => {
    const { ghost, reason } = await drawn({ kind: '', label: '', x: 10, y: 20, admitted: true,
      reason: 'Move after “login”' })
    expect(ghost).toBeNull()
    expect(reason?.classList.contains('says')).toBe(true)
    expect(reason?.style.top).toBe('34px')
  })

  it('is drawn inside the canvas while the canvas has the screen, where the browser paints it', async () => {
    const canvas = document.createElement('div')
    document.body.appendChild(canvas)
    screenHeldBy(canvas)
    const { ghost } = await drawn({ kind: 'note', label: 'Note', x: 100, y: 50, admitted: true, reason: null })
    expect(canvas.contains(ghost)).toBe(true)
  })

  it('draws nothing while nothing is dragged', async () => {
    const { ghost, reason } = await drawn(null)
    expect(ghost).toBeNull()
    expect(reason).toBeNull()
  })
})

describe('a press that became a drag', () => {
  it('has travelled four pixels, as a pan has', () => {
    expect(hasTravelled({ x: 0, y: 0 }, 3, 0)).toBe(false)
    expect(hasTravelled({ x: 0, y: 0 }, 4, 0)).toBe(true)
    expect(hasTravelled({ x: 10, y: 10 }, 13, 13)).toBe(true)
  })
})
