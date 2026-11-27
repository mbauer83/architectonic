/**
 * The edit canvas's zoom (owner, 2026-11-27): the picture fits the width beside the panels to begin with, never
 * drawn larger than it is; the view mode's zoom cluster (− % + ⊙) and its keys (`+`, `−`, `0`) enlarge or shrink it
 * from there, and ⊙ fits it again. It is a `ViewportZoom`, so the cluster is the view mode's own; a zoom holds across
 * the redraw every step makes, as a scale of the picture's own size.
 *
 * The picture is scrolled rather than panned here, since a drag on it is an edit; the overlays are placed from the
 * picture as drawn, so each change of size is followed by `remeasured`, once the picture has been drawn at it.
 */
import { computed, nextTick, ref, watch, type Ref } from 'vue'
import type { ViewportZoom } from '../components/viewportZoom'
import { useElementSize } from './useElementSize'

/** The padding the picture is drawn inside, on each side. */
const PAD = 8
const LEAST = 0.2
const MOST = 4

/** A picture's own width, in its own units: what its `viewBox` says. */
const ownWidth = (svg: Element | null | undefined): number =>
  Number(svg?.getAttribute('viewBox')?.trim().split(/[\s,]+/)[2]) || 0

/** The scale at which a picture `own` wide fits `room`, never above its own size. */
export const fittingScale = (own: number, room: number): number =>
  (own > 0 && room > 0 ? Math.min(1, room / own) : 1)

export interface CanvasZoom extends ViewportZoom {
  /** The picture's width while zoomed; null while it fits. */
  readonly width: Readonly<Ref<string | null>>
}

export function useCanvasZoom(
  stage: Readonly<Ref<HTMLElement | null>>, drawn: () => string | null, remeasured: () => void,
): CanvasZoom {
  const own = ref(0)
  const chosen = ref<number | null>(null)
  const { width: room } = useElementSize(() => stage.value)
  const fitted = computed(() => fittingScale(own.value, room.value - 2 * PAD))
  const scale = computed(() => chosen.value ?? fitted.value)

  watch(drawn, async () => {
    await nextTick()
    own.value = ownWidth(stage.value?.querySelector('svg'))
  }, { immediate: true })
  watch(scale, async () => {
    await nextTick()
    remeasured()
  })

  const zoomBy = (factor: number) => {
    chosen.value = Math.min(MOST, Math.max(LEAST, scale.value * factor))
  }
  const fitWhole = () => { chosen.value = null }
  return {
    scale, zoomBy, fitWhole, resetView: fitWhole,
    width: computed(() => (chosen.value === null ? null : `${own.value * chosen.value}px`)),
  }
}
