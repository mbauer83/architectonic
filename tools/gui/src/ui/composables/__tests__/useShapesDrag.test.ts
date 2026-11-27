// @vitest-environment jsdom
/**
 * Drag feedback (owner 2026-11-27): over a place that admits the kind, the copy cursor and a full preview; elsewhere
 * `not-allowed` and a dimmed preview, and a release there does nothing.
 */
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent, h, type App } from 'vue'
import { useShapesDrag } from '../useShapesDrag'

const pointer = (type: string, x: number, y: number) =>
  new PointerEvent(type, { clientX: x, clientY: y, button: 0, bubbles: true })

let app: App | null = null
afterEach(() => { app?.unmount(); app = null })

const harness = (dropped: (kind: string, place: string) => void, why: string | null = null) => {
  let drag!: ReturnType<typeof useShapesDrag<string>>
  app = createApp(defineComponent({
    setup() {
      // The right half of the screen admits the kind; the left half does not.
      drag = useShapesDrag<string>((_kind, x) => (x > 100 ? 'paper' : null), dropped, () => why)
      return () => h('div')
    },
  }))
  app.mount(document.createElement('div'))
  return drag
}

describe('dragging a kind from the Shapes panel', () => {
  it('dims the preview and refuses the drop where nothing admits the kind', () => {
    const dropped = vi.fn()
    const drag = harness(dropped)

    drag.press(pointer('pointerdown', 10, 10), 'lane', 'lane')
    window.dispatchEvent(pointer('pointermove', 40, 10))

    expect(drag.preview.value).toMatchObject({ kind: 'lane', admitted: false })
    expect(document.body.style.cursor).toBe('not-allowed')
    window.dispatchEvent(pointer('pointerup', 40, 10))
    expect(dropped).not.toHaveBeenCalled()
    expect(drag.preview.value).toBeNull()
  })

  it('shows the copy cursor and drops where the place admits the kind', () => {
    const dropped = vi.fn()
    const drag = harness(dropped)

    drag.press(pointer('pointerdown', 10, 10), 'lane', 'lane')
    window.dispatchEvent(pointer('pointermove', 200, 10))

    expect(drag.preview.value?.admitted).toBe(true)
    expect(drag.target.value).toBe('paper')
    expect(document.body.style.cursor).toBe('copy')
    window.dispatchEvent(pointer('pointerup', 200, 10))
    expect(dropped).toHaveBeenCalledWith('lane', 'paper')
    expect(document.body.style.cursor).toBe('')
  })

  it('says why beside the pointer where it refuses, and nothing where it admits (OD-refused-drop)', () => {
    const drag = harness(vi.fn(), 'a lifeline goes between two heads')

    drag.press(pointer('pointerdown', 10, 10), 'lifeline', 'Lifeline')
    window.dispatchEvent(pointer('pointermove', 40, 10))
    expect(drag.preview.value?.reason).toBe('a lifeline goes between two heads')

    window.dispatchEvent(pointer('pointermove', 200, 10))
    expect(drag.preview.value?.reason).toBeNull()
    window.dispatchEvent(pointer('pointerup', 200, 10))
  })

  it('is a click, not a drag, under four pixels of travel', () => {
    const dropped = vi.fn()
    const drag = harness(dropped)

    drag.press(pointer('pointerdown', 200, 10), 'lane', 'lane')
    window.dispatchEvent(pointer('pointermove', 202, 11))
    window.dispatchEvent(pointer('pointerup', 202, 11))

    expect(drag.preview.value).toBeNull()
    expect(dropped).not.toHaveBeenCalled()
  })
})
