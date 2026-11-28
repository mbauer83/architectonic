/**
 * What the canvas offers at a place, answered from the structure a diagram type declares (plan §3.3).
 *
 * The TypeScript mirror of `src/domain/diagrams/structure/offers.py` and `prerequisites.py`: one specification,
 * two implementations, held equal by `tests/fixtures/structure_offers.json` (here by
 * `__tests__/structureOffers.test.ts`, there by `tests/diagram_types/test_structure_offers_fixture.py`). It mirrors
 * only what a *create* can break — the kind exists, its prerequisites are on the diagram, it is drawn, its count and
 * its placement bounds hold. Module rules are never mirrored: the session's dry run returns their findings.
 *
 * Names no diagram type: every kind and connection arrives as data in the served declaration.
 */
import type { DiagramStructure, StructureEndBound, StructureFacet } from './schemas/diagramStructure'

/** One diagram-owned node: its kind (the array it is stored in) and the fields it states. */
export interface StructureNode {
  readonly id: string
  readonly kind: string
  readonly fields: Readonly<Record<string, unknown>>
}

/** One diagram-local connection between two nodes. */
export interface StructureLink {
  readonly id: string
  readonly connection: string
  readonly source: string
  readonly target: string
  /** Whatever else the connection states (a relation's end multiplicities, roles, label). */
  readonly fields?: Readonly<Record<string, unknown>>
}

export interface StructureContent {
  readonly nodes: readonly StructureNode[]
  readonly links: readonly StructureLink[]
}

/** A kind that must be on the diagram before another can be created, through `connection`; met by any of `metBy`. */
export interface Prerequisite {
  readonly kind: string
  readonly connection: string
  readonly metBy: readonly string[]
}

/** May a node of a kind be created yet — and if not, the one prerequisite whose absence is why. */
export interface PaletteOffer {
  readonly offered: boolean
  readonly prerequisite: Prerequisite | null
}

type Condition = NonNullable<StructureEndBound['when']>

const isRecord = (value: unknown): value is Readonly<Record<string, unknown>> =>
  typeof value === 'object' && value !== null && !Array.isArray(value)

const idOf = (value: unknown): string | null =>
  (typeof value === 'string' || typeof value === 'number') && String(value) !== '' ? String(value) : null

/** The content the two stored blocks state, read as the server reads them (`content.diagram_content`). */
export const structureContent = (entities: unknown, connections: unknown): StructureContent => {
  const arrays = isRecord(entities) ? Object.entries(entities) : []
  const nodes = arrays.flatMap(([kind, records]) =>
    Array.isArray(records) && records.every((record) => isRecord(record) && idOf(record['id']) !== null)
      ? records.filter(isRecord).map(({ id, ...fields }) => ({ id: String(id), kind, fields }))
      : [])
  const links = (Array.isArray(connections) ? connections : []).filter(isRecord).flatMap((raw) => {
    const [id, connection, source, target] = ['id', 'conn_type', 'source', 'target'].map((key) => idOf(raw[key]))
    const { id: _id, conn_type: _type, source: _source, target: _target, ...fields } = raw
    return id && connection && source && target
      ? [{ id, connection, source, target, ...(Object.keys(fields).length ? { fields } : {}) }] : []
  })
  return { nodes, links }
}

const endBounds = (structure: DiagramStructure, kind: string): readonly StructureEndBound[] =>
  structure.facets.filter((facet): facet is StructureEndBound => facet.facet === 'end-bound' && facet.kind === kind)

const placements = (structure: DiagramStructure, kind: string): readonly StructureEndBound[] =>
  endBounds(structure, kind).filter((bound) => bound.role === 'placement' && bound.direction === 'out')

const isPrerequisite = (bound: StructureEndBound): boolean =>
  bound.direction === 'out' && bound.minimum >= 1 && bound.ends.length > 0
  && (bound.role !== null || bound.ends.length === 1)

type SpanFacet = Extract<StructureFacet, { readonly facet: 'span' }>
type ReferenceFacet = Extract<StructureFacet, { readonly facet: 'reference' }>

/** What `kind`'s own fields must name — a required reference's target, a span's spanned kind — each under its field. */
const throughFields = (structure: DiagramStructure, kind: string): readonly Prerequisite[] => [
  ...structure.facets.filter((facet): facet is ReferenceFacet => facet.facet === 'reference' && facet.kind === kind
    && facet.minimum >= 1 && facet.to.length > 0)
    .map((ref) => ({ kind: ref.to[0], connection: ref.path, metBy: ref.to })),
  ...structure.facets.filter((facet): facet is SpanFacet => facet.facet === 'span' && facet.kind === kind)
    .map((span) => ({ kind: span.over, connection: span.start, metBy: [span.over] })),
]

/** Everything a node of `kind` needs on the diagram first: what it connects to, then what its fields name; once
 * each. */
