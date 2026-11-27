/**
 * Dragging a new kind from the Shapes panel onto the canvas (owner 2026-11-27, drag feedback): over a place that
 * admits the kind, the target highlights and the cursor is the ordinary copy cursor; anywhere else the cursor is
 * `not-allowed`, the preview dims to about 40 %, and releasing there does nothing — no text.
 *
 * Where the canvas can say why (owner OD-refused-drop), a refused point also gets a short text that follows the
 * pointer beside the dimmed preview, appearing when the cursor changes and gone over a place that admits the drop
 * (`refusal`). No popover after release.
 *
 * Pointer events rather than the browser's drag and drop, whose drag image cannot change while it moves. The page
 * says what a point admits (`admits`) and why not (`refusal`); the canvas names no type.
 */
import { onBeforeUnmount, ref, shallowRef } from 'vue'

/** What the point under the pointer admits for the dragged kind: the place to drop on, or null for nothing. */
export type DropTarget<Place> = (kind: string, clientX: number, clientY: number) => Place | null

/** The preview that follows the pointer: the kind, where it is, and whether it may be dropped there. */
export interface DragPreview {
  readonly kind: string
  readonly label: string
  readonly x: number
  readonly y: number
  readonly admitted: boolean
  /** Why it may not be dropped here: the short text that follows the pointer; null where it may, or none is said. */
  readonly reason: string | null
}

/** Why the point under the pointer does not admit the dragged kind, in a few words; null to say nothing. */
export type DropRefusal = (kind: string, clientX: number, clientY: number) => string | null

/** A press becomes a drag after this much travel; shorter, it is a click (as `usePanGesture`). */
const TRAVEL = 4

export function useShapesDrag<Place>(
  admits: DropTarget<Place>, dropped: (kind: string, place: Place) => void, refusal: DropRefusal = () => null,
) {
  const preview = shallowRef<DragPreview | null>(null)
  /** The place the pointer is over that admits the kind: what the page highlights. */
  const target = shallowRef<Place | null>(null)
  const dragging = ref(false)
  let start: { x: number; y: number; kind: string; label: string } | null = null

  const setCursor = (cursor: string) => { document.body.style.cursor = cursor }

  const move = (event: PointerEvent) => {
    if (!start) return
    if (!dragging.value && Math.hypot(event.clientX - start.x, event.clientY - start.y) < TRAVEL) return
    dragging.value = true
    target.value = admits(start.kind, event.clientX, event.clientY)
    const admitted = target.value !== null
    const reason = admitted ? null : refusal(start.kind, event.clientX, event.clientY)
    preview.value = { kind: start.kind, label: start.label, x: event.clientX, y: event.clientY, admitted, reason }
    setCursor(admitted ? 'copy' : 'not-allowed')
  }

  const end = (event: PointerEvent) => {
    const place = dragging.value && start ? admits(start.kind, event.clientX, event.clientY) : null
    const kind = start?.kind
    stop()
    if (kind && place !== null) dropped(kind, place)
  }

  const stop = () => {
    window.removeEventListener('pointermove', move)
    window.removeEventListener('pointerup', end)
    start = null
    dragging.value = false
    preview.value = null
    target.value = null
    setCursor('')
  }

  /** A press on a panel entry: the drag starts once the pointer has travelled. */
  const press = (event: PointerEvent, kind: string, label: string) => {
    if (event.button !== 0) return
    start = { x: event.clientX, y: event.clientY, kind, label }
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', end)
  }

  onBeforeUnmount(stop)
  return { preview, target, dragging, press, cancel: stop }
}
