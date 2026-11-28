/**
 * What the canvas offers, answered from the structure a diagram type declares (plan §3.3).
 *
 * The TypeScript mirror of `src/domain/diagrams/structure/offers.py` and `prerequisites.py`: one specification,
 * two implementations, held equal by `tests/fixtures/structure_offers.json` (here by
 * `__tests__/structureOffers.test.ts`, there by `tests/diagram_types/test_structure_offers_fixture.py`). It mirrors
 * only the Shapes panel's question — the kind exists and its prerequisites are on the diagram. Module rules are never
 * mirrored: the session's dry run returns their findings.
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
const missingPrerequisite = (
  content: StructureContent, structure: DiagramStructure, kind: string,
): Prerequisite | null => prerequisites(structure, kind).find((need) => !isMet(content, need)) ?? null

/** Whether a node of `kind` can be created anywhere yet — the Shapes panel's question, asked before a place is. */
export const paletteOffer = (content: StructureContent, structure: DiagramStructure, kind: string): PaletteOffer => {
  if (!structure.kinds.includes(kind)) return { offered: false, prerequisite: null }
  const need = missingPrerequisite(content, structure, kind)
  return { offered: need === null, prerequisite: need }
}
