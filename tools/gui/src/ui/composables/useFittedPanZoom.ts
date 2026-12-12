import { computed, nextTick, onUnmounted, ref, watch, type Ref } from 'vue'
import { usePanTranslateStyle } from './usePanCanvasStyle'
import { usePanGesture } from './usePanGesture'
import { useWheelZoom, zoomAbout } from './useWheelZoom'
import type { ReadingView } from '../../domain/diagramReading'
import type { Extent, Point } from '../../domain/layout/geometry'
import { motionAllowed } from '../lib/motionPreference'
import { drawingExtentOf, topLeftBoxOf } from '../lib/svgExtent'
import {
  type Framing, LARGE_BELOW, openingFramingOf, wholeFramingOf, wholeScaleOf,
} from '../lib/viewportFraming'

/**
 * Fit-to-viewport framing for a rendered SVG inside `containerRef`, with `svgContainer` pointing at
 * the wrapper the SVG itself is mounted into (so `fitDiagramToViewport` can measure its content
 * bbox/viewBox), plus a ResizeObserver that keeps re-fitting until the reader has moved the view
 * themselves. The two gestures — `usePanGesture`, `useWheelZoom` — are shared with `usePanZoom`.
 *
 * What remains distinct from that simpler composable is only the framing: it resets to
 * scale=1/translate=0 and measures nothing, which is all `PreviewViewport.vue` needs. Keeping the
 * two apart is what stops fit-to-content becoming a second mode of one composable, switched by a
 * flag — the gestures they genuinely share now live in one place instead.
 */
/** How long a glide to another part of the picture takes. */
const GLIDE_MS = 340
/** The scale a part of the picture is shown at when it is gone to: its text at a size that reads. */
const READABLE = 0.7

