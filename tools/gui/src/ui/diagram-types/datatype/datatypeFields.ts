/**
 * Adding a field to a card in one line (DT-8 … DT-10): `name : Type [mult]` parsed as typed. `:` opens type
 * suggestions — the type's primitives, then this diagram's classifiers — and `[` the usual multiplicities; a name the
 * card already has is refused under the entry; a type nobody declared offers to create it here as a data type in the
 * same step, or to keep it unresolved (E332 says so until it is declared). An enumeration's card takes a literal: a
 * name alone.
 */
import type { EntrySuggestion, LineEntry } from '../../../domain/canvasMenu'
import { multiplicityProblem } from '../../../domain/multiplicity'
import type { StructureNode } from '../../../domain/structureOffers'
import type { CanvasSession } from '../../lib/structureCanvases'
import {
  KIND_NAMES, classifiersOf, createClassifier, createRow, kindOf, nameOf, rowCollection, rowsOf,
} from './datatypeContent'

/** The multiplicities `[` suggests (Q14). */
export const MULTIPLICITIES = ['1', '0..1', '*', '1..*'] as const

interface Typed { readonly name: string; readonly type: string | null; readonly multiplicity: string | null }

/** `name : Type [mult]` read as far as it is typed; a part not begun is null. */
export const readField = (line: string): Typed => {
  const [head, ...rest] = line.split('[')
  const multiplicity = rest.length ? rest.join('[').replace(/\]\s*$/, '').trim() : null
  const colon = head.indexOf(':')
  return { name: (colon < 0 ? head : head.slice(0, colon)).trim(),
    type: colon < 0 ? null : head.slice(colon + 1).trim(), multiplicity }
}

const written = ({ name, type, multiplicity }: Typed): string =>
  `${name}${type !== null ? ` : ${type}` : ''}${multiplicity !== null ? ` [${multiplicity}]` : ''}`

/** The types a field may name: primitives, then this diagram's classifiers that are not the card itself. */
const typeChoices = (session: CanvasSession, card: StructureNode) => [
  ...session.primitives.map((name) => ({ label: name, note: 'primitive', value: { kind: 'primitive', name } })),
  ...classifiersOf(session.content).filter((one) => one.id !== card.id).map((one) => ({
    label: nameOf(one), note: KIND_NAMES[kindOf(one)].toLowerCase(), value: { kind: 'classifier', id: one.id } })),
]

const suggestions = (session: CanvasSession, card: StructureNode, line: string): readonly EntrySuggestion[] => {
  const typed = readField(line)
  if (typed.multiplicity !== null) {
    return MULTIPLICITIES.filter((one) => one.startsWith(typed.multiplicity ?? ''))
      .map((one) => ({ label: one, note: 'multiplicity', text: written({ ...typed, multiplicity: one }) }))
  }
  if (typed.type === null) return []
  const begun = typed.type.toLowerCase()
  return typeChoices(session, card).filter((one) => one.label.toLowerCase().startsWith(begun))
    .map((one) => ({ label: one.label, note: one.note, text: written({ ...typed, type: one.label }) }))
}

const fieldEntry = (session: CanvasSession, card: StructureNode, index: number | null): LineEntry => ({
  title: `New field in ${nameOf(card)}`, placeholder: 'name : Type [multiplicity]', initial: '',
  keys: [{ key: ':', does: 'type' }, { key: '[', does: 'multiplicity' }, { key: 'Enter', does: 'add' },
    { key: 'Esc', does: 'cancel' }],
  suggest: (line) => suggestions(session, card, line),
  warn: () => null,
  make: (line) => {
    const typed = readField(line)
    if (!typed.name) return { refused: 'Type the field’s name first.' }
    if (rowsOf(session.content, card).some((row) => row.name === typed.name)) {
      return { refused: `${nameOf(card)} already has a field ‘${typed.name}’.` }
    }
    const problem = multiplicityProblem(typed.multiplicity ?? '')
    if (problem) return { refused: `‘${typed.multiplicity}’ is not a multiplicity. ${problem}.` }
    const multiplicity = typed.multiplicity ?? undefined
    const add = (type: unknown) => createRow(session, card, { name: typed.name, type, multiplicity }, index)
    if (!typed.type) return { commands: [add(undefined)].flatMap((one) => one ?? []) }
    const known = typeChoices(session, card).find((one) => one.label.toLowerCase() === typed.type?.toLowerCase())
    if (known) return { commands: [add(known.value)].flatMap((one) => one ?? []) }
    const made = createClassifier(session, 'datatype', { label: typed.type })
    return { choices: [
      { label: `+ Create data type ‘${typed.type}’ here, and use it`,
        commands: [made, add({ kind: 'classifier', id: made.node })].flatMap((one) => one ?? []) },
      { label: `Keep ‘${typed.type}’ unresolved — E332 until it is declared`,
        commands: [add({ kind: 'primitive', name: typed.type })].flatMap((one) => one ?? []) },
    ] }
  },
})

const literalEntry = (session: CanvasSession, card: StructureNode, index: number | null): LineEntry => ({
  title: `New literal in ${nameOf(card)}`, placeholder: 'NAME', initial: '',
  keys: [{ key: 'Enter', does: 'add' }, { key: 'Esc', does: 'cancel' }],
  suggest: () => [], warn: () => null,
  make: (line) => {
    const name = line.trim()
    if (!name) return { refused: 'Type the literal first.' }
    if (rowsOf(session.content, card).some((row) => row.name === name)) {
      return { refused: `${nameOf(card)} already has a literal ‘${name}’.` }
    }
    return { commands: [createRow(session, card, { name }, index)].flatMap((one) => one ?? []) }
  },
})

/** The entry that adds a row to `card` at `index` (null: last), or null where its kind takes no rows (a primitive). */
export const rowEntry = (session: CanvasSession, card: StructureNode, index: number | null): LineEntry | null => {
  switch (rowCollection(card)) {
    case 'attributes': return fieldEntry(session, card, index)
    case 'literals': return literalEntry(session, card, index)
    case null: return null
  }
}
