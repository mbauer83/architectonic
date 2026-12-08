/**
 * How a rendered picture names what it draws: the aliases a model element is drawn under, and the pair of
 * aliases a drawn relation joins. Read by every element map (`graphvizElementMapping` and the types built
 * on it), on the diagram page and in a portable file's reader alike.
 */
import type { DiagramConnection, DiagramContextEntity } from '../../domain'

/**
 * Build alias→artifactId map for SVG interactivity.
 *
 * Stores the raw alias, a PlantUML-safe variant (non-alphanumeric chars → '_'), and that
 * variant with a leading '_'. The leading-'_' form mirrors the class-diagram renderer's
 * `_safe_alias` ('_' + sanitised id), which guarantees a PlantUML-valid alias; without it,
 * class-diagram SVG nodes (whose `data-qualified-name` carries the '_'-prefixed alias)
 * would never resolve and so would not be selectable.
 */
export function buildAliasToId(
  entities: ReadonlyArray<Pick<DiagramContextEntity, 'artifact_id' | 'display_alias'>>,
): Map<string, string> {
  const map = new Map<string, string>()
  for (const e of entities) {
    if (!e.display_alias) continue
    const safe = e.display_alias.replace(/[^a-zA-Z0-9_]/g, '_')
    for (const alias of [e.display_alias, safe, `_${safe}`]) {
      // First non-fragment id wins: prefer a canonical workspace id (CLF@…) over a
      // diagram-scoped '#fragment' id so the click target resolves to a loadable entity.
      const existing = map.get(alias)
      if (existing === undefined || (existing.includes('#') && !e.artifact_id.includes('#'))) {
        map.set(alias, e.artifact_id)
      }
    }
  }
  return map
}

/** What an SVG edge is matched by: a connection's id and the aliases of its two ends. */
export type AliasedConnection = Pick<DiagramConnection, 'artifact_id' | 'source_alias' | 'target_alias'>

export type ConnectionAliasMap = {
  queue: Map<string, AliasedConnection[]>
  fallback: Map<string, AliasedConnection>
}

/**
 * Build bidirectional alias-keyed lookup structures for SVG edge interactivity.
 *
 * `queue` holds ordered lists of connections per forward/reverse key so that
 * parallel edges between the same pair of nodes are each matched at most once.
 * `fallback` holds the first connection seen per key for unordered lookups.
 */
export function buildConnectionAliasMap(
  connections: ReadonlyArray<AliasedConnection>,
): ConnectionAliasMap {
  const queue = new Map<string, AliasedConnection[]>()
  const fallback = new Map<string, AliasedConnection>()
  for (const conn of connections) {
    if (!conn.source_alias || !conn.target_alias) continue
    const fwd = `${conn.source_alias}:${conn.target_alias}`
    const rev = `${conn.target_alias}:${conn.source_alias}`
    const q = queue.get(fwd) ?? []
    q.push(conn)
    queue.set(fwd, q)
    fallback.set(fwd, conn)
    if (!fallback.has(rev)) fallback.set(rev, conn)
  }
  return { queue, fallback }
}

/**
 * Resolve which DiagramConnection corresponds to an SVG edge between aliases a1 and a2.
 * Consumes from the queue first (for parallel edges), then falls back to the first seen.
 */
export function resolveConnection(
  a1: string,
  a2: string,
  { queue, fallback }: ConnectionAliasMap,
): AliasedConnection | undefined {
  const fwd = `${a1}:${a2}`
  const rev = `${a2}:${a1}`
  return (
    queue.get(fwd)?.shift()
    ?? queue.get(rev)?.shift()
    ?? fallback.get(fwd)
    ?? fallback.get(rev)
  )
}
