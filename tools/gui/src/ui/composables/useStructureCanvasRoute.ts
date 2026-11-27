/**
 * Whether a diagram's page edits its content by its type's declared structure (canvas stage 3): asked for by
 * `?canvas=edit`, for a diagram of this engagement whose type the arranging canvas does not draw. Until each type's
 * own canvas reads its picture (stages 4a–4c), the type's editor page stays what *Edit* opens.
 */
import { computed, type Ref } from 'vue'
import type { RouteLocationNormalizedLoaded, Router } from 'vue-router'

export function useStructureCanvasRoute(
  route: RouteLocationNormalizedLoaded, router: Router, arranges: Readonly<Ref<boolean>>,
  detail: Readonly<Ref<{ readonly is_global: boolean } | null>>,
) {
  const active = computed(() =>
    route.query.canvas === 'edit' && !arranges.value && detail.value !== null && !detail.value.is_global)
  const leave = () => void router.replace({ query: { ...route.query, canvas: undefined } })
  return { active, leave }
}
