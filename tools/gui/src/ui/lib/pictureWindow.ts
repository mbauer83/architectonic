/**
 * A window onto a rendered picture: its zoom and pan, the gestures that move it, and the framings it is moved to.
 *
 * Framework-free, so one window serves the diagram page (`useFittedPanZoom`, `usePanGesture`, `useWheelZoom`, which
 * hold its numbers in Vue refs and add what a page needs around them) and a portable file's reader, which carries
 * one script without Vue and holds the same numbers in plain boxes. A ref is such a box: whatever holds the
 * numbers, the arithmetic, the gestures and the framings are these.
 */
import type { ReadingView } from '../../domain/diagramReading'
import type { Extent, Point } from '../../domain/layout/geometry'
import { motionAllowed } from './motionPreference'
import { drawingExtentOf, topLeftBoxOf } from './svgExtent'
import { type Framing, LARGE_BELOW, openingFramingOf, wholeFramingOf, wholeScaleOf } from './viewportFraming'

/** A number the window holds, read and written the way a Vue ref is. */
export interface Held { value: number }

/** The three numbers a window is made of: the scale, and where the picture's origin sits in it. */
export interface ViewTransform {
  scale: Held
  tx: Held
  ty: Held
  /**
   * The least scale this view may be zoomed out to, where it may go below `MIN_SCALE`: a picture whose
   * whole fits the window only at a smaller scale must still be reachable whole, and zoomed in from there
   * a step at a time rather than in one jump to the floor.
   */
  least?: () => number
}

/** How far one wheel notch moves the scale, and the range it may not leave. */
const ZOOM_STEP = 1.15
const MIN_SCALE = 0.2
const MAX_SCALE = 8

/** How far one press of − or + in the zoom cluster zooms (sketch 01·1). */
export const BUTTON_STEP = 1.25
/** How far one press of the `+` or `−` key zooms. */
export const KEY_STEP = 1.2

/**
 * Zoom *view* by *factor*, keeping the point *at* (pixels from the viewport's top left) where it is;
 * never past the range the scale may not leave.
 */
export const zoomAbout = (
  { scale, tx, ty, least }: ViewTransform, factor: number, at: { x: number; y: number },
): void => {
  const next = Math.min(MAX_SCALE, Math.max(Math.min(MIN_SCALE, least?.() ?? MIN_SCALE), scale.value * factor))
  const ratio = next / scale.value
  tx.value = at.x * (1 - ratio) + tx.value * ratio
  ty.value = at.y * (1 - ratio) + ty.value * ratio
  scale.value = next
}

/** The nearest thing between *target* and *container* that scrolls, if any. */
const scrollableUnderPointer = (target: EventTarget | null, container: HTMLElement): boolean => {
  let element = target instanceof Element ? target : null
  while (element !== null && element !== container) {
    const overflow = window.getComputedStyle(element).overflowY
    // Both halves matter: an `auto` container with nothing to scroll is not scrolling, and letting
    // it swallow the wheel would make the diagram unzoomable wherever such a panel sits.
    if ((overflow === 'auto' || overflow === 'scroll') && element.scrollHeight > element.clientHeight) {
      return true
    }
    element = element.parentElement
  }
  return false
}

/**
 * Cursor-anchored wheel zoom over a viewport: the listener to put on it, non-passive, so the page does not
 * scroll while the picture zooms. A trackpad's pinch arrives as a wheel too.
 *
 * Anchored means the point under the cursor stays under the cursor: the translation is corrected by
 * the same ratio the scale moved by, so zooming reads as approaching the thing being pointed at
 * rather than as the picture sliding away from it.
 *
 * **A wheel over something that scrolls belongs to that thing.** In fullscreen the companion sidebar is
 * teleported *inside* the viewport — so a reader scrolling a list of twenty entities was zooming the diagram
 * instead, with the list refusing to move. The rule is stated as a property of the element under the pointer
 * rather than as a list of components to exclude: any scrollable ancestor between the target and the viewport
 * keeps its own wheel.
 */
export const wheelZoomListener = (container: () => HTMLElement | null, view: ViewTransform) =>
  (event: WheelEvent): void => {
    const element = container()
    if (element === null) return
    // Returned *without* `preventDefault`, so the scrollable element receives the wheel it was given.
    if (scrollableUnderPointer(event.target, element)) return
    event.preventDefault()
    const rect = element.getBoundingClientRect()
    zoomAbout(view, event.deltaY < 0 ? ZOOM_STEP : 1 / ZOOM_STEP,
      { x: event.clientX - rect.left, y: event.clientY - rect.top })
  }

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

/** How long a glide to another part of the picture takes. */
const GLIDE_MS = 340
/** The scale a part of the picture is shown at when it is gone to: its text at a size that reads. */
const READABLE = 0.7

/** Where a window's picture is: the viewport, and the SVG inside it. */
export interface WindowParts {
  readonly container: () => HTMLElement | null
  readonly picture: () => SVGSVGElement | null
}

