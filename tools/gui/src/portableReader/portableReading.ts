/**
 * What a portable diagram file holds beside its picture, as the server wrote it
 * (`src/domain/diagrams/portable_reading.py`), and what the reader makes of it: the relations the reach
 * walks and what the picture's element map is resolved from.
 *
 * The file is data from somewhere else by the time it is opened, so it is read tolerantly but never
 * trusted: a part that is not the shape it should be is left out, and nothing in it is ever written as
 * markup (`readerPanel` writes text).
 */
import type { ReadingRelation } from '../domain/diagramReading'
import { registerActivityElementMap } from '../ui/diagram-types/activity/activityElementMapping'
import { registerC4ElementMaps } from '../ui/diagram-types/c4/c4ElementMapping'
import { registerDatatypeElementMap } from '../ui/diagram-types/datatype/datatypePicture'
import { drawnSequenceReturns, registerSequenceElementMap } from '../ui/diagram-types/sequence/sequenceElementMapping'
import { type DiagramMapContext, resolveElementMap } from '../ui/lib/diagramViewerExtensions'

export interface PortableElement {
  readonly artifact_id: string
  readonly name: string
  readonly artifact_type: string
  readonly summary: string
  readonly attributes: Readonly<Record<string, string>>
  readonly display_alias: string
}

export interface PortableRelation {
  readonly artifact_id: string
  readonly source: string
  readonly target: string
  readonly conn_type: string
  readonly directed: boolean
  readonly source_alias: string
  readonly target_alias: string
}

export interface PortableReading {
  readonly diagram_id: string
  readonly diagram_name: string
  readonly diagram_type: string
  readonly classification: string | null
  readonly elements: readonly PortableElement[]
  readonly relations: readonly PortableRelation[]
  readonly diagram_entities: Readonly<Record<string, unknown>>
}

type Raw = Record<string, unknown>

const isRaw = (value: unknown): value is Raw => typeof value === 'object' && value !== null && !Array.isArray(value)
const text = (value: unknown): string => (typeof value === 'string' ? value : '')
const rows = (value: unknown): Raw[] => (Array.isArray(value) ? value.filter(isRaw) : [])

const textsOf = (value: unknown): Record<string, string> => (isRaw(value)
  ? Object.fromEntries(Object.entries(value).flatMap(([key, item]) => (typeof item === 'string' ? [[key, item]] : [])))
  : {})

const elementOf = (raw: Raw): PortableElement[] => (text(raw.artifact_id) ? [{
  artifact_id: text(raw.artifact_id), name: text(raw.name), artifact_type: text(raw.artifact_type),
  summary: text(raw.summary), attributes: textsOf(raw.attributes), display_alias: text(raw.display_alias),
}] : [])

const relationOf = (raw: Raw): PortableRelation[] => (text(raw.artifact_id) && text(raw.source) && text(raw.target) ? [{
  artifact_id: text(raw.artifact_id), source: text(raw.source), target: text(raw.target),
  conn_type: text(raw.conn_type), directed: raw.directed !== false,
  source_alias: text(raw.source_alias), target_alias: text(raw.target_alias),
}] : [])

/** The reading the file's data states; parts that are not the shape they should be are left out. */
export const portableReadingFrom = (json: string): PortableReading => {
  const raw: unknown = JSON.parse(json)
  const data = isRaw(raw) ? raw : {}
  return {
    diagram_id: text(data.diagram_id),
    diagram_name: text(data.diagram_name),
    diagram_type: text(data.diagram_type),
    classification: text(data.classification) || null,
    elements: rows(data.elements).flatMap(elementOf),
    relations: rows(data.relations).flatMap(relationOf),
    diagram_entities: isRaw(data.diagram_entities) ? data.diagram_entities : {},
  }
}

/** The relations the reach walks: the ones the picture draws, each with whether its type has a direction. */
export const readingRelations = (reading: PortableReading): ReadingRelation[] =>
  reading.relations.map(({ artifact_id, source, target, directed }) => ({ id: artifact_id, source, target, directed }))

/** What the picture's element map is resolved from: the same context the diagram page resolves it from. */
export const mapContextOf = (reading: PortableReading): DiagramMapContext => ({
  entities: reading.elements,
  connections: reading.relations,
  diagramEntities: { ...reading.diagram_entities },
})

/**
 * The picture's element map with each relation found as an element moved to the relations: a sequence
 * message is drawn as an arrow of its own and found as one, but the file states it as the relation the reach
 * walks from one lifeline to another, so it is painted as a relation is, and lit where the reach crosses it.
 */
export const withRelationsAsDrawn = <T>(
  map: { readonly nodes: ReadonlyMap<string, T>, readonly edges: ReadonlyMap<string, T> },
  relations: readonly ReadingRelation[],
): { nodes: Map<string, T>, edges: Map<string, T> } => {
  const ids = new Set(relations.map((relation) => relation.id))
  const asRelation = [...map.nodes].filter(([id]) => ids.has(id))
  return {
    nodes: new Map([...map.nodes].filter(([id]) => !ids.has(id))),
    edges: new Map([...map.edges, ...asRelation]),
  }
}

/** Match the file's picture and data before walking its relations. */
export const readPortablePicture = (svg: SVGSVGElement, reading: PortableReading) => {
  registerC4ElementMaps()
  registerSequenceElementMap()
  registerActivityElementMap()
  registerDatatypeElementMap()
  const context = mapContextOf(reading)
  const found = resolveElementMap(reading.diagram_type, svg, context)
  const statedRelations = readingRelations(reading)
  const relations = ['activity', 'datatype'].includes(reading.diagram_type)
    ? statedRelations.filter((relation) => found.edges.has(relation.id)) : statedRelations
  if (reading.diagram_type === 'sequence') {
    const stated = new Set(relations.map((relation) => relation.id))
    relations.push(...drawnSequenceReturns(context, found).filter((relation) => !stated.has(relation.id)))
  }
  return { ...withRelationsAsDrawn(found, relations), relations }
}
