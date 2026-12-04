import { computed, type Ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { explorationFocus, relationsOfFocus } from '../lib/focusRelations'
import { neighbourRelationsShown, withNeighbourRelations } from '../lib/neighbourRelationsUrlState'

/**
 * Whether a graph exploration draws the relations between neighbours, and the relations it draws.
 *
 * Off by default: the explored nodes' relations are drawn, and those between two neighbours on
 * request. Where the surface does not offer the choice — a viewpoint's population is drawn whole —
 * every loaded relation is drawn. The rule itself is `lib/focusRelations`.
 *
 * The choice is the view's and is kept where the view's filter is: in its address
 * (`lib/neighbourRelationsUrlState`). A reload, the back button and a link sent to somebody all show
 * what was chosen, and a fresh exploration starts from the default. One `router.replace` that spreads
 * the query and keeps the hash, as `useGraphFacets` does, so neither drops the other's key.
 */
export const useNeighbourRelations = <E extends { readonly source: string; readonly target: string }>(input: {
  nodes: Ref<readonly { readonly id: string; readonly expanded: boolean }[]>
  edges: Ref<readonly E[]>
  rootId: Ref<string>
  offered: Readonly<Ref<boolean>>
}) => {
  const route = useRoute()
  const router = useRouter()
  const shown = computed(() => neighbourRelationsShown(route.query))
  const drawn = computed<readonly E[]>(() =>
    input.offered.value && !shown.value
      ? relationsOfFocus(input.edges.value, explorationFocus(input.rootId.value, input.nodes.value))
      : input.edges.value,
  )
  return {
    drawn,
    /** What the switch shows: whether it is offered, and whether it is on. */
    toggle: computed(() => ({ offered: input.offered.value, shown: shown.value })),
    show: (value: boolean): void => {
      void router.replace({ query: withNeighbourRelations(route.query, value), hash: route.hash })
    },
  }
}
