import { graphvizMapElements } from '../../lib/graphvizElementMapping'
import { registerElementMap, type DiagramElementMap, type DiagramMapContext } from '../../lib/diagramViewerExtensions'

/**
 * Mapping a rendered C4 diagram's SVG back to model entities.
 *
 * The renderer names each element after its **local id**, not the entity's `display_alias`, so the
 * generic matcher — which builds its map from `display_alias` — resolved nothing: clicking selected
 * nothing, and because `useDiagramSvgSelection` returns early on an empty node map, the drill-down
 * badges never rendered either.
 *
 * The traversal was never the problem. `resolveNodeAlias` already reads the `data-qualified-name`
 * attribute PlantUML emits (`<g class="entity" data-qualified-name="SS_platform_0">` — there are no
 * `<g id>` and no `<title>` elements in a C4 render at all). Only the keys were missing. So this
 * contributes keys and delegates everything else, which keeps the C4 naming rule here where the
 * diagram type lives rather than in the generic matcher.
 */

/** Mirrors `_alias_for` in `src/diagram_types/c4/_c4_types.py` — the renderer's own rule. */
export const c4ItemAlias = (itemType: string, localId: string, index: number): string => {
  const normalized = localId.replace(/[^A-Za-z0-9_]/g, '_')
  const prefix = itemType
    .replace(/-/g, '_')
    .split('_')
    .map((part) => part.slice(0, 1).toUpperCase())
    .join('') || 'C'
  return `${prefix}_${normalized}_${index}`
}

/** One item a view draws: its type, its local id, the model entity it is bound to (if any), and its alias. */
interface DrawnItem { readonly itemType: string, readonly localId: string, readonly entityId: string,
  readonly drawn: string }

/**
 * Every item in the payload, with the alias it is drawn under.
 *
 * `index` is the item's position **within its own type array**, not a global counter — a real render
 * carries `P_planner_0`, `P_cnc_1`, `P_tadmin_2` beside `SS_platform_0`, `SS_auth0_1`: two
 * independent 0-based sequences. `entity_id` is present where the read envelope re-hydrates it
 * from the canonical `bindings:` block, which is where the correspondence lives on disk.
 */
const drawnItems = (diagramEntities: Record<string, unknown> | undefined): DrawnItem[] =>
  Object.entries(diagramEntities ?? {}).flatMap(([itemType, value]) =>
    (itemType.startsWith('_') || !Array.isArray(value) ? [] : value.flatMap((raw: unknown, index): DrawnItem[] => {
      if (!raw || typeof raw !== 'object') return []
      const item = raw as Record<string, unknown>
      const localId = typeof item.id === 'string' ? item.id : ''
      if (!localId) return []
      const authored = typeof item.alias === 'string' && item.alias ? item.alias.replace(/-/g, '_') : ''
      const entityId = typeof item.entity_id === 'string' ? item.entity_id : ''
      return [{ itemType, localId, entityId, drawn: authored || c4ItemAlias(itemType, localId, index) }]
    })))

/**
 * `alias → artifact_id` for every item in the payload: a bound item's model entity, and an item bound to none —
 * a standalone view's — its own record, which the context lists under its local id as `display_alias`.
 */
export const c4AliasesFrom = (
  diagramEntities: Record<string, unknown> | undefined, entities: DiagramMapContext['entities'] = [],
): Map<string, string> => {
  const own = new Map(entities.map((entity) => [`${entity.artifact_type}/${entity.display_alias}`, entity.artifact_id]))
  return new Map(drawnItems(diagramEntities).flatMap(({ itemType, localId, entityId, drawn }): [string, string][] => {
    const id = entityId || own.get(`${itemType}/${localId}`)
    return id ? [[drawn, id]] : []
  }))
}

/**
 * A standalone view's relations name their ends by the items' local ids, which the picture does not: each end is
 * read under the alias its item is drawn under, so its line is found as a model relation's is.
 */
const drawnEnds = (ctx: DiagramMapContext): DiagramMapContext['connections'] => {
  const drawn = new Map(drawnItems(ctx.diagramEntities).filter((item) => !item.entityId)
    .map((item) => [item.localId, item.drawn]))
  return drawn.size === 0 ? ctx.connections : ctx.connections.map((connection) => ({
    ...connection,
    source_alias: drawn.get(connection.source_alias ?? '') ?? connection.source_alias,
    target_alias: drawn.get(connection.target_alias ?? '') ?? connection.target_alias,
  }))
}

export const c4MapElements = (svgRoot: SVGSVGElement, ctx: DiagramMapContext): DiagramElementMap =>
  graphvizMapElements(
    svgRoot, { ...ctx, connections: drawnEnds(ctx) }, c4AliasesFrom(ctx.diagramEntities, ctx.entities),
  )

/** The C4 views whose renderer names each element after its local id; the others follow PlantUML's names. */
const C4_LOCALLY_NAMED_TYPES = ['c4-system-context', 'c4-container', 'c4-component'] as const

/** Declare the C4 element maps: for the diagram page and for a portable file's reader alike. */
export const registerC4ElementMaps = (): void => {
  for (const diagramType of C4_LOCALLY_NAMED_TYPES) registerElementMap(diagramType, c4MapElements)
}
