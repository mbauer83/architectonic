// @vitest-environment jsdom
//
// Dragging what is on a structure canvas (OD-refused-drop): a press asks the type what drag starts there; past the
// travel every move asks what it means — the tag, or the refusal that follows the pointer with the not-allowed
// cursor — and the release applies it, opens what follows at the pointer, or (refused) does nothing. A press that
// does not travel stays a click; the click after a drag is the drag's.
import { describe, expect, it, vi } from 'vitest'
import { shallowRef } from 'vue'
import type { CanvasGesture, CanvasSession, GestureAt, StructureCanvas } from '../../lib/structureCanvases'
import { useStructureGesture } from '../useStructureGesture'
import type { useStructurePicture } from '../useStructurePicture'

const moveTo = { op: 'diagram.part.move', node: 'h', at: { index: 2 } } as const

const setup = (meaning: (x: number) => GestureAt | null, cursor?: CanvasGesture['cursor']) => {
  const gesture: CanvasGesture = { over: (_where, at) => meaning(at.x), ...(cursor ? { cursor } : {}) }
  const picture = {
    reading: shallowRef({ places: [], points: [] }),
    whereAt: () => ({ place: null, point: null }),
    toPicture: (x: number, y: number) => ({ x, y }),
  } as unknown as ReturnType<typeof useStructurePicture>
  const canvas = { pressAt: () => gesture } as unknown as StructureCanvas
  const apply = vi.fn()
  const follow = vi.fn()
  const drag = useStructureGesture({ picture, canvas: () => canvas, session: () => ({} as CanvasSession),
    apply, follow })
  const pointer = (type: string, x: number) => {
    const event = new MouseEvent(type, { clientX: x, clientY: 10, button: 0, cancelable: true }) as PointerEvent
    if (type === 'pointerdown') drag.press(event)
    else if (type === 'hover') drag.hover(event)
    else window.dispatchEvent(event)
  }
  return { drag, apply, follow, pointer }
}

describe('dragging on a structure canvas', () => {
  it('says where the drag goes, and applies it on release, named by what it said (AC-29)', () => {
    const { drag, apply, pointer } = setup((x) => (x > 50
      ? { says: 'h → position 3 (was 1)', marks: [], release: { commands: [moveTo] } } : null))
    pointer('pointerdown', 10)
    expect(drag.active.value).toBe(false)
    pointer('pointermove', 80)

    expect(drag.preview.value).toMatchObject({ admitted: true, reason: 'h → position 3 (was 1)' })
    expect(drag.active.value).toBe(true)
    pointer('pointerup', 80)
    expect(drag.active.value).toBe(false)
    expect(apply).toHaveBeenCalledWith([moveTo], 'h → position 3 (was 1)', undefined)
    expect(drag.preview.value).toBeNull()
    expect(drag.ownsClick()).toBe(true)
  })

  it('follows a refused place with its reason and the not-allowed cursor, and does nothing on release there', () => {
    const { drag, apply, pointer } = setup(() => ({ refused: 'it would split the box', marks: [] }))
    pointer('pointerdown', 10)
    pointer('pointermove', 80)

    expect(drag.preview.value).toMatchObject({ admitted: false, reason: 'it would split the box' })
    expect(document.body.style.cursor).toBe('not-allowed')
    pointer('pointerup', 80)
    expect(apply).not.toHaveBeenCalled()
    expect(document.body.style.cursor).toBe('')
  })

  it('opens what follows the release at the pointer (a chooser, a menu)', () => {
    const next = { menu: { heading: 'Ends in empty paper', entries: [] } }
    const { follow, pointer } = setup(() => ({ says: 'lost message', marks: [], release: { follow: next } }))
    pointer('pointerdown', 10)
    pointer('pointermove', 90)
    pointer('pointerup', 90)

    expect(follow).toHaveBeenCalledWith(90, 10, next)
  })

  it('leaves a press that does not travel to be a click', () => {
    const { drag, apply, pointer } = setup(() => ({ says: 'x', marks: [], release: { commands: [moveTo] } }))
    pointer('pointerdown', 10)
    pointer('pointermove', 12)
    pointer('pointerup', 12)

    expect(apply).not.toHaveBeenCalled()
    expect(drag.ownsClick()).toBe(false)
  })

  it('shows the cursor a drag declares while the pointer rests where it would start, and none elsewhere', () => {
    const { drag, pointer } = setup(() => null, 'ns-resize')
    pointer('hover', 10)

    expect(drag.cursor.value).toBe('ns-resize')
    const plain = setup(() => null)
    plain.pointer('hover', 10)
    expect(plain.drag.cursor.value).toBeNull()
  })

  it('tells the type a press began on a loose end\'s stub, so the drag from it reconnects that end (AC-26)', () => {
    const pressedAt = vi.fn((): CanvasGesture | null => null)
    const picture = {
      reading: shallowRef({ places: [], points: [] }), whereAt: () => ({ place: null, point: null }),
      toPicture: (x: number, y: number) => ({ x, y }),
    } as unknown as ReturnType<typeof useStructurePicture>
    const canvas = { pressAt: pressedAt } as unknown as StructureCanvas
    const drag = useStructureGesture({ picture, canvas: () => canvas, session: () => ({} as CanvasSession),
      apply: vi.fn(), follow: vi.fn() })
    const stub = document.createElement('span')
    stub.dataset.looseEnd = 'a3'
    const event = new MouseEvent('pointerdown', { clientX: 5, clientY: 5, button: 0 }) as PointerEvent
    Object.defineProperty(event, 'target', { value: stub })

    drag.press(event)

    expect(pressedAt).toHaveBeenCalledWith({ place: null, point: null, looseEnd: 'a3' }, { x: 5, y: 5 },
      { places: [], points: [] }, {}, [])
  })

  it('tells the type which resize handle a press began on, read from the handle drawn for it (DT-28)', () => {
    const pressedAt = vi.fn((): CanvasGesture | null => null)
    const picture = {
      reading: shallowRef({ places: [], points: [] }), whereAt: () => ({ place: null, point: null }),
      toPicture: (x: number, y: number) => ({ x, y }),
    } as unknown as ReturnType<typeof useStructurePicture>
    const canvas = { pressAt: pressedAt } as unknown as StructureCanvas
    const drag = useStructureGesture({ picture, canvas: () => canvas, session: () => ({} as CanvasSession),
      apply: vi.fn(), follow: vi.fn() })
    const handle = document.createElement('span')
    Object.assign(handle.dataset, { handle: 'se', handleNode: 'art' })
    const event = new MouseEvent('pointerdown', { clientX: 5, clientY: 5, button: 0 }) as PointerEvent
    Object.defineProperty(event, 'target', { value: handle })

    drag.press(event)

    expect(pressedAt).toHaveBeenCalledWith({ place: null, point: null, handle: { node: 'art', handle: 'se' } },
      { x: 5, y: 5 }, { places: [], points: [] }, {}, [])
  })
})
