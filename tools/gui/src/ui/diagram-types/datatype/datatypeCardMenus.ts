/**
 * What a data-type card's menu offers (DT-2, DT-3, DT-19, DT-20): at a row boundary, a field (or a literal) there,
 * what may be done to the row above it — make it the identity, a unique key, delete it — and then what may be done
 * to the card: connect it, give it a new interface it realizes, put it in a package or take it out, make a primitive
 * a data type so it can hold fields, delete it. Only what may be done there is listed (OD-norefuse).
 */
import type { InsertionPoint } from '../../../domain/canvasPicture'
import type { AddEntry } from '../../../domain/partCommands'
import type { StructureNode } from '../../../domain/structureOffers'
import type { CanvasMenu, CanvasSession } from '../../lib/structureCanvases'
import {
  CLASSIFIER, MEMBER, PACKAGE, type CardRow, classifiersOf, createClassifier, editPart, kindOf, nameOf, packageOf,
  rowCollection, rowsOf,
} from './datatypeContent'
import { rowEntry } from './datatypeFields'
import { connectEntry } from './datatypeRelations'
import { deleteCardEntry, deleteRowEntry } from './datatypeDeletion'

const keysOf = (card: StructureNode): readonly unknown[] => {
  const keys = card.fields['unique_keys']
  return Array.isArray(keys) ? keys : []
}

const ids = (value: unknown): readonly string[] =>
  (Array.isArray(value) ? value.filter((one): one is string => typeof one === 'string') : [])

/** "Field here" / "Literal here" at a row boundary, or at the card's end. */
export const addRowEntry = (session: CanvasSession, card: StructureNode, index: number | null): AddEntry | null => {
  const entry = rowEntry(session, card, index)
  return entry ? { kind: rowCollection(card) === 'literals' ? 'literal' : 'attribute',
    label: `${rowCollection(card) === 'literals' ? 'Literal' : 'Field'} here`, key: 'N', commands: [],
    follow: { entry } } : null
}

/** What may be done to one field: make it the identity, a unique key of its own, or delete it. */
const rowEntries = (card: StructureNode, row: CardRow): readonly AddEntry[] => [
  ...(rowCollection(card) === 'attributes' ? [
    ...(ids(card.fields['identity']).join() === row.id ? [] : [{
      kind: 'attribute', label: `Make ${row.name} the identity`, key: 'K',
      commands: [editPart(card.id, { identity: [row.id] })] }]),
    { kind: 'attribute', label: `Add a unique key on ${row.name}`, commands: [editPart(card.id, { unique_keys: [
      ...keysOf(card), { attribute_ids: [row.id] }] })] },
  ] : []),
  deleteRowEntry(card, row),
]

/** "New interface, realized by Document" (DT-19): the interface and the realization, as one step, named in place. */
const interfaceEntry = (session: CanvasSession, card: StructureNode): AddEntry[] => {
  if (!['class', 'datatype'].includes(kindOf(card)) || !session.structure.connection_types.includes('dt-realization')
    || classifiersOf(session.content).some((one) => kindOf(one) === 'interface')) return []
  const made = createClassifier(session, 'interface')
  return [{ kind: CLASSIFIER, label: `New interface, realized by ${nameOf(card)}`, names: made.node, commands: [made,
    { op: 'diagram.part.connect', link: session.mint('dt-realization'), connection: 'dt-realization',
      source: card.id, target: made.node }] }]
}

/** Membership (DT-20): into another package, or out of the one it is in. */
const packageEntries = (session: CanvasSession, card: StructureNode): AddEntry[] => {
  const holder = packageOf(session.content, card.id)
  const member = session.content.links.find((link) => link.connection === MEMBER && link.source === card.id)
  const packages = session.content.nodes.filter((node) => node.kind === PACKAGE && node.id !== holder)
  const leave = member ? [{ op: 'diagram.part.disconnect' as const, link: member.id }] : []
  return [
    ...packages.map((one) => ({ kind: PACKAGE, label: `Put in ${nameOf(one)}`, commands: [...leave,
      { op: 'diagram.part.connect' as const, link: session.mint(MEMBER), connection: MEMBER, source: card.id,
        target: one.id }] })),
    ...(member && holder ? [{ kind: PACKAGE, label: `Take out of ${nameOf(session.content.nodes.find((one) =>
      one.id === holder) ?? card)}`, commands: leave }] : []),
  ]
}

/** The menu of a card, at a row boundary when the pointer is at one. */
export const cardMenu = (session: CanvasSession, card: StructureNode, point: InsertionPoint | null): CanvasMenu => {
  const at = point?.container === card.id && point.at && 'index' in point.at ? point.at.index : null
  const above = at !== null && at > 0 ? rowsOf(session.content, card)[at - 1] ?? null : null
  const primitive = kindOf(card) === 'primitive'
  const addRow = addRowEntry(session, card, at)
  return {
    heading: point?.container === card.id ? point.heading : nameOf(card),
    entries: [
      ...(addRow ? [addRow] : []),
      ...(above ? rowEntries(card, above) : []),
      ...(primitive ? [{ kind: CLASSIFIER, label: 'Make it a data type (then it can hold fields)',
        commands: [editPart(card.id, { classifier_kind: 'datatype' })] }] : []),
      ...[connectEntry(session, card)].flatMap((one) => one ?? []),
      ...interfaceEntry(session, card),
      ...packageEntries(session, card),
      deleteCardEntry(session, card),
    ],
  }
}
