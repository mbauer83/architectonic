import type { LocationQuery, LocationQueryRaw } from 'vue-router'

/**
 * Whether a graph exploration draws the relations between neighbours, as the view's address says it.
 *
 * One key, `?neighbours=shown`. The default — left out — is the ABSENCE of the key, as `?hide=` treats
 * an unfiltered graph (`graphFacetUrlState`), so an exploration somebody opens fresh starts uncluttered
 * and one somebody was sent shows what its sender saw. Per view because it is the view's address: each
 * exploration, architecture or assurance, carries its own.
 *
 * Written and read here together, and tested as a pair. Any other value reads as the default: a link
 * is typed and pasted by people, and a switch has no third state to refuse them with.
 */
export const NEIGHBOURS_KEY = 'neighbours'
const SHOWN = 'shown'

/** Whether the address asks for the relations between neighbours. */
export const neighbourRelationsShown = (query: LocationQuery): boolean => query[NEIGHBOURS_KEY] === SHOWN

/** The query with the choice written in, every other key kept. */
export const withNeighbourRelations = (query: LocationQuery, shown: boolean): LocationQueryRaw => {
  const merged: LocationQueryRaw = { ...query }
  delete merged[NEIGHBOURS_KEY]
  if (shown) merged[NEIGHBOURS_KEY] = SHOWN
  return merged
}