export const prerequisites = (structure: DiagramStructure, kind: string): readonly Prerequisite[] =>
  [...endBounds(structure, kind).filter(isPrerequisite)
    .map((bound) => ({ kind: bound.ends[0], connection: bound.connection, metBy: bound.ends })),
  ...throughFields(structure, kind)]
    .filter((need, index, all) => all.findIndex((other) =>
      other.kind === need.kind && other.connection === need.connection
      && other.metBy.join('\u0000') === need.metBy.join('\u0000')) === index)

const isMet = (content: StructureContent, need: Prerequisite): boolean =>
  content.nodes.some((node) => need.metBy.includes(node.kind))

/** The first prerequisite of `kind` the content has none of. */
export const missingPrerequisite = (
  content: StructureContent, structure: DiagramStructure, kind: string,
): Prerequisite | null => prerequisites(structure, kind).find((need) => !isMet(content, need)) ?? null

/** Whether a node of `kind` can be created anywhere yet — the Shapes panel's question, asked before a place is. */
export const paletteOffer = (content: StructureContent, structure: DiagramStructure, kind: string): PaletteOffer => {
  if (!structure.kinds.includes(kind)) return { offered: false, prerequisite: null }
  const need = missingPrerequisite(content, structure, kind)
  return { offered: need === null, prerequisite: need }
}

/** The kinds that may be created inside a node of `containerKind`, or, with none, on the paper itself. */
export const placedIn = (structure: DiagramStructure, containerKind: string | null): readonly string[] =>
  [...structure.kinds].sort().filter((kind) => containerKind === null
    ? !placements(structure, kind).some((bound) => bound.minimum >= 1)
    : placements(structure, kind).some((bound) => bound.ends.includes(containerKind)))

const holds = (condition: Condition | null, fields: Readonly<Record<string, unknown>>): boolean => {
  if (condition === null) return true
  const stated = fields[condition.field]
  const inside = ['string', 'boolean', 'number'].includes(typeof stated)
    && condition.values.includes(String(stated).toLowerCase())
  return condition.holds === 'in' ? inside : !inside
}

/** Whether a fresh node of `kind`, joined through `ends`, is something the declaration says is not drawn yet. */
const undrawn = (facets: readonly StructureFacet[], kind: string, ends: readonly string[]): boolean =>
  facets.some((facet) => facet.facet === 'undrawn' && facet.field === null && (
    'kind' in facet.subject ? facet.subject.kind === kind : ends.includes(facet.subject.connection)))

const overCount = (content: StructureContent, structure: DiagramStructure, kind: string): boolean =>
  structure.facets.some((facet) => facet.facet === 'kind-cardinality' && facet.kind === kind
    && facet.maximum !== null && content.nodes.filter((node) => node.kind === kind).length + 1 > facet.maximum)

/** A created node's placements: unmet ones it must have, and the container's own incoming bounds it fills. */
const placementHolds = (
  content: StructureContent, structure: DiagramStructure, kind: string, container: StructureNode | null,
): boolean => {
  const given = placements(structure, kind).filter((bound) => container !== null && bound.ends.includes(container.kind))
  const unmet = placements(structure, kind).some((bound) =>
    bound.minimum >= 1 && holds(bound.when, {}) && !given.includes(bound))
  const full = container !== null && given.some((bound) => endBounds(structure, container.kind).some((own) =>
    own.direction === 'in' && own.connection === bound.connection && own.maximum !== null
    && content.links.filter((link) => link.target === container.id && link.connection === bound.connection).length
      + 1 > own.maximum))
  return !unmet && !full
}

/**
 * Whether a node of `kind` states its span's two ends itself (no operands): a box names its first and last lifeline.
 * A create that does not name them yet is refused, so it is offered only by an entry that does (a selection's).
 */
const namesItsOwnRange = (structure: DiagramStructure, kind: string): boolean =>
  structure.facets.some((facet) => facet.facet === 'span' && facet.kind === kind && facet.operands === null)

/**
 * The kinds the add menu offers at a place — on the paper (`container` null), or inside the node `container` —
 * each one a create the server would accept there, placed through every placement it may have there.
 */
export const placementOffers = (
  content: StructureContent, structure: DiagramStructure, container: string | null,
): readonly string[] => {
  const holder = container === null ? null : content.nodes.find((node) => node.id === container) ?? null
  if (container !== null && holder === null) return []
  return placedIn(structure, holder?.kind ?? null).filter((kind) => {
    const through = placements(structure, kind)
      .filter((bound) => holder !== null && bound.ends.includes(holder.kind)).map((bound) => bound.connection)
    return paletteOffer(content, structure, kind).offered && !overCount(content, structure, kind)
      && !namesItsOwnRange(structure, kind)
      && !undrawn(structure.facets, kind, through) && placementHolds(content, structure, kind, holder)
  })
}

/** The least number of `kind` a diagram holds (its declared minimum), at least one: what a fix creates at once. */
export const startingCount = (structure: DiagramStructure, kind: string): number =>
  Math.max(1, ...structure.facets.flatMap((facet) =>
    facet.facet === 'kind-cardinality' && facet.kind === kind ? [facet.minimum] : []))
