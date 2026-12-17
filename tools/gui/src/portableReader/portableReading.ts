/**
 * What a portable diagram file holds beside its picture, as the server wrote it
 * (`src/domain/diagrams/portable_reading.py`), and what the reader makes of it: the relations the reach
 * walks and what the picture's element map is resolved from — each read as the diagram page reads it, by the
 * reading the diagram's type offers (`reading`), which the file carries.
 *
 * The file is data from somewhere else by the time it is opened, so it is read tolerantly but never
 * trusted: a part that is not the shape it should be is left out, and nothing in it is ever written as
 * markup (`readerPanel` writes text).
 */
import type { ReadingOffer } from '../domain/schemas/diagram-types'
import {
  type DiagramMapContext, readingLinesOf, resolveElementMap, selectionLinesOf,
} from '../ui/lib/diagramViewerExtensions'
import { type PictureReading, type PictureReadingSource, pictureReadingOf } from '../ui/lib/pictureReadings'
import { selectableLines } from '../ui/lib/connectionLines'
import { declaredPortableRelations } from './portableRelations'
import { registerPortableTypes } from './portableTypes'

export interface PortableElement {
  readonly artifact_id: string
  readonly name: string
  readonly artifact_type: string
  readonly summary: string
  readonly attributes: Readonly<Record<string, string>>
  readonly display_alias: string
  /** Its standing, as the sidebar's chips show it; empty where the file states none. */
  readonly status: string
  readonly domain: string
  /** Its stored body without the Properties table, as text; empty for an item of the diagram's own. */
  readonly content: string
  /** What it says it is in the model; a bound element's own are not followed. */
  readonly correspondences: readonly PortableCorrespondence[]
  /** The metadata its diagram type declares for it, which the page shows in place of a body. */
  readonly metadata: readonly PortableMetadata[]
}

/** One declared metadata field and its stored value, worded as the page words it (`metadataWords`). */
export interface PortableMetadata {
  readonly field: string
  readonly control: string
  readonly value: string | boolean | readonly string[]
}

/** What a drawn element says it corresponds to: the kind of the claim and the element it is made of. */
export interface PortableCorrespondence {
  readonly kind: string
  readonly element: PortableElement
}

/** One qualifier at a relation's end, as the file carries it. */
export interface PortableQualifier {
  readonly name: string
  readonly type: string
}

export interface PortableRelation {
  readonly artifact_id: string
  readonly source: string
  readonly target: string
  readonly conn_type: string
  readonly directed: boolean
  readonly source_alias: string
  readonly target_alias: string
  /** What a selection of it shows, by the names the diagram page's row for it serves them under. */
  readonly source_name: string
  readonly target_name: string
  readonly content_text: string
  readonly edge_label_override: string | null
  /** What a relation the diagram holds states on its line; empty where it states none. */
  readonly label: string
  readonly src_multiplicity: string
  readonly tgt_multiplicity: string
  readonly src_role: string
  readonly tgt_role: string
  readonly note: string
  readonly src_navigable: boolean
  readonly tgt_navigable: boolean
  readonly src_qualifiers: readonly PortableQualifier[]
  readonly tgt_qualifiers: readonly PortableQualifier[]
}

export interface PortableReading {
  readonly diagram_id: string
  readonly diagram_name: string
  readonly diagram_type: string
  readonly classification: string | null
  readonly elements: readonly PortableElement[]
  readonly relations: readonly PortableRelation[]
  readonly diagram_entities: Readonly<Record<string, unknown>>
  /** What reading the type offers, as the page is told it; null where it offers none. */
  readonly reading: ReadingOffer | null
}

/**
 * What a file stating no reading is read by: a reach along every relation it draws, with the flow. A file
 * written before the reading was carried reads as it did then.
 */
const ALONG_STATED: ReadingOffer = { reach: '', flow: true, follows: null }

type Raw = Record<string, unknown>

const isRaw = (value: unknown): value is Raw => typeof value === 'object' && value !== null && !Array.isArray(value)
const text = (value: unknown): string => (typeof value === 'string' ? value : '')
const rows = (value: unknown): Raw[] => (Array.isArray(value) ? value.filter(isRaw) : [])

const textsOf = (value: unknown): Record<string, string> => (isRaw(value)
  ? Object.fromEntries(Object.entries(value).flatMap(([key, item]) => (typeof item === 'string' ? [[key, item]] : [])))
  : {})

const metadataValueOf = (value: unknown): PortableMetadata['value'] | null => {
  if (typeof value === 'string' || typeof value === 'boolean') return value
  return Array.isArray(value) ? value.filter((item): item is string => typeof item === 'string') : null
}

/** The metadata fields a file states, each named and with a value the page can word; any other is left out. */
const metadataOf = (value: unknown): PortableMetadata[] => rows(value).flatMap((raw) => {
  const stated = metadataValueOf(raw.value)
  const field = text(raw.field)
  return field && stated !== null ? [{ field, control: text(raw.control), value: stated }] : []
})

