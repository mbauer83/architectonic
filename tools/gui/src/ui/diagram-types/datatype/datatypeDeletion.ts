/**
 * Deleting on a data-type canvas (DT-18, DT-23, DT-25, CC-B9 … CC-B11): a field goes at once, and out of every key
 * that named it — a key left empty goes too; a card typing no field goes with its relations, said first where it has
 * any; a card that types fields on this diagram asks what becomes of them — left untyped, or retyped to another
 * classifier — as one step (Q10). The server applies the same choice (`clear-references`, `retarget-references`).
 */
import type { Chooser, Confirmation } from '../../../domain/canvasMenu'
import type { AddEntry } from '../../../domain/partCommands'
import type { StructureNode } from '../../../domain/structureOffers'
import type { PartCommand } from '../../../ports/diagramWriteBodies'
import type { CanvasSession } from '../../lib/structureCanvases'
import {
  CLASSIFIER, type CardRow, classifiersOf, editPart, isRecord, linksOf, named, nameOf, rowCollection,
} from './datatypeContent'
import { relationWord } from './datatypeRelations'

const ids = (value: unknown): readonly string[] =>
  (Array.isArray(value) ? value.filter((one): one is string => typeof one === 'string') : [])

const keysOf = (node: StructureNode): readonly Readonly<Record<string, unknown>>[] =>
  (Array.isArray(node.fields['unique_keys']) ? node.fields['unique_keys'] : []).filter(isRecord)
const inKeyOf = (key: Readonly<Record<string, unknown>>): readonly string[] => ids(key['attribute_ids'])

/** Removing a field: out of the identity and every unique key first (an emptied key goes), then the field. */
export const removeRow = (card: StructureNode, row: CardRow): readonly PartCommand[] => {
  const collection = rowCollection(card)
  if (!collection) return []
  const identity = ids(card.fields['identity'])
  const keys = keysOf(card)
  const inKey = identity.includes(row.id) || keys.some((key) => inKeyOf(key).includes(row.id))
  const keyEdit = inKey ? [editPart(card.id, {
    identity: identity.includes(row.id) ? (identity.length > 1 ? identity.filter((one) => one !== row.id) : null)
      : identity.length ? identity : null,
    unique_keys: keys.map((key) => ({ ...key, attribute_ids: inKeyOf(key).filter((one) => one !== row.id) }))
      .filter((key) => key.attribute_ids.length > 0),
  })] : []
  return [...keyEdit, { op: 'diagram.subpart.remove', node: card.id, collection, part: row.id }]
}

/** The entry deleting a field, saying where it also leaves a key (DT-18). */
export const deleteRowEntry = (card: StructureNode, row: CardRow): AddEntry => {
  const inKey = ids(card.fields['identity']).includes(row.id)
    || keysOf(card).some((key) => inKeyOf(key).includes(row.id))
  return { kind: CLASSIFIER, label: `Delete ${rowCollection(card) === 'literals' ? 'literal' : 'field'} ${row.name}${
    inKey ? ' (and take it out of its key)' : ''}`, key: 'Del', danger: true, commands: removeRow(card, row) }
}

/** The fields on this diagram a classifier types: "Diagram.frontmatter : Frontmatter". */
const typedBy = (session: CanvasSession, card: StructureNode): readonly string[] =>
  classifiersOf(session.content).flatMap((one) => (Array.isArray(one.fields['attributes'])
    ? one.fields['attributes'] : []).flatMap((item: unknown) => isRecord(item) && isRecord(item['type'])
    && item['type']['id'] === card.id ? [`${nameOf(one)}.${String(item['name'])} : ${nameOf(card)}`] : []))

const relationLines = (session: CanvasSession, card: StructureNode): readonly string[] =>
  linksOf(session.content, card.id).map((link) =>
    `${named(session.content, link.source)} — ${relationWord(link.connection)} → ${
      named(session.content, link.target)}`)

/** Deleting a card: at once, after counting its relations, or after choosing what its typed fields become. */
export const deleteCardEntry = (session: CanvasSession, card: StructureNode): AddEntry => {
  const label = `Delete ${nameOf(card)}…`
  const typed = typedBy(session, card)
  const relations = relationLines(session, card)
  if (typed.length) {
    const others = classifiersOf(session.content).filter((one) => one.id !== card.id)
    const chooser: Chooser = {
      title: `${nameOf(card)} types ${typed.length} field${typed.length === 1 ? '' : 's'}: ${typed.join('; ')}`,
      options: [
        { label: `Delete it and leave them untyped`, key: 'U', refused: null, advice: null, preselected: true,
          commands: [{ op: 'diagram.part.remove', node: card.id, resolution: { choice: 'clear-references' } }] },
        ...others.map((one) => ({ label: `Delete it and retype them to ${nameOf(one)}`, key: null, refused: null,
          advice: null, preselected: false, commands: [{ op: 'diagram.part.remove' as const, node: card.id,
            resolution: { choice: 'retarget-references' as const, to: one.id } }] })),
      ],
    }
    return { kind: CLASSIFIER, label, key: 'Del', danger: true, commands: [], follow: { chooser } }
  }
  const remove: readonly PartCommand[] = [{ op: 'diagram.part.remove', node: card.id }]
  if (!relations.length) return { kind: CLASSIFIER, label, key: 'Del', danger: true, commands: remove }
  const confirm: Confirmation = {
    title: `Delete ${nameOf(card)}`,
    lead: `${relations.length} relation${relations.length === 1 ? ' goes' : 's go'} with it — a relation cannot `
      + 'have a missing end:',
    items: relations, remains: 'No field is typed by it.',
    action: `Delete ${nameOf(card)} and ${relations.length} relation${relations.length === 1 ? '' : 's'}`,
    commands: remove,
  }
  return { kind: CLASSIFIER, label, key: 'Del', danger: true, commands: [], follow: { confirm } }
}
