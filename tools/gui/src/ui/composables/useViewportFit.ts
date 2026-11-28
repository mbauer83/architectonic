/**
 * A popup opened at a point on a canvas stays inside the window (sketch 03): moved left and up by what it would
 * overhang, never closer than 8 px to an edge — when it opens, when it moves, and again whenever it grows within
 * itself (a picker opening into a form, a list of matches arriving), or what it grew by lands out of reach.
 *
 * The one rule for the ArchiMate canvas's popover (`useCanvasPopover`) and a structure canvas's popups.
 */
import { nextTick, onBeforeUnmount, watch, type Ref } from 'vue'

/** The least room left between a popup and the window's edge. */
const MARGIN = 8

export interface ScreenPoint { readonly x: number; readonly y: number }

/** Where a popup `size` large, asked for at `at`, is placed so it lies inside a `room` large window. */
export const fittedAt = (
  at: ScreenPoint, size: { readonly width: number; readonly height: number },
  room: { readonly width: number; readonly height: number },
): ScreenPoint => ({
  x: Math.max(MARGIN, Math.min(at.x, room.width - size.width - MARGIN)),
  y: Math.max(MARGIN, Math.min(at.y, room.height - size.height - MARGIN)),
})

/** Keep the popup `pop` at `at` inside the window while `opened` says what is open, writing the fitted point back. */
export function useViewportFit(pop: Ref<HTMLElement | null>, at: Ref<ScreenPoint>, opened: () => unknown) {
  const fit = () => {
    const box = pop.value?.getBoundingClientRect()
    if (!box) return
    const placed = fittedAt(at.value, box, { width: window.innerWidth, height: window.innerHeight })
    if (placed.x !== at.value.x || placed.y !== at.value.y) at.value = placed
  }
  watch([opened, at], () => void nextTick(fit), { flush: 'post' })
  const grown = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(() => fit())
  watch(pop, (now, before) => {
    if (before) grown?.unobserve(before)
    if (now) grown?.observe(now)
  })
  onBeforeUnmount(() => grown?.disconnect())
}