/** An element as the file states it, without following what it is bound to. */
const describedOf = (raw: Raw): PortableElement[] => (text(raw.artifact_id) ? [{
  artifact_id: text(raw.artifact_id), name: text(raw.name), artifact_type: text(raw.artifact_type),
  summary: text(raw.summary), attributes: textsOf(raw.attributes), display_alias: text(raw.display_alias),
  status: text(raw.status), domain: text(raw.domain), content: text(raw.content), correspondences: [],
  metadata: metadataOf(raw.metadata),
}] : [])

/** What an element is bound to, each bound element described but not followed further. */
const correspondencesOf = (value: unknown): PortableCorrespondence[] => rows(value).flatMap((raw) => (
  isRaw(raw.element) ? describedOf(raw.element).map((element) => ({ kind: text(raw.kind), element })) : []))

const elementOf = (raw: Raw): PortableElement[] => describedOf(raw)
  .map((element) => ({ ...element, correspondences: correspondencesOf(raw.correspondences) }))

const readingOf = (data: Raw): ReadingOffer | null => {
  if (!('reading' in data)) return ALONG_STATED
  const raw = data.reading
  if (!isRaw(raw)) return null
  const follows = Array.isArray(raw.follows)
    ? raw.follows.filter((one): one is string => typeof one === 'string')
    : null
  return { reach: text(raw.reach), flow: raw.flow === true, follows }
}

/** The qualifiers a relation's end carries in the file, each `{name, type}`; none where the file states none. */
const qualifiersOf = (value: unknown): PortableQualifier[] => rows(value)
  .map((raw) => ({ name: text(raw.name), type: text(raw.type) }))
  .filter((qualifier) => qualifier.name !== '' || qualifier.type !== '')

const relationOf = (raw: Raw): PortableRelation[] => (text(raw.artifact_id) && text(raw.source) && text(raw.target) ? [{
  artifact_id: text(raw.artifact_id), source: text(raw.source), target: text(raw.target),
  conn_type: text(raw.conn_type), directed: raw.directed !== false,
  source_alias: text(raw.source_alias), target_alias: text(raw.target_alias),
  source_name: text(raw.source_name), target_name: text(raw.target_name), content_text: text(raw.content_text),
  edge_label_override: text(raw.edge_label_override) || null,
  label: text(raw.label), src_multiplicity: text(raw.src_multiplicity), tgt_multiplicity: text(raw.tgt_multiplicity),
  src_role: text(raw.src_role), tgt_role: text(raw.tgt_role), note: text(raw.note),
  src_navigable: raw.src_navigable === true, tgt_navigable: raw.tgt_navigable === true,
  src_qualifiers: qualifiersOf(raw.src_qualifiers), tgt_qualifiers: qualifiersOf(raw.tgt_qualifiers),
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
    reading: readingOf(data),
  }
}

/** Whether the flow is offered: where the type offers it, and never under reduced motion. */
export const flowOfferedBy = (reading: PortableReading, reducedMotion: boolean): boolean =>
  !reducedMotion && reading.reading?.flow === true

/** What the picture's element map is resolved from: the same context the diagram page resolves it from. */
export const mapContextOf = (reading: PortableReading): DiagramMapContext => ({
  entities: reading.elements,
  connections: reading.relations,
  diagramEntities: { ...reading.diagram_entities },
})

/** What the page's reading of a picture is made from, as the file states it. */
export const pictureSourceOf = (reading: PortableReading): PictureReadingSource => ({
  entities: reading.elements,
  connections: reading.relations,
  diagramEntities: { ...reading.diagram_entities },
  undirected: new Set(reading.relations.filter((relation) => !relation.directed).map((relation) => relation.conn_type)),
})

const NOTHING_TO_FOLLOW: PictureReading = { relations: [], ends: new Set() }

/**
 * Match the file's picture and data before walking its relations: the element map is read as the diagram's type
 * declares it (`resolveElementMap`), and what a reach walks as the diagram page reads it (`pictureReadingOf`),
 * by the reading the type offers — narrowed where the type declares which of those its portable picture draws
 * (`declaredPortableRelations`). Nothing is walked where the type offers no reading.
 */
export const readPortablePicture = (svg: SVGSVGElement, reading: PortableReading) => {
  registerPortableTypes()
  const context = mapContextOf(reading)
  const found = resolveElementMap(reading.diagram_type, svg, context)
  const read = reading.reading === null
    ? NOTHING_TO_FOLLOW
    : pictureReadingOf(reading.diagram_type, pictureSourceOf(reading), reading.reading)
  const relations = declaredPortableRelations(reading.diagram_type, read.relations, context, found) ?? read.relations
  return {
    nodes: found.nodes, edges: readingLinesOf(found), ink: found.ink ?? [], relations, ends: read.ends,
    // What a press selects a relation by, as on the diagram page: the relations' own drawn lines.
    lines: selectableLines(selectionLinesOf(found), reading.relations),
  }
}
