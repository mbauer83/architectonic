/**
 * The menus on a sequence diagram's fragments, notes and references (SQ-23, SQ-25, SQ-ref2): a fragment may gain an
 * operand (else) split at a message boundary — only where its operator takes more than one — change its operator,
 * be ungrouped (its messages stay), or go with its messages; a note or a reference may be renamed or deleted. A
 * fragment's Properties panel shows its operator and each operand's guard.
 */
import type { AddEntry } from '../../../domain/partCommands'
import type { PropertyField } from '../../../domain/canvasProperties'
import type { StructureNode } from '../../../domain/structureOffers'
import type { CanvasMenu, CanvasSession } from '../../lib/structureCanvases'
import { editPart, messagesOf, removePart } from './sequenceContent'
import { nameOf } from './sequencePicture'

/** Operators that take one operand or more (S11); every other takes exactly one. */
const SEVERAL = ['alt', 'par', 'seq', 'strict']
const ALL = ['alt', 'opt', 'loop', 'par', 'break', 'critical', 'group', 'seq', 'strict', 'neg', 'assert', 'ignore',
  'consider']

type Operand = Readonly<Record<string, unknown>>
const operandsOf = (node: StructureNode): readonly Operand[] =>
  (Array.isArray(node.fields['operands']) ? node.fields['operands'] : [])
    .filter((one): one is Operand => typeof one === 'object' && one !== null)

const quoted = (text: string): string => `‘${text.length > 24 ? `${text.slice(0, 23)}…` : text}’`
const plural = (count: number, noun: string): string => `${count} ${noun}${count === 1 ? '' : 's'}`

/** The messages from an operand's first to its last, in time order. */
const covered = (session: CanvasSession, operand: Operand): readonly StructureNode[] => {
  const messages = messagesOf(session.content)
  const start = messages.findIndex((one) => one.id === operand['start_message_id'])
  const end = messages.findIndex((one) => one.id === operand['end_message_id'])
  return start >= 0 && end >= start ? messages.slice(start, end + 1) : []
}

/** "Add operand (else) after ‘…’": the last operand split after each of its messages but its last. */
const operandEntries = (session: CanvasSession, fragment: StructureNode): AddEntry[] => {
  const operands = operandsOf(fragment)
  const last = operands.at(-1)
  if (!SEVERAL.includes(String(fragment.fields['kind'])) || !last) return []
  const messages = covered(session, last)
  const splits = messages.slice(0, -1).map((message, index): AddEntry => ({
    kind: 'grouping', label: `after ${quoted(nameOf(message))}`,
    commands: [editPart(fragment.id, { operands: [...operands.slice(0, -1),
      { ...last, end_message_id: message.id }, { guard: 'else', start_message_id: messages[index + 1].id,
        end_message_id: last['end_message_id'] }] })],
  }))
  return splits.length === 0 ? [] : [{ kind: 'grouping', label: 'Add operand (else) after…', commands: [],
    follow: { menu: { heading: 'Add operand (else) after', entries: splits } } }]
}

const operatorEntry = (fragment: StructureNode): AddEntry => {
  const many = operandsOf(fragment).length > 1
  const now = String(fragment.fields['kind'])
  return { kind: 'grouping', label: 'Change operator ▸', commands: [], follow: { menu: { heading: 'Operator',
    entries: ALL.filter((kind) => kind !== now && (!many || SEVERAL.includes(kind))).map((kind) => ({
      kind: 'grouping', label: kind, commands: [editPart(fragment.id, { kind })] })) } } }
}

/** "alt [schema valid]": a fragment named by its operator and its first guard. */
export const fragmentHeading = (fragment: StructureNode): string => {
  const guard = String(operandsOf(fragment)[0]?.['guard'] ?? '')
  return `${String(fragment.fields['kind'])}${guard ? ` [${guard}]` : ''}`
}

/** The Properties panel of a fragment (SQ-23): its operator, and each operand's guard with the messages it spans. */
export const fragmentFields = (session: CanvasSession, fragment: StructureNode): readonly PropertyField[] => {
  const operands = operandsOf(fragment)
  const now = String(fragment.fields['kind'])
  const span = (operand: Operand): string => {
    const messages = covered(session, operand)
    const [first, last] = [messages[0], messages.at(-1)]
    return first && last ? ` · ${quoted(nameOf(first))}${first === last ? '' : ` – ${quoted(nameOf(last))}`}` : ''
  }
  return [
    { control: 'choice', key: 'kind', label: 'Operator', value: now,
      choices: ALL.filter((kind) => kind === now || operands.length <= 1 || SEVERAL.includes(kind))
        .map((kind) => ({ value: kind, label: kind, commands: [editPart(fragment.id, { kind })] })) },
    ...operands.map((operand, index): PropertyField => ({
      control: 'text', key: `operand-${index}`, label: `Operand ${index + 1}${span(operand)}`,
      value: String(operand['guard'] ?? ''),
      edit: (guard) => [editPart(fragment.id, { operands: operands.map((one, at) =>
        (at === index ? { ...one, guard: guard.trim() } : one)) })],
    })),
  ]
}

export const fragmentMenu = (session: CanvasSession, fragment: StructureNode): CanvasMenu => {
  const inside = operandsOf(fragment).flatMap((one) => covered(session, one))
  return {
    heading: fragmentHeading(fragment),
    entries: [
      ...operandEntries(session, fragment),
      operatorEntry(fragment),
      { kind: 'grouping', label: 'Ungroup', commands: [removePart(fragment.id)] },
      { kind: 'grouping', label: `Delete fragment and its ${plural(inside.length, 'message')}`, key: 'Del',
        danger: true, commands: [removePart(fragment.id), ...inside.map((one) => removePart(one.id))] },
    ],
  }
}

/** A note or a reference: what it says is renamed in place (`F2`); it may be deleted. */
export const annotationMenu = (session: CanvasSession, node: StructureNode): CanvasMenu => {
  const words = session.labelOf(node.kind)
  const said = typeof node.fields['text'] === 'string' ? node.fields['text'] : nameOf(node)
  return {
    heading: `${words} ${quoted(said)}`,
    entries: [{ kind: node.kind, label: `Delete ${words.toLowerCase()}`, key: 'Del', danger: true,
      commands: [removePart(node.id)] }],
  }
}
