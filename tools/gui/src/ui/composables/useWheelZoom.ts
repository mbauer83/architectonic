import { onUnmounted, watch, type Ref } from 'vue'
import { type ViewTransform, wheelZoomListener } from '../lib/pictureWindow'

/**
 * Cursor-anchored wheel zoom over a viewport (`wheelZoomListener`), attached to whatever element the ref holds.
 */
export function useWheelZoom(
  containerRef: Readonly<Ref<HTMLElement | null>>,
  view: ViewTransform,
): void {
  const onWheel = wheelZoomListener(() => containerRef.value, view)
  // `immediate`, because the element is not always a template ref that arrives after setup — given
  // one already resolved, a watcher that only fires on change would never attach at all.
  watch(containerRef, (element, previous) => {
    previous?.removeEventListener('wheel', onWheel)
    element?.addEventListener('wheel', onWheel, { passive: false })
  }, { immediate: true })
  onUnmounted(() => containerRef.value?.removeEventListener('wheel', onWheel))
}
