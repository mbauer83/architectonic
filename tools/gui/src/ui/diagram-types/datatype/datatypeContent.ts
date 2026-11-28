/**
 * Reading a data-type diagram's own content for its canvas (canvas stage 4a), and the part commands its menus
 * propose: classifiers and their kinds, the rows a card holds (attributes, or an enumeration's literals), relations
 * and their ends, packages and n-ary associations. The rules those commands must keep are the declaration's; the
 * server applies them (`parts/preview`, Save) and refuses what breaks one.
 */
import type { CanvasSession } from '../../lib/structureCanvases'
import type { StructureContent, StructureLink, StructureNode } from '../../../domain/structureOffers'
import type { PartCommand } from '../../../ports/diagramWriteBodies'

export const CLASSIFIER = 'classifier'
export const PACKAGE = 'package'
export const NARY = 'association_node'
export const MEMBER = 'dt-package-member'
export const NARY_END = 'dt-association-end'

/** The classifier kinds, in the order the paper's menu and the Shapes panel list them. */
export const CLASSIFIER_KINDS = ['class', 'datatype', 'enumeration', 'primitive', 'interface'] as const
export type ClassifierKind = typeof CLASSIFIER_KINDS[number]

/** What each classifier kind is called on the canvas. */
export const KIND_NAMES: Readonly<Record<ClassifierKind, string>> = {
  class: 'Class', datatype: 'Data type', enumeration: 'Enumeration', primitive: 'Primitive', interface: 'Interface',
}

/** The binary relations drawn between two cards, in the order the chooser lists them. */
export const RELATIONS = [
  'dt-association', 'dt-aggregation', 'dt-composition', 'dt-generalization', 'dt-realization', 'dt-dependency',
] as const

/** One row of a card: an attribute (its id names it) or a literal (its value does). */
export interface CardRow {
  readonly id: string
  readonly name: string
  readonly type: string
  readonly multiplicity: string
}

const text = (value: unknown): string => (typeof value === 'string' ? value : '')
export const isRecord = (value: unknown): value is Readonly<Record<string, unknown>> =>
  typeof value === 'object' && value !== null && !Array.isArray(value)

export const classifiersOf = (content: StructureContent): readonly StructureNode[] =>
  content.nodes.filter((node) => node.kind === CLASSIFIER)

export const kindOf = (node: StructureNode): ClassifierKind => {
  const kind = node.fields['classifier_kind']
  return CLASSIFIER_KINDS.find((one) => one === kind) ?? 'class'
}

export const nameOf = (node: StructureNode): string => text(node.fields['label']) || node.id

export const named = (content: StructureContent, id: string): string => {
  const node = content.nodes.find((one) => one.id === id)
  return node ? nameOf(node) : id
}

/** The collection a card's rows are stored in: literals in an enumeration, attributes where the kind takes them. */
export const rowCollection = (node: StructureNode): 'attributes' | 'literals' | null => {
  if (node.kind !== CLASSIFIER) return null
  const kind = kindOf(node)
  return kind === 'enumeration' ? 'literals' : kind === 'primitive' ? null : 'attributes'
}

/** How an attribute's type reads: a primitive by name, a classifier by its label on the diagram. */
export const typeWords = (content: StructureContent, type: unknown): string => {
  if (typeof type === 'string') return type
  if (!isRecord(type)) return ''
  return type['kind'] === 'classifier' ? named(content, text(type['id'])) : text(type['name'])
}

export const rowsOf = (content: StructureContent, node: StructureNode): readonly CardRow[] => {
  const collection = rowCollection(node)
  const items = collection ? node.fields[collection] : null
  return (Array.isArray(items) ? items : []).flatMap((item): CardRow[] => {
    if (typeof item === 'string') return [{ id: item, name: item, type: '', multiplicity: '' }]
    if (!isRecord(item)) return []
    return [{ id: text(item['id']) || text(item['name']), name: text(item['name']),
      type: typeWords(content, item['type']), multiplicity: text(item['multiplicity']) }]
  })
}

/** What joins a card's id and a row's in the id the row is selected by. */
export const ROW_JOIN = '::'

/** The id a row is selected by on the canvas: its card's and its own (DT-16, DT-27). */
export const rowRef = (card: string, row: string): string => `${card}${ROW_JOIN}${row}`

/** The relations (binary, n-ary ends, memberships) touching a node. */
export const linksOf = (content: StructureContent, node: string): readonly StructureLink[] =>
  content.links.filter((link) => link.source === node || link.target === node)

export const linkOf = (content: StructureContent, id: string): StructureLink | null =>
  content.links.find((link) => link.id === id) ?? null

/** The package a node is a member of, or null. */
export const packageOf = (content: StructureContent, node: string): string | null =>
  content.links.find((link) => link.connection === MEMBER && link.source === node)?.target ?? null

/** "Class 1", "Data type 2", … — the first free one; what the name field holds when a new card is named in place. */
export const freshName = (content: StructureContent, noun: string): string => {
  const taken = new Set(content.nodes.map(nameOf))
  const free = Array.from({ length: taken.size + 2 }, (_, index) => `${noun} ${index + 1}`)
    .find((one) => !taken.has(one))
  return free ?? `${noun} ${taken.size + 1}`
}

/** A new classifier of `kind`: every field the type requires stated, empty where the author fills it in. */
export const createClassifier = (
  session: CanvasSession, kind: ClassifierKind, extra: Readonly<Record<string, unknown>> = {},
): PartCommand & { readonly op: 'diagram.part.create' } => ({
  op: 'diagram.part.create', node: session.mint(CLASSIFIER), kind: CLASSIFIER,
  fields: { label: freshName(session.content, KIND_NAMES[kind]), classifier_kind: kind, role: '',
    internal_consistency_criteria: [], external_consistency_criteria: [], ...extra },
})

/** A new field of a card at `index`: an attribute record with its own id, or a literal's value. */
export const createRow = (
  session: CanvasSession, node: StructureNode, item: { readonly name: string; readonly type?: unknown
    readonly multiplicity?: string }, index: number | null,
): PartCommand | null => {
  const collection = rowCollection(node)
  if (!collection) return null
  const value = collection === 'literals' ? item.name : {
    id: session.mint('attribute'), name: item.name, ...(item.type ? { type: item.type } : {}),
    ...(item.multiplicity ? { multiplicity: item.multiplicity } : {}),
  }
  return { op: 'diagram.subpart.create', node: node.id, collection, item: value,
    ...(index === null ? {} : { at: index }) }
}

export const editPart = (node: string, fields: Readonly<Record<string, unknown>>): PartCommand =>
  ({ op: 'diagram.part.edit', node, fields })
