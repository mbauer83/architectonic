/**
 * A card's rows as parts of their own (DT-11, DT-16, DT-27, CC-K5): `Enter` on a card goes into its rows — "In
 * Artifact, field 1 of 5: artifact_id : ArtifactId" — `↑`/`↓` walk them, `Alt`+`↑`/`↓` move one (said "path → 2nd
 * (was 5th)"), `Esc` goes back to the card; `Shift`+click picks several, whose menu does to them together what may be
 * done: make them the identity (replacing the one there is), a unique key of their own, move them, delete them. A
 * row's own menu is the card's at the boundary after it.
 */
import type { InsertionPoint } from '../../../domain/canvasPicture'
import type { AddEntry } from '../../../domain/partCommands'
import type { StructureNode } from '../../../domain/structureOffers'
import type { PartCommand } from '../../../ports/diagramWriteBodies'
import type { CanvasArrow, CanvasMenu, CanvasPart, CanvasSession, CanvasStep } from '../../lib/structureCanvases'
import {
  type CardRow, CLASSIFIER, ROW_JOIN, editPart, isRecord, nameOf, rowCollection, rowRef, rowsOf,
} from './datatypeContent'
import { cardMenu } from './datatypeCardMenus'
import { removeRows } from './datatypeDeletion'


/** The card and the row a row's id names, where `id` names a row of a card on the diagram. */
export const rowOf = (session: CanvasSession, id: string):
  { readonly card: StructureNode; readonly row: CardRow; readonly index: number } | null => {
  const at = id.indexOf(ROW_JOIN)
  const card = at < 0 ? undefined
    : session.content.nodes.find((one) => one.kind === CLASSIFIER && one.id === id.slice(0, at))
  const rows = card ? rowsOf(session.content, card) : []
  const index = rows.findIndex((row) => row.id === id.slice(at + ROW_JOIN.length))
  return card && index >= 0 ? { card, row: rows[index], index } : null
}

const ORDINALS = ['1st', '2nd', '3rd']
const ordinal = (position: number): string => ORDINALS[position - 1] ?? `${position}th`
const noun = (card: StructureNode): string => (rowCollection(card) === 'literals' ? 'literal' : 'field')

/** The rows of a card, each with what is said on arriving at it. */
export const datatypeInside = (node: string, session: CanvasSession): readonly CanvasPart[] => {
  const card = session.content.nodes.find((one) => one.id === node && one.kind === CLASSIFIER)
  const rows = card ? rowsOf(session.content, card) : []
  return card ? rows.map((row, index) => ({ id: rowRef(card.id, row.id), says: `In ${nameOf(card)}, ${noun(card)} ${
    index + 1} of ${rows.length}: ${row.name}${row.type ? ` : ${row.type}` : ''}` })) : []
}

export const datatypeOutside = (id: string, session: CanvasSession): string | null =>
  rowOf(session, id)?.card.id ?? null

/** The row above or below, for `↑`/`↓` among a card's rows. */
export const rowNeighbour = (id: string, arrow: CanvasArrow, session: CanvasSession): string | null => {
  const found = rowOf(session, id)
  const by = arrow === 'ArrowDown' ? 1 : arrow === 'ArrowUp' ? -1 : 0
  const next = found && by ? rowsOf(session.content, found.card)[found.index + by] : undefined
  return found && next ? rowRef(found.card.id, next.id) : null
}

const moveCommand = (card: StructureNode, row: CardRow, to: number): PartCommand =>
  ({ op: 'diagram.subpart.move', node: card.id, collection: rowCollection(card) ?? 'attributes', part: row.id,
    to_index: to })

/** Moving a row to position `to` of its card, said as the tag says it: "path → 2nd (was 5th)"; null where the row is
 * there already or `id` is no row. The grip drag's step (DT-11), and the arrows' one place at a time. */
export const rowMovedTo = (id: string, to: number, session: CanvasSession): CanvasStep | null => {
  const found = rowOf(session, id)
  if (!found || to === found.index) return null
  if (to < 0 || to >= rowsOf(session.content, found.card).length) {
    return { refused: `${found.row.name} is already the ${to < 0 ? 'first' : 'last'} ${noun(found.card)}` }
  }
  return { commands: [moveCommand(found.card, found.row, to)],
    says: `${found.row.name} → ${ordinal(to + 1)} (was ${ordinal(found.index + 1)})` }
}

/** Moving a row one place up or down (`Alt`+`↑`/`↓`). */
export const rowStep = (id: string, arrow: CanvasArrow, session: CanvasSession): CanvasStep | null => {
  const found = rowOf(session, id)
  if (!found || (arrow !== 'ArrowUp' && arrow !== 'ArrowDown')) return null
  return rowMovedTo(id, found.index + (arrow === 'ArrowDown' ? 1 : -1), session)
}

/** The menu at one row: the card's at the boundary after it. */
export const rowMenu = (session: CanvasSession, id: string): CanvasMenu | null => {
  const found = rowOf(session, id)
  if (!found) return null
  const after: InsertionPoint = { id: rowRef(found.card.id, `${found.index + 1}`), x: 0, y: 0,
    container: found.card.id, at: { index: found.index + 1 },
    heading: `Inside ${nameOf(found.card)}, after ‘${found.row.name}’` }
  return cardMenu(session, found.card, after)
}

const keysOf = (card: StructureNode): readonly unknown[] =>
  (Array.isArray(card.fields['unique_keys']) ? card.fields['unique_keys'] : []).filter(isRecord)

/** The menu for several rows of one card (DT-16): "2 FIELDS OF CONNECTION". */
export const rowsMenu = (session: CanvasSession, ids: readonly string[]): CanvasMenu | null => {
  const found = ids.map((id) => rowOf(session, id))
  const card = found[0]?.card
  if (!card || found.some((one) => one === null || one.card.id !== card.id)) return null
  const chosen = found.flatMap((one) => (one ? [one] : [])).sort((a, b) => a.index - b.index)
  const rows = chosen.map((one) => one.row)
  const count = rows.length
  const held = Array.isArray(card.fields['identity']) ? card.fields['identity'] : []
  const identity = rowsOf(session.content, card).filter((row) => held.includes(row.id)).map((row) => row.name)
  const last = rowsOf(session.content, card).length - 1
  const moved = (by: number): readonly PartCommand[] => (by < 0 ? chosen : [...chosen].reverse())
    .map((one) => moveCommand(card, one.row, one.index + by))
  const words = noun(card)
  const entries: AddEntry[] = [
    ...(rowCollection(card) === 'attributes' ? [
      { kind: 'attribute', key: 'K',
        label: `Make identity${identity.length ? ` (replaces ${identity.join(', ')})` : ''}`,
        commands: [editPart(card.id, { identity: rows.map((row) => row.id) })] },
      { kind: 'attribute', label: 'Add a unique key', commands: [editPart(card.id, { unique_keys: [...keysOf(card),
        { attribute_ids: rows.map((row) => row.id) }] })] },
    ] : []),
    ...(chosen[0].index > 0 ? [{ kind: 'attribute', label: 'Move up', key: 'Alt+↑', commands: moved(-1) }] : []),
    ...((chosen.at(-1)?.index ?? last) < last
      ? [{ kind: 'attribute', label: 'Move down', key: 'Alt+↓', commands: moved(1) }] : []),
    { kind: CLASSIFIER, label: `Delete ${count} ${words}s`, key: 'Del', danger: true, commands: removeRows(card, rows),
      tells: `${count} ${words}s deleted.` },
  ]
  return { heading: `${count} ${words}s of ${nameOf(card)}`, entries }
}
