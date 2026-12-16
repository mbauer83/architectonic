/**
 * Deleting on a data-type canvas (DT-18, DT-23, DT-25, CC-B9 … CC-B11): a field goes at once, and out of every key
 * that named it — a key left empty goes too; a card typing no field goes with its relations, said first where it has
 * any; a card that types fields on this diagram asks, in a choice (CC-B11), what becomes of them — left untyped, or
 * retyped to another classifier — as one step (Q10). The server applies the same choice (`clear-references`,
 * `retarget-references`).
 */
import { connectionTypeLabel } from '../../../domain/connectionTypeLabel'
import type { ChoiceItem, ChoicePrompt, Confirmation } from '../../../domain/canvasMenu'
import type { AddEntry } from '../../../domain/partCommands'
import type { StructureNode } from '../../../domain/structureOffers'
import type { PartCommand, PartResolution } from '../../../ports/diagramWriteBodies'
import type { CanvasSession } from '../../lib/structureCanvases'
import {
  CLASSIFIER, type CardRow, classifiersOf, editPart, isRecord, linksOf, named, nameOf, rowCollection,
} from './datatypeContent'
import { deletionBlocked } from './classifierUses'

const ids = (value: unknown): readonly string[] =>
  (Array.isArray(value) ? value.filter((one): one is string => typeof one === 'string') : [])

const keysOf = (node: StructureNode): readonly Readonly<Record<string, unknown>>[] =>
  (Array.isArray(node.fields['unique_keys']) ? node.fields['unique_keys'] : []).filter(isRecord)
const inKeyOf = (key: Readonly<Record<string, unknown>>): readonly string[] => ids(key['attribute_ids'])

/** Removing fields: out of the identity and every unique key first (an emptied key goes), then the fields. */
export const removeRows = (card: StructureNode, rows: readonly CardRow[]): readonly PartCommand[] => {
  const collection = rowCollection(card)
  if (!collection) return []
  const gone = new Set(rows.map((row) => row.id))
  const identity = ids(card.fields['identity'])
  const keys = keysOf(card)
  const inKey = identity.some((one) => gone.has(one)) || keys.some((key) => inKeyOf(key).some((one) => gone.has(one)))
  const kept = identity.filter((one) => !gone.has(one))
  const keyEdit = inKey ? [editPart(card.id, {
    identity: kept.length ? kept : null,
    unique_keys: keys.map((key) => ({ ...key, attribute_ids: inKeyOf(key).filter((one) => !gone.has(one)) }))
      .filter((key) => key.attribute_ids.length > 0),
  })] : []
  return [...keyEdit, ...rows.map((row): PartCommand => ({ op: 'diagram.subpart.remove', node: card.id, collection,
    part: row.id }))]
}

/** Removing one field, as `removeRows` removes several. */
export const removeRow = (card: StructureNode, row: CardRow): readonly PartCommand[] => removeRows(card, [row])

/** The entry deleting a field, saying where it also leaves a key (DT-18). */
export const deleteRowEntry = (card: StructureNode, row: CardRow): AddEntry => {
  const inKey = ids(card.fields['identity']).includes(row.id)
    || keysOf(card).some((key) => inKeyOf(key).includes(row.id))
  return { kind: CLASSIFIER, label: `Delete ${rowCollection(card) === 'literals' ? 'literal' : 'field'} ${row.name}${
    inKey ? ' (and take it out of its key)' : ''}`, key: 'Del', danger: true, commands: removeRow(card, row),
  tells: `${rowCollection(card) === 'literals' ? 'Literal' : 'Field'} ${row.name} deleted${
    inKey ? ` and taken out of ${nameOf(card)}’s key` : ''}.` }
}

/** Where a field stands in its card's keys: " {id} — in Artifact’s identity key", or nothing. */
const keyWords = (card: StructureNode, field: string): string => {
  if (ids(card.fields['identity']).includes(field)) return ` {id} — in ${nameOf(card)}’s identity key`
  return keysOf(card).some((key) => inKeyOf(key).includes(field)) ? ` — in a unique key of ${nameOf(card)}` : ''
}

/** The fields on this diagram a classifier types: "**Artifact.artifact_id** : ArtifactId {id} — in … key". */
const typedBy = (session: CanvasSession, card: StructureNode): readonly ChoiceItem[] =>
  classifiersOf(session.content).flatMap((one) => (Array.isArray(one.fields['attributes'])
    ? one.fields['attributes'] : []).flatMap((item: unknown) => isRecord(item) && isRecord(item['type'])
    && item['type']['id'] === card.id
    ? [{ name: `${nameOf(one)}.${String(item['name'])}`,
      rest: ` : ${nameOf(card)}${keyWords(one, String(item['id']))}` }]
    : []))

/** Deleting a card that types fields: they stay, with their keys; the author chooses what types them (Q10). */
const typedChoice = (session: CanvasSession, card: StructureNode, typed: readonly ChoiceItem[]): ChoicePrompt => {
  const remove = (resolution: PartResolution): readonly PartCommand[] =>
    [{ op: 'diagram.part.remove', node: card.id, resolution }]
  const others = classifiersOf(session.content).filter((one) => one.id !== card.id)
  const first = typed[0]?.name.split('.').slice(1).join('.') ?? ''
  return {
    title: `Delete ${nameOf(card)}?`,
    lead: `${typed.length} field${typed.length === 1 ? ' on this diagram is' : 's on this diagram are'} typed by it:`,
    items: typed,
    question: 'The fields and the keys stay. What should the fields be typed by?',
    options: [
      { label: 'Leave them untyped', detail: `they read “${first}” with no type until you choose one`,
        commands: remove({ choice: 'clear-references' }) },
      ...(others.length ? [{ label: 'Retype them to…', detail: null, values: others.map((one) => ({
        label: nameOf(one), commands: remove({ choice: 'retarget-references', to: one.id }) })) }] : []),
    ],
    action: `Delete ${nameOf(card)}`,
  }
}

const relationLines = (session: CanvasSession, card: StructureNode): readonly string[] =>
  linksOf(session.content, card.id).map((link) =>
    `${named(session.content, link.source)} — ${connectionTypeLabel(link.connection)} → ${
      named(session.content, link.target)}`)

/** Deleting a card: refused where another diagram types by it (DT-24); else at once, after counting its relations, or
 * after choosing what its typed fields become. */
export const deleteCardEntry = (session: CanvasSession, card: StructureNode): AddEntry => {
  const label = `Delete ${nameOf(card)}…`
  const blocked = deletionBlocked(card)
  if (blocked) return { kind: CLASSIFIER, label, key: 'Del', danger: true, commands: [], follow: { blocked } }
  const typed = typedBy(session, card)
  const relations = relationLines(session, card)
  if (typed.length) {
    return { kind: CLASSIFIER, label, key: 'Del', danger: true, commands: [],
      follow: { choice: typedChoice(session, card, typed) } }
  }
  const remove: readonly PartCommand[] = [{ op: 'diagram.part.remove', node: card.id }]
  if (!relations.length) {
    return { kind: CLASSIFIER, label, key: 'Del', danger: true, commands: remove, tells: `${nameOf(card)} deleted.` }
  }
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
