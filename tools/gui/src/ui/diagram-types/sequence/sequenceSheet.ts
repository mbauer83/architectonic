/**
 * The sequence canvas's Properties panel and in-place naming (SQ-2, SQ-8, SQ-12, SQ-20, CC-L8): a lifeline's Name,
 * Kind and Represents; a message's ends, sort, label and the two activation flags in words ("activate Model
 * Verifier", "close Write Request Queue's activation" — unavailable, with why, where nothing is open); every other
 * kind its declared fields. A new lifeline is named where it is drawn, with its kinds listed under the name.
 */
import {
  type DeclaredKind, type InPlaceNaming, type PropertiesSheet, type PropertyField, declaredFields, fieldNaming,
  propertyChoices, representsField,
} from '../../../domain/canvasProperties'
import type { StructureNode } from '../../../domain/structureOffers'
import type { PartCommand } from '../../../ports/diagramWriteBodies'
import type { CanvasSession } from '../../lib/structureCanvases'
import {
  FROM, LIFELINE, MESSAGE, TO, editPart, endOf, lifelinesOf, messagesOf, named, openActivations, operandsOf, sortOf,
} from './sequenceContent'
import { nameOf } from './sequencePicture'
import { sortChoices } from './sequenceSorts'
import { fragmentFields, fragmentHeading } from './sequenceFragmentMenus'
import { REFERENCE, referenceFields } from './sequenceReferences'

/** The field a kind is named by: what a note says, what anything else is called. */
const nameField = (kind: string): string => (kind === 'note' ? 'text' : 'label')
/** Fields that point at other parts by id: the type shows them in words, or not at all. */
const BY_ID = new Set(['after_message_id', 'first_lifeline_id', 'last_lifeline_id', 'refers_to', 'entity_id'])

const text = (node: StructureNode, field: string, label: string): PropertyField => ({
  control: 'text', key: field, label, value: typeof node.fields[field] === 'string' ? String(node.fields[field]) : '',
  edit: (value) => [editPart(node.id, { [field]: value.trim() === '' ? null : value })],
})

const kindChoices = (declared: DeclaredKind): readonly string[] =>
  propertyChoices(declared.properties.find((spec) => spec.name === 'participant_type')?.schema ?? {})

const lifelineSheet = (lifeline: StructureNode, session: CanvasSession): readonly PropertyField[] => {
  const declared = session.declared(LIFELINE)
  return [
    text(lifeline, 'label', 'Name'),
    ...declaredFields(lifeline, declared, BY_ID).map((field): PropertyField => (
      field.control === 'choice' && field.key === 'participant_type'
        ? { ...field, label: 'Kind', value: field.value || 'participant' } : field)),
    ...representsField(lifeline, declared),
  ]
}

/** Re-pointing one end of a message to another lifeline (the panel's From / To). */
const endChoices = (session: CanvasSession, message: StructureNode, connection: string) =>
  lifelinesOf(session.content).map((lifeline) => ({
    value: lifeline.id, label: nameOf(lifeline),
    commands: [{ op: 'diagram.part.move', node: message.id,
      ends: [{ connection, node: lifeline.id, link: session.mint(`${message.id}-${connection}`) }] }] as PartCommand[],
  }))

const activationFields = (session: CanvasSession, message: StructureNode): readonly PropertyField[] => {
  const index = messagesOf(session.content).indexOf(message)
  const target = endOf(session.content, message.id, TO)
  const source = endOf(session.content, message.id, FROM)
  const closes = message.fields['deactivate_source'] === true
  const open = source !== null && (openActivations(session.content, index).get(source) ?? 0) > 0
  const sort = sortOf(message)
  return [
    { control: 'check', key: 'activate_target', label: `activate ${named(session.content, target)}`,
      value: message.fields['activate_target'] === true,
      unavailable: target === null || ['lost', 'return', 'destroy'].includes(sort)
        ? 'an activation opens on the message’s receiver' : null,
      edit: (on) => [editPart(message.id, { activate_target: on ? true : null })] },
    { control: 'check', key: 'deactivate_source', label: `close ${named(session.content, source)}’s activation`,
      value: closes,
      unavailable: closes || open ? null : `${named(session.content, source)} has no open activation here`,
      edit: (on) => [editPart(message.id, { deactivate_source: on ? true : null })] },
  ]
}

const messageSheet = (message: StructureNode, session: CanvasSession): readonly PropertyField[] => {
  const from = endOf(session.content, message.id, FROM)
  const to = endOf(session.content, message.id, TO)
  const sorts = sortChoices(session, message)
  return [
    ...(from ? [{ control: 'choice', key: 'from', label: 'From', value: from,
      choices: endChoices(session, message, FROM) } as const] : []),
    ...(to ? [{ control: 'choice', key: 'to', label: 'To', value: to,
      choices: endChoices(session, message, TO) } as const] : []),
    sorts.length > 1
      ? { control: 'choice', key: 'arrow', label: 'Sort', value: sortOf(message), choices: sorts }
      : { control: 'line', key: 'arrow', label: 'Sort', value: sortOf(message) },
    text(message, 'label', 'Label'),
    ...activationFields(session, message),
  ]
}

/** The Properties panel for a selected node of a sequence diagram. */
export const sequenceProperties = (id: string, session: CanvasSession): PropertiesSheet | null => {
  const node = session.content.nodes.find((one) => one.id === id)
  if (!node) return null
  const kind = session.labelOf(node.kind).toLowerCase()
  switch (node.kind) {
    case LIFELINE: return { heading: nameOf(node), kind, fields: lifelineSheet(node, session) }
    case MESSAGE: {
      const label = typeof node.fields['label'] === 'string' && node.fields['label'] ? node.fields['label'] : ''
      return { heading: label || `Message ${messagesOf(session.content).indexOf(node) + 1}`, kind,
        fields: messageSheet(node, session) }
    }
    case 'grouping': return { heading: fragmentHeading(node), kind, fields: fragmentFields(session, node) }
    case REFERENCE: return { heading: nameOf(node), kind, fields: referenceFields(session, node) }
    default: {
      const field = nameField(node.kind)
      return { heading: typeof node.fields[field] === 'string' && node.fields[field] ? String(node.fields[field])
        : session.labelOf(node.kind), kind,
      fields: declaredFields(node, session.declared(node.kind), BY_ID) }
    }
  }
}

/** The guard of a fragment's first operand, typed in place (SQ-23). */
const guardNaming = (node: StructureNode): InPlaceNaming => {
  const operands = operandsOf(node)
  const first = operands[0] ?? {}
  const value = typeof first['guard'] === 'string' ? first['guard'] : ''
  return { node: node.id, value, choice: null, edit: (typed) => typed.trim() === value ? []
    : [editPart(node.id, { operands: [{ ...first, guard: typed.trim() }, ...operands.slice(1)] })] }
}

/** Naming a node in place: a lifeline with its kinds listed under the name (SQ-2), a fragment by its guard. */
export const sequenceNaming = (id: string, session: CanvasSession): InPlaceNaming | null => {
  const node = session.content.nodes.find((one) => one.id === id)
  if (!node) return null
  if (node.kind === 'grouping') return guardNaming(node)
  const kinds = node.kind === LIFELINE ? kindChoices(session.declared(LIFELINE)) : []
  const current = typeof node.fields['participant_type'] === 'string' ? String(node.fields['participant_type'])
    : 'participant'
  return fieldNaming(node, nameField(node.kind),
    kinds.length ? { field: 'participant_type', values: kinds, current } : null)
}
