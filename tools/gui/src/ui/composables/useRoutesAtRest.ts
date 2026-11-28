/**
 * Routes taken once a picture is at rest, and kept only for the placement they were taken for.
 *
 * Routing a scene through the orthogonal router (`domain/layout/routing`) costs a frame or several —
 * about 150 ms for forty shapes and sixty lines — which a layout tweening or a shape being dragged
 * cannot pay on every frame. So the routes are taken once the placement has held still for
 * `AT_REST_MS`, and any movement retires them: until the next rest the caller draws its lines its own
 * cheap way. The graph canvas and the scratchpad both route this way.
 */
import { onBeforeUnmount, shallowRef, watch, type Ref } from 'vue'

/** How long a placement holds still before it is routed. */
const AT_REST_MS = 120

/**
 * *placement* says where everything is, as text; empty means nothing is to be routed. *route* routes
 * the placement as it is now. The answer is the routes for the placement on screen, or null while
 * they are not yet taken.
 */
export function useRoutesAtRest<K, V>(placement: Ref<string>, route: () => ReadonlyMap<K, V>) {
  const taken = shallowRef<{ readonly placement: string; readonly routes: ReadonlyMap<K, V> } | null>(null)
  let timer: ReturnType<typeof setTimeout> | undefined
  watch(placement, (now) => {
    clearTimeout(timer)
    if (!now) return
    timer = setTimeout(() => { taken.value = { placement: now, routes: route() } }, AT_REST_MS)
  }, { immediate: true })
  onBeforeUnmount(() => clearTimeout(timer))
  return (): ReadonlyMap<K, V> | null =>
    (taken.value && taken.value.placement === placement.value ? taken.value.routes : null)
}