export function useFittedPanZoom(
  containerRef: Ref<HTMLElement | null>, svgContainer: Ref<HTMLElement | null>,
  fullscreen?: Readonly<Ref<boolean>>,
) {
  const scale = ref(1)
  const tx = ref(0)
  const ty = ref(0)
  const fitScale = ref(1)
  const fitTx = ref(0)
  const fitTy = ref(0)
  /** The scale the whole picture fits the window at; below `LARGE_BELOW` the diagram is large (Q19, Q22). */
  const wholeScale = ref(1)
  const large = computed(() => wholeScale.value < LARGE_BELOW)
  let resizeObserver: ResizeObserver | null = null
  const { onMouseDown } = usePanGesture(tx, ty)
  // Out as far as the whole picture, however large it is.
  const transform = { scale, tx, ty, least: () => wholeScale.value }
  useWheelZoom(containerRef, transform)

  const { canvasStyle } = usePanTranslateStyle(tx, ty)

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
    const svgEl = svgContainer.value?.querySelector('svg') as SVGSVGElement | null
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
   *
   * Without it the SVG kept its size in pixels over a larger extent: every move beyond the picture's edge drew
   * the whole picture smaller while the zoom still read the same, and the window's own reckoning — what the
   * overview shows, where a shape is revealed — no longer matched what was drawn.
   */
  const heldAtScale = () => {
    const viewBox = (svgContainer.value?.querySelector('svg') as SVGSVGElement | null)?.viewBox?.baseVal
    if (!viewBox || viewBox.width <= 0 || viewBox.height <= 0) return
    if (sizedFrom) {
      tx.value += (viewBox.x - sizedFrom.x) * scale.value
      ty.value += (viewBox.y - sizedFrom.y) * scale.value
    }
    sizeSvgToScale()
  }
  // Only a change to the extent of the picture already there: a new picture arrives as a new element, and is
  // framed by whoever mounted it.
  const extentObserver = new MutationObserver((records) => {
    const picture = svgContainer.value?.querySelector('svg')
    if (records.some((record) => record.target === picture)) heldAtScale()
  })
  watch(svgContainer, (element) => {
    extentObserver.disconnect()
    if (element) extentObserver.observe(element, { subtree: true, attributes: true, attributeFilter: ['viewBox'] })
  }, { immediate: true })

  // Every zoom is a resize of the SVG. Watched rather than done at the two call sites, so a future
  // third way of changing the scale cannot forget it.
  watch(scale, sizeSvgToScale)
  const isTransformed = computed(() =>
    Math.abs(scale.value - fitScale.value) > 0.001
    || Math.abs(tx.value - fitTx.value) > 0.5
    || Math.abs(ty.value - fitTy.value) > 0.5,
  )

  /** The window's size, and the extent of what the picture draws: what every framing is reckoned from. */
  const framingInputs = (): { window: DOMRect; content: Extent; svg: SVGSVGElement } | null => {
    const svg = svgContainer.value?.querySelector('svg') as SVGSVGElement | null
    const window = containerRef.value?.getBoundingClientRect()
    const content = svg && drawingExtentOf(svg)
    return svg && window && content ? { window, content, svg } : null
  }

  const apply = (framing: Framing) => {
    scale.value = framing.scale
    tx.value = framing.tx
    ty.value = framing.ty
    // Applied here as well as by the watcher above: a re-render arrives as a *new* SVG element at its
    // natural size, and if the scale happens to be unchanged the watcher never fires.
    sizeSvgToScale()
  }

  /**
   * Reckon the framing the picture opens in (`openingFramingOf`) — the one *Reset view* returns to — and
   * show it; or, asked to *keep* the window, leave the window as it is and only size the picture to it.
   */
  const framed = async (keep: boolean) => {
    const held: Framing = { scale: scale.value, tx: tx.value, ty: ty.value }
    await nextTick()
    const inputs = framingInputs()
    if (!inputs) return
    wholeScale.value = wholeScaleOf(inputs.content, inputs.window)
    // Only a large picture opens on its top-left box, and only it is searched for one.
    const corner = large.value ? topLeftBoxOf(inputs.svg, inputs.content) ?? undefined : undefined
    const framing = openingFramingOf(inputs.content, inputs.window, corner)
    if (!framing) return
    fitScale.value = framing.scale
    fitTx.value = framing.tx
    fitTy.value = framing.ty
    apply(keep ? held : framing)
  }

  /** Frame the picture as it opens (`openingFramingOf`): the framing *Reset view* returns to. */
  const fitDiagramToViewport = () => framed(false)

  /**
   * Frame a picture that has just arrived. One *drawn again* over the picture that was on screen — the page
   * read its diagram again after a write, or the reader changed how it is drawn — leaves a window the reader
   * has moved where it is, at the zoom it has; a window still at the opening framing is framed again, since
   * the picture may have grown. Either way *Reset view* returns to the framing of the picture now drawn.
   *
   * Framing it afresh every time put the reader back at the opening framing whenever anyone wrote anything
   * that changed the picture: the zoom, the place, and with them the overview, which shows only while part
   * of the picture is outside the window.
   */
  const framePicture = (drawnAgain: boolean) => framed(drawnAgain && isTransformed.value)

  // Entering or leaving fullscreen (`useFullscreen`) is a framing request: re-fit even when the view has been
  // transformed, since the whole point of the gesture is to see the picture against the new space.
  if (fullscreen) watch(fullscreen, () => { void fitDiagramToViewport() })

  /** The whole picture in the window, however small that makes it: the `0` key and *Fit the diagram*. */
  const fitWhole = () => {
    const inputs = framingInputs()
    const framing = inputs && wholeFramingOf(inputs.content, inputs.window)
    if (framing) apply(framing)
  }

  const resetView = () => {
    scale.value = fitScale.value
    tx.value = fitTx.value
    ty.value = fitTy.value
  }

  /** Where the picture's own origin sits in the SVG: what a picture point is measured from on screen. */
  const pictureOrigin = (): { x: number; y: number } => {
    const viewBox = (svgContainer.value?.querySelector('svg') as SVGSVGElement | null)?.viewBox?.baseVal
    return { x: viewBox?.x ?? 0, y: viewBox?.y ?? 0 }
  }

  /** The window as a reading names it: the picture point at its centre, and the zoom in percent. */
  const windowView = (): ReadingView | null => {
    const rect = containerRef.value?.getBoundingClientRect()
    if (!rect || rect.width <= 0) return null
    const origin = pictureOrigin()
    return {
      x: origin.x + (rect.width / 2 - tx.value) / scale.value,
      y: origin.y + (rect.height / 2 - ty.value) / scale.value,
      percent: scale.value * 100,
    }
  }

  /** Show the window a reading names: its centre point in the middle, at its zoom. */
  const showView = (view: ReadingView) => {
    const rect = containerRef.value?.getBoundingClientRect()
    if (!rect || rect.width <= 0 || view.percent <= 0) return
    const origin = pictureOrigin()
    scale.value = view.percent / 100
    tx.value = rect.width / 2 - (view.x - origin.x) * scale.value
    ty.value = rect.height / 2 - (view.y - origin.y) * scale.value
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
  const glide = (view: ReadingView, ms = GLIDE_MS) => {
    const from = windowView()
    stopGliding()
    if (!from || !motionAllowed()) { showView(view); return }
    const start = performance.now()
    const step = (now: number) => {
      const t = Math.min(1, (now - start) / ms)
      const eased = t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2
      showView({
        x: from.x + (view.x - from.x) * eased,
        y: from.y + (view.y - from.y) * eased,
        // The zoom travels evenly in ratio, not in percent, so zooming in reads as smooth as zooming out.
        percent: from.percent * (view.percent / from.percent) ** eased,
      })
      gliding = t < 1 ? requestAnimationFrame(step) : 0
    }
    gliding = requestAnimationFrame(step)
  }

  /** A part of the picture's centre, and the scale at which it just fits the window inside *padding*. */
  const fitting = (extent: Extent, padding: number): { x: number; y: number; fits: number } | null => {
    const rect = containerRef.value?.getBoundingClientRect()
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
    const rect = containerRef.value?.getBoundingClientRect()
    if (rect) zoomAbout(transform, factor, { x: rect.width / 2, y: rect.height / 2 })
  }

  /** Move the window by a fraction of its own size: an arrow with nothing to move pans by a fifth (02·9). */
  const panBy = (across: number, down: number) => {
    const rect = containerRef.value?.getBoundingClientRect()
    if (!rect) return
    tx.value -= across * rect.width
    ty.value -= down * rect.height
  }

  /** Move the window by the least that brings a part of the picture *margin* pixels inside it. */
  const reveal = (extent: Extent, margin = 32) => {
    const rect = containerRef.value?.getBoundingClientRect()
    if (!rect) return
    const origin = pictureOrigin()
    const shift = (low: number, high: number, size: number): number =>
      (low < margin ? margin - low : high > size - margin ? Math.max(size - margin - high, margin - low) : 0)
    const left = tx.value + (extent.left - origin.x) * scale.value
    const top = ty.value + (extent.top - origin.y) * scale.value
    tx.value += shift(left, left + (extent.right - extent.left) * scale.value, rect.width)
    ty.value += shift(top, top + (extent.bottom - extent.top) * scale.value, rect.height)
  }

  watch(containerRef, (el) => {
    resizeObserver?.disconnect()
    resizeObserver = null
    if (!el) return
    resizeObserver = new ResizeObserver(() => {
      if (!isTransformed.value) void fitDiagramToViewport()
    })
    resizeObserver.observe(el)
  })

  onUnmounted(() => { resizeObserver?.disconnect(); extentObserver.disconnect(); stopGliding() })

  return {
    scale, tx, ty, fitScale, large, canvasStyle, isTransformed, onMouseDown, resetView, fitDiagramToViewport, fitWhole,
    framePicture,
    windowView, showView, glide, goTo, frame, reveal, toWindow, windowExtent, zoomBy, panBy,
  }
}
