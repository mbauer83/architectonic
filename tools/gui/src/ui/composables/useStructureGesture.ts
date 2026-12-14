/**
 * Dragging what is already on a structure canvas (canvas stage 4, OD-refused-drop): a press on the picture asks the
 * type's canvas what drag starts there; once the pointer has travelled, every move asks what the drag means at the
 * pointer — the tag that says where it goes and the marks it draws, or why it cannot go there, in a short text that
 * follows the pointer beside the `not-allowed` cursor — and releasing applies it, or opens what follows (a chooser,
 * a menu) at the pointer. A refused release does nothing. A press that does not travel stays a click. Where the
 * pointer rests over the start of a drag that declares a cursor (a resize at an edge), that cursor shows.
 *
 * Names no type: every answer is the registered canvas's.
 */
import { onBeforeUnmount, shallowRef } from 'vue'
import type { MenuFollow } from '../../domain/canvasMenu'
import type { PartCommand } from '../../ports/diagramWriteBodies'
import type { LayoutStep } from '../../domain/layout/sessionLayout'
import type { CanvasGesture, CanvasSession, CanvasWhere, GestureAt, StructureCanvas } from '../lib/structureCanvases'
import { type Handle, HANDLES } from '../../domain/layout/canvasArrangement'
import type { DragPreview } from './useShapesDrag'
import { hasTravelled } from '../lib/pictureWindow'
import type { useStructurePicture } from './useStructurePicture'

interface Sources {
  readonly picture: ReturnType<typeof useStructurePicture>
  readonly canvas: () => StructureCanvas | null
  readonly session: () => CanvasSession | null
  readonly apply: (commands: readonly PartCommand[], says: string, layout?: LayoutStep) => void
  readonly follow: (x: number, y: number, next: MenuFollow) => void
  /** What is selected: a press on one of several selected shapes may move them all. */
  readonly selected?: () => readonly string[]
}

const handleNamed = (value: string | undefined): Handle | undefined => HANDLES.find((one) => one === value)

export function useStructureGesture({ picture, canvas, session, apply, follow, selected }: Sources) {
  /** What the drag means where the pointer is now; null while nothing is dragged or nothing is meant there. */
  const meaning = shallowRef<GestureAt | null>(null)
  const preview = shallowRef<DragPreview | null>(null)
  /** The cursor of the drag a press would start where the pointer rests; null where it would start none. */
  const cursor = shallowRef<string | null>(null)
  /** Whether a drag is under way (the press has travelled): the hover "+" hides until it ends. */
  const active = shallowRef(false)
  let pressed: { gesture: CanvasGesture; x: number; y: number; travelled: boolean } | null = null
  /** The click that ends a drag is the drag's, not a selection. */
  let swallowClick = false

  const at = (event: PointerEvent): GestureAt | null => {
    if (!pressed) return null
    return pressed.gesture.over(picture.whereAt(event.clientX, event.clientY),
      picture.toPicture(event.clientX, event.clientY))
  }

  const move = (event: PointerEvent) => {
    if (!pressed) return
    if (!pressed.travelled && !hasTravelled(pressed, event.clientX, event.clientY)) return
    pressed.travelled = true
    active.value = true
    const now = at(event)
    meaning.value = now
    preview.value = now === null ? null : { kind: '', label: '', x: event.clientX, y: event.clientY,
      admitted: 'says' in now, reason: 'says' in now ? now.says : now.refused }
    document.body.style.cursor = now === null || 'says' in now ? pressed.gesture.cursor ?? 'grabbing' : 'not-allowed'
  }

  const stop = () => {
    window.removeEventListener('pointermove', move)
    window.removeEventListener('pointerup', end)
    pressed = null
    active.value = false
    meaning.value = null
    preview.value = null
    document.body.style.cursor = ''
  }

  const end = (event: PointerEvent) => {
    const travelled = pressed?.travelled ?? false
    const now = travelled ? at(event) : null
    stop()
    swallowClick = travelled
    if (now === null || !('says' in now)) return
    if ('commands' in now.release) apply(now.release.commands, now.says, now.release.layout)
    else follow(event.clientX, event.clientY, now.release.follow)
  }

  /** The loose end whose stub the pointer is on (AC-26), read from the stub the canvas draws for it. */
  const looseEndAt = (event: PointerEvent): string | undefined =>
    (event.target instanceof HTMLElement ? event.target.closest<HTMLElement>('[data-loose-end]')?.dataset.looseEnd
      : undefined)

  /** The resize handle the pointer is on (DT-28), read from the handle the canvas draws for it. */
  const handleAt = (event: PointerEvent): CanvasWhere['handle'] => {
    const found = event.target instanceof HTMLElement ? event.target.closest<HTMLElement>('[data-handle]') : null
    const handle = handleNamed(found?.dataset.handle)
    const node = found?.dataset.handleNode
    return handle && node ? { node, handle } : undefined
  }

  /** The drag the type starts at the pointer, if any. */
  const startingAt = (event: PointerEvent): CanvasGesture | null => {
    const type = canvas()
    const now = session()
    const reading = picture.reading.value
    const looseEnd = looseEndAt(event)
    const handle = handleAt(event)
    return type && now && reading ? type.pressAt({ ...picture.whereAt(event.clientX, event.clientY),
      ...(looseEnd ? { looseEnd } : {}), ...(handle ? { handle } : {}) },
    picture.toPicture(event.clientX, event.clientY), reading, now, selected?.() ?? []) : null
  }

  /** The pointer resting on the picture: the cursor of the drag a press would start there. */
  const hover = (event: PointerEvent) => {
    if (!pressed) cursor.value = startingAt(event)?.cursor ?? null
  }

  /** A press on the picture: the drag the type starts there, if any. */
  const press = (event: PointerEvent) => {
    const gesture = event.button === 0 ? startingAt(event) : null
    if (!gesture) return
    // The press is the drag's: no text selection across the picture while it is under way.
    event.preventDefault()
    pressed = { gesture, x: event.clientX, y: event.clientY, travelled: false }
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', end)
  }

  /** Whether the click that follows a release is the drag's own (and so selects nothing). */
  const ownsClick = (): boolean => {
    const owns = swallowClick
    swallowClick = false
    return owns
  }

  onBeforeUnmount(stop)
  return { meaning, preview, cursor, active, hover, press, ownsClick, cancel: stop }
}