/**
 * The framings and moves of a window onto *parts*, over the numbers *view* holds. The SVG carries the scale as
 * its own size (`sizeSvgToScale`); the caller puts the translation on whatever holds it, and sizes the picture
 * again whenever the scale changes.
 */
export const pictureWindow = (view: ViewTransform, parts: WindowParts) => {
  const { scale, tx, ty } = view

  /** Where the picture's own origin was when the SVG was last sized: what a change of its extent is measured from. */
  let sizedFrom: Point | null = null

  /**
   * Put the scale on the SVG's own `width`/`height` rather than in the wrapper's transform.
   *
   * An SVG owns its size, and giving it one makes the browser lay the text out at the final size. A
   * scaled wrapper instead rasterises a scaled layer, which is blurry at best — and on a large diagram
   * at a small fit scale it left every element label unpainted until a pointer movement invalidated
   * the layer. The boxes, the diagram title and the grouping headings drew; the labels inside the
   * elements did not, because they are the bulk of the text runs.
   *
   * Both dimensions come from the one scale, so the aspect ratio is unchanged — which matters because
   * PlantUML emits `preserveAspectRatio="none"`, and sizing the two independently would distort.
   */
  const sizeSvgToScale = () => {
    const svgEl = parts.picture()
    const viewBox = svgEl?.viewBox?.baseVal
    if (!svgEl || !viewBox || viewBox.width <= 0 || viewBox.height <= 0) return
    sizedFrom = { x: viewBox.x, y: viewBox.y }
    const width = Math.round(viewBox.width * scale.value)
    const height = Math.round(viewBox.height * scale.value)
    svgEl.setAttribute('width', `${width}px`)
    svgEl.setAttribute('height', `${height}px`)
    // PlantUML also states the size inline, and an inline style beats the attributes.
    svgEl.style.width = `${width}px`
    svgEl.style.height = `${height}px`
    // And no cap of the canvas's own may shrink it below that: the edit canvas states a `max-height`
    // for use outside a viewport, and here it drew the picture smaller than the scale every window
    // reading (the overview, framing, revealing) reckons with.
    svgEl.style.maxWidth = 'none'
    svgEl.style.maxHeight = 'none'
  }

  /**
   * The picture changed its own extent under the window — the edit canvas grows its view to take in a shape
   * moved beyond it. The SVG is sized again at the scale it has, and the window is moved by as much as the
   * picture's origin moved, so everything stays where it is on screen at the size it was.
   */
  const heldAtScale = () => {
    const viewBox = parts.picture()?.viewBox?.baseVal
    if (!viewBox || viewBox.width <= 0 || viewBox.height <= 0) return
    if (sizedFrom) {
      tx.value += (viewBox.x - sizedFrom.x) * scale.value
      ty.value += (viewBox.y - sizedFrom.y) * scale.value
    }
    sizeSvgToScale()
  }

  /** The window's size, and the extent of what the picture draws: what every framing is reckoned from. */
  const framingInputs = (): { window: DOMRect; content: Extent; svg: SVGSVGElement } | null => {
    const svg = parts.picture()
    const window = parts.container()?.getBoundingClientRect()
    const content = svg && drawingExtentOf(svg)
    return svg && window && content ? { window, content, svg } : null
  }

  const apply = (framing: Framing) => {
    scale.value = framing.scale
    tx.value = framing.tx
    ty.value = framing.ty
    // Applied here as well as on every change of scale: a re-render arrives as a *new* SVG element at its
    // natural size, and if the scale happens to be unchanged nothing else would size it.
    sizeSvgToScale()
  }

  /**
   * The framing the picture opens in (`openingFramingOf`), and the scale its whole fits the window at; null where
   * the picture cannot be measured. Only a large picture opens on its top-left box, and only it is searched for one.
   */
  const opening = (): { framing: Framing; whole: number } | null => {
    const inputs = framingInputs()
    if (!inputs) return null
    const whole = wholeScaleOf(inputs.content, inputs.window)
    const corner = whole < LARGE_BELOW ? topLeftBoxOf(inputs.svg, inputs.content) ?? undefined : undefined
    const framing = openingFramingOf(inputs.content, inputs.window, corner)
    return framing ? { framing, whole } : null
  }

  /** The whole picture in the window, however small that makes it: the `0` key and *Fit the diagram*. */
  const fitWhole = () => {
    const inputs = framingInputs()
    const framing = inputs && wholeFramingOf(inputs.content, inputs.window)
    if (framing) apply(framing)
  }

  /** Where the picture's own origin sits in the SVG: what a picture point is measured from on screen. */
  const pictureOrigin = (): { x: number; y: number } => {
    const viewBox = parts.picture()?.viewBox?.baseVal
    return { x: viewBox?.x ?? 0, y: viewBox?.y ?? 0 }
  }

  /** The window as a reading names it: the picture point at its centre, and the zoom in percent. */
  const windowView = (): ReadingView | null => {
    const rect = parts.container()?.getBoundingClientRect()
    if (!rect || rect.width <= 0) return null
    const origin = pictureOrigin()
    return {
      x: origin.x + (rect.width / 2 - tx.value) / scale.value,
      y: origin.y + (rect.height / 2 - ty.value) / scale.value,
      percent: scale.value * 100,
    }
  }

  /** Show the window a reading names: its centre point in the middle, at its zoom. */
  const showView = (shown: ReadingView) => {
    const rect = parts.container()?.getBoundingClientRect()
    if (!rect || rect.width <= 0 || shown.percent <= 0) return
    const origin = pictureOrigin()
    scale.value = shown.percent / 100
    tx.value = rect.width / 2 - (shown.x - origin.x) * scale.value
    ty.value = rect.height / 2 - (shown.y - origin.y) * scale.value
  }

  /** A picture point's place in the window, in pixels from the window's top left. */
  const toWindow = (point: Point): Point => {
    const origin = pictureOrigin()
    return { x: tx.value + (point.x - origin.x) * scale.value, y: ty.value + (point.y - origin.y) * scale.value }
  }

  /** The part of the picture a window of *width* × *height* pixels shows. */
  const windowExtent = (width: number, height: number): Extent => {
    const origin = pictureOrigin()
    const left = origin.x - tx.value / scale.value
    const top = origin.y - ty.value / scale.value
    return { left, top, right: left + width / scale.value, bottom: top + height / scale.value }
  }

  /**
   * Move the window to the one a reading names, travelling there over a third of a second so the
   * reader sees where it went; at once where motion is not allowed. A later move replaces this one.
   */
  let gliding = 0
  const stopGliding = () => { if (gliding) cancelAnimationFrame(gliding); gliding = 0 }
  const glide = (to: ReadingView, ms = GLIDE_MS) => {
    const from = windowView()
    stopGliding()
    if (!from || !motionAllowed()) { showView(to); return }
    const start = performance.now()
    const step = (now: number) => {
      const t = Math.min(1, (now - start) / ms)
      const eased = t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2
      showView({
        x: from.x + (to.x - from.x) * eased,
        y: from.y + (to.y - from.y) * eased,
        // The zoom travels evenly in ratio, not in percent, so zooming in reads as smooth as zooming out.
        percent: from.percent * (to.percent / from.percent) ** eased,
      })
      gliding = t < 1 ? requestAnimationFrame(step) : 0
    }
    gliding = requestAnimationFrame(step)
  }

  /** A part of the picture's centre, and the scale at which it just fits the window inside *padding*. */
  const fitting = (extent: Extent, padding: number): { x: number; y: number; fits: number } | null => {
    const rect = parts.container()?.getBoundingClientRect()
    const width = extent.right - extent.left
    const height = extent.bottom - extent.top
    if (!rect || width <= 0 || height <= 0) return null
    const fits = Math.min((rect.width - padding * 2) / width, (rect.height - padding * 2) / height)
    return { x: extent.left + width / 2, y: extent.top + height / 2, fits: Math.max(fits, 0.05) }
  }

  /** Fit the window to a part of the picture, never closer than its natural size. */
  const frame = (extent: Extent, padding = 40) => {
    const at = fitting(extent, padding)
    if (at) showView({ x: at.x, y: at.y, percent: Math.min(at.fits, 1) * 100 })
  }

  /**
   * Glide to a part of the picture and show it at a size it can be read at: never smaller than
   * `READABLE`, closer only if the window already was, and farther only as far as the part needs to fit.
   */
  const goTo = (extent: Extent, padding = 40) => {
    const at = fitting(extent, padding)
    if (at) glide({ x: at.x, y: at.y, percent: Math.min(Math.max(scale.value, READABLE), at.fits) * 100 })
  }

  /** The zoom cluster's and the keys' zoom (01·1): by *factor*, about the window's centre. */
  const zoomBy = (factor: number) => {
    const rect = parts.container()?.getBoundingClientRect()
    if (rect) zoomAbout(view, factor, { x: rect.width / 2, y: rect.height / 2 })
  }

  /** Move the window by a fraction of its own size: an arrow with nothing to move pans by a fifth (02·9). */
  const panBy = (across: number, down: number) => {
    const rect = parts.container()?.getBoundingClientRect()
    if (!rect) return
    tx.value -= across * rect.width
    ty.value -= down * rect.height
  }

  /** Move the window by the least that brings a part of the picture *margin* pixels inside it. */
  const reveal = (extent: Extent, margin = 32) => {
    const rect = parts.container()?.getBoundingClientRect()
    if (!rect) return
    const origin = pictureOrigin()
    const shift = (low: number, high: number, size: number): number =>
      (low < margin ? margin - low : high > size - margin ? Math.max(size - margin - high, margin - low) : 0)
    const left = tx.value + (extent.left - origin.x) * scale.value
    const top = ty.value + (extent.top - origin.y) * scale.value
    tx.value += shift(left, left + (extent.right - extent.left) * scale.value, rect.width)
    ty.value += shift(top, top + (extent.bottom - extent.top) * scale.value, rect.height)
  }

  return {
    sizeSvgToScale, heldAtScale, opening, apply, fitWhole, windowView, showView, toWindow, windowExtent,
    glide, stopGliding, frame, goTo, zoomBy, panBy, reveal,
  }
}
