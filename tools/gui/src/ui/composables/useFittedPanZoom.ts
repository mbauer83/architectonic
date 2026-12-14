import { computed, nextTick, onUnmounted, ref, watch, type Ref } from 'vue'
import { usePanTranslateStyle } from './usePanCanvasStyle'
import { usePanGesture } from './usePanGesture'
import { useWheelZoom } from './useWheelZoom'
import { pictureWindow } from '../lib/pictureWindow'
import { type Framing, LARGE_BELOW } from '../lib/viewportFraming'

/**
 * The diagram page's window onto its picture (`pictureWindow`, which a portable file's reader shares), held in
 * Vue refs: fit-to-viewport framing for a rendered SVG inside `containerRef`, with `svgContainer` pointing at
 * the wrapper the SVG itself is mounted into (so `fitDiagramToViewport` can measure its content
 * bbox/viewBox), plus a ResizeObserver that keeps re-fitting until the reader has moved the view
 * themselves. The two gestures — `usePanGesture`, `useWheelZoom` — are shared with `usePanZoom`.
 *
 * What remains distinct from that simpler composable is only the framing: it resets to
 * scale=1/translate=0 and measures nothing, which is all `PreviewViewport.vue` needs. Keeping the
 * two apart is what stops fit-to-content becoming a second mode of one composable, switched by a
 * flag — the gestures they genuinely share now live in one place instead.
 */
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

  const picture = pictureWindow(transform, {
    container: () => containerRef.value,
    picture: () => svgContainer.value?.querySelector('svg') as SVGSVGElement | null,
  })
  const { sizeSvgToScale, heldAtScale, opening, apply, stopGliding } = picture

  // Only a change to the extent of the picture already there: a new picture arrives as a new element, and is
  // framed by whoever mounted it.
  const extentObserver = new MutationObserver((records) => {
    const drawn = svgContainer.value?.querySelector('svg')
    if (records.some((record) => record.target === drawn)) heldAtScale()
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

  /**
   * Reckon the framing the picture opens in (`openingFramingOf`) — the one *Reset view* returns to — and
   * show it; or, asked to *keep* the window, leave the window as it is and only size the picture to it.
   */
  const framed = async (keep: boolean) => {
    const held: Framing = { scale: scale.value, tx: tx.value, ty: ty.value }
    await nextTick()
    const opened = opening()
    if (!opened) return
    const { framing, whole } = opened
    wholeScale.value = whole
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

  const resetView = () => {
    scale.value = fitScale.value
    tx.value = fitTx.value
    ty.value = fitTy.value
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

  const { fitWhole, windowView, showView, glide, goTo, frame, reveal, toWindow, windowExtent, zoomBy, panBy } = picture
  return {
    scale, tx, ty, fitScale, large, canvasStyle, isTransformed, onMouseDown, resetView, fitDiagramToViewport, fitWhole,
    framePicture,
    windowView, showView, glide, goTo, frame, reveal, toWindow, windowExtent, zoomBy, panBy,
  }
}
