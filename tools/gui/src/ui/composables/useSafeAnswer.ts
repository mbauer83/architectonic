/**
 * A question a canvas asks in a popup before or instead of a step (a counted deletion CC-B10, a choice CC-B11, a
 * refusal CC-B12): the safe answer takes the focus once the question is drawn, so `Enter` on arrival loses nothing,
 * and `Esc` gives that answer without reaching the canvas behind it. The edit bar's own questions do the same through
 * `EditBarQuestion`.
 */
import { nextTick, onMounted } from 'vue'

/**
 * Focus `safe()` once mounted; the returned handler, bound to the popup's `keydown`, answers `Esc` with `answer`.
 */
export function useSafeAnswer(safe: () => HTMLElement | null, answer: () => void): (event: KeyboardEvent) => void {
  onMounted(async () => {
    await nextTick()
    safe()?.focus()
  })
  return (event: KeyboardEvent) => {
    if (event.key !== 'Escape') return
    event.stopPropagation()
    answer()
  }
}
