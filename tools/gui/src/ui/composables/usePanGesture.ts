import { onUnmounted, type Ref } from 'vue'
import { panGesture } from '../lib/pressGestures'

/**
 * Press-and-drag panning over a viewport whose contents are also click-to-select (`panGesture`), let go of
 * when the component that asked for it is unmounted.
 *
 * `tx`/`ty` are the caller's own translation refs rather than state returned from here: both
 * callers already compute a transform from them, and the reset/fit paths write them directly.
 */
export function usePanGesture(tx: Ref<number>, ty: Ref<number>) {
  const { onMouseDown, dispose } = panGesture({ tx, ty })
  onUnmounted(dispose)
  return { onMouseDown }
}
