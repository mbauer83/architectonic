/**
 * A press on a picture's window that may become a drag: how far it must travel to stop being a click, which presses
 * pan where a drag already means something else, and the press-and-drag pan itself.
 *
 * Framework-free, beside the window it moves (`pictureWindow`): the diagram page holds the numbers in Vue refs
 * (`usePanGesture`) and a portable file's reader in plain boxes, and both pan the same way.
 */
import type { ViewTransform } from './pictureWindow'

/**
 * Pointer travel, in screen pixels, before a press becomes a pan.
 *
 * The same figure `useGraphPanZoom` settled on for promoting a press to a node drag: it is a
 * property of the hand, not of what is being dragged, so the two should not disagree.
 */
const PAN_THRESHOLD_PX = 4

/**
 * Whether a press has travelled far enough to be a drag rather than a click: the pan's figure, for every press on
 * a canvas that may become a drag (a Shapes-panel kind, a part of a structure picture), in screen pixels.
 */
export const hasTravelled = (from: { readonly x: number; readonly y: number }, toX: number, toY: number): boolean =>
  Math.hypot(toX - from.x, toY - from.y) >= PAN_THRESHOLD_PX

/**
 * Elements that own their press outright, so a drag starting on one is never a pan.
 *
 * Deliberately short. Anything that merely *responds* to a click — a diagram entity, a connection,
 * a drill-down badge — is not on it, because those are exactly what the ambiguity is about.
 */
const NON_PANNABLE = 'button, a, input, label, select, textarea'

/** The primary button, which pans a viewer, and the middle one, which pans wherever it is pressed. */
const PRIMARY = 0
const MIDDLE = 1

/**
 * Whether a press pans where a drag with the primary button already means something else — on a
 * canvas in edit mode, where it selects or moves (ADR "Diagrams Are Edited on Their Canvas"): the
 * middle button, the primary with Alt, or the primary while Space is held. Shift, Ctrl and Cmd are
 * not among them, because a press with any of those adds to the selection (`isAdditive`).
 */
export const isDeliberatePan = (press: Pick<MouseEvent, 'button' | 'altKey'>, spaceHeld: boolean): boolean =>
  press.button === MIDDLE || (press.button === PRIMARY && (press.altKey || spaceHeld))

/**
 * Press-and-drag panning over a viewport whose contents are also click-to-select: the press listener to put on
 * it, and how to let it go.
 *
 * The two gestures share the primary button, so the only thing separating them is travel. A press
 * that stays put is a click and reaches whatever it landed on; a press that moves pans the
 * viewport, and the click that mouseup would otherwise produce is swallowed so the thing under the
 * pointer is not also selected.
 *
 * The middle button pans too, as it does in every canvas tool; its press never produces a click, so
 * there is nothing to swallow, and holding its default back keeps the browser's autoscroll out of it.
 *
 * Both diagram viewports used to resolve the ambiguity the other way, by declining to pan at all
 * when the press landed on `[data-entity-id]` or `[data-conn-id]`. That made every model entity a
 * dead zone, and a diagram dense enough to need panning is one whose boxes cover most of the
 * viewport — so panning was unreachable exactly when it was wanted.
 */
export const panGesture = ({ tx, ty }: Pick<ViewTransform, 'tx' | 'ty'>) => {
  let pressed: { x: number; y: number; tx: number; ty: number } | null = null
  let panning = false

  const swallowClick = (event: MouseEvent) => {
    event.stopPropagation()
    event.preventDefault()
  }
  const disarmSwallow = () => window.removeEventListener('click', swallowClick, { capture: true })

  const onMouseMove = (event: MouseEvent) => {
    if (pressed === null) return
    const dx = event.clientX - pressed.x
    const dy = event.clientY - pressed.y
    if (!panning && !hasTravelled(pressed, event.clientX, event.clientY)) return
    panning = true
    // Anchored on where the press started rather than on where the threshold was crossed, so the
    // content tracks the pointer one-to-one instead of trailing it by the threshold distance.
    tx.value = pressed.tx + dx
    ty.value = pressed.ty + dy
  }

  const release = () => {
    pressed = null
    panning = false
    window.removeEventListener('mousemove', onMouseMove)
    window.removeEventListener('mouseup', onMouseUp)
  }

  function onMouseUp() {
    if (panning) {
      // Capture phase, so the click is stopped before the entity's own bubble-phase listener sees
      // it. `once` covers the ordinary case; the timeout covers a mouseup that no click follows,
      // which would otherwise leave this armed for the next, unrelated click. The click is
      // dispatched in the same task as the mouseup, so a macrotask hop is late enough to be sure.
      window.addEventListener('click', swallowClick, { capture: true, once: true })
      window.setTimeout(disarmSwallow, 0)
    }
    release()
  }

  const onMouseDown = (event: MouseEvent) => {
    if (event.button !== PRIMARY && event.button !== MIDDLE) return
    if (event.target instanceof Element && event.target.closest(NON_PANNABLE)) return
    // Stops the press selecting whatever label text is under the pointer as the diagram moves, and a
    // middle press starting the browser's autoscroll.
    event.preventDefault()
    pressed = { x: event.clientX, y: event.clientY, tx: tx.value, ty: ty.value }
    window.addEventListener('mousemove', onMouseMove)
    window.addEventListener('mouseup', onMouseUp)
  }

  return { onMouseDown, dispose: () => { release(); disarmSwallow() } }
}
