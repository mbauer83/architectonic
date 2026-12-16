/**
 * The data-type canvas's Properties panel and in-place naming (DT-5, DT-7, DT-13 … DT-15, CC-L8): a card's Name,
 * Kind, Abstract, Role and Package; a relation's kind, label and its two ends side by side — multiplicity, role,
 * navigable, qualifier; a package's name. A new card or package is named where it is drawn.
 *
 * A kind change that leaves the card's rows with no place (fields on a primitive, literals off an enumeration) asks
 * first and takes them away in the same step (`kindChange`), so the step never stands refused.
 */
import {
  type InPlaceNaming, type PropertiesSheet, type PropertyField, fieldNaming,
} from '../../../domain/canvasProperties'
import type { StructureLink, StructureNode } from '../../../domain/structureOffers'
import type { CanvasSession } from '../../lib/structureCanvases'
import {
  CLASSIFIER, CLASSIFIER_KINDS, KIND_NAMES, MEMBER, NARY, PACKAGE, editPart, isRecord, kindOf, linkOf, named, nameOf,
  packageOf, rowCollection,
} from './datatypeContent'
import { ENDED } from './datatypeEnds'
import { rowOf } from './datatypeRows'
import { kindChange } from './datatypeKindChange'
import { nameClash } from './workspaceClassifiers'
import { connectionTypeLabel } from '../../../domain/connectionTypeLabel'

const textOf = (fields: Readonly<Record<string, unknown>>, key: string): string =>
  (typeof fields[key] === 'string' ? String(fields[key]) : '')

const text = (id: string, fields: Readonly<Record<string, unknown>>, key: string, label: string): PropertyField => ({
  control: 'text', key, label, value: textOf(fields, key),
  edit: (value) => [editPart(id, { [key]: value.trim() === '' ? null : value.trim() })],
})

const check = (id: string, fields: Readonly<Record<string, unknown>>, key: string, label: string): PropertyField => ({
  control: 'check', key, label, value: fields[key] === true, unavailable: null,
  edit: (value) => [editPart(id, { [key]: value ? true : null })],
})

/** The kind choice: a change that orphans what the card holds asks first, and removes it with the change (DT-7). */
const kindField = (session: CanvasSession, card: StructureNode): PropertyField => ({
  control: 'choice', key: 'classifier_kind', label: 'Kind', value: kindOf(card),
  choices: CLASSIFIER_KINDS.map((kind) => {
    const change = kindChange(session, card, kind)
    return { value: kind, label: KIND_NAMES[kind], commands: change.commands, ...(change.asks ? { asks: change.asks }
      : {}) }
  }),
})

const packageField = (session: CanvasSession, card: StructureNode): PropertyField => {
  const member = session.content.links.find((link) => link.connection === MEMBER && link.source === card.id)
  const leave = member ? [{ op: 'diagram.part.disconnect' as const, link: member.id }] : []
  return {
    control: 'choice', key: 'package', label: 'Package', value: packageOf(session.content, card.id) ?? '',
    choices: [{ value: '', label: '(none)', commands: leave },
      ...session.content.nodes.filter((node) => node.kind === PACKAGE).map((pkg) => ({
        value: pkg.id, label: nameOf(pkg), commands: [...leave, { op: 'diagram.part.connect' as const,
          link: session.mint(MEMBER), connection: MEMBER, source: card.id, target: pkg.id }] }))],
  }
}

/** One end of a relation: its multiplicity, role, whether it is navigable, its qualifier (DT-15). */
const endFields = (link: StructureLink, side: 'src' | 'tgt', end: string): readonly PropertyField[] => {
  const fields = link.fields ?? {}
  const stated = fields[`${side}_qualifiers`]
  const qualifiers: readonly unknown[] = Array.isArray(stated) ? stated : []
  const qualifier = qualifiers.filter(isRecord).map((one) => {
    const [name, type] = [one['name'], one['type']].map((value) => (typeof value === 'string' ? value : ''))
    return type ? `${name} : ${type}` : name
  }).join(', ')
  return [
    text(link.id, fields, `${side}_multiplicity`, `${end} end · Multiplicity`),
    text(link.id, fields, `${side}_role`, `${end} end · Role`),
    check(link.id, fields, `${side}_navigable`, `${end} end · Navigable`),
    { control: 'text', key: `${side}_qualifiers`, label: `${end} end · Qualifier`, value: qualifier,
      edit: (value) => [editPart(link.id, { [`${side}_qualifiers`]: value.trim() === '' ? null
        : value.split(',').map((one) => {
          const [name, type] = one.split(':').map((part) => part.trim())
          return type ? { name, type } : { name }
        }) })] },
  ]
}

const relationSheet = (session: CanvasSession, link: StructureLink): PropertiesSheet => ({
  heading: `${named(session.content, link.source)} → ${named(session.content, link.target)}`,
  kind: connectionTypeLabel(link.connection),
  fields: [
    { control: 'line', key: 'relation', label: 'Relation', value: connectionTypeLabel(link.connection) },
    ...(link.connection === 'dt-generalization' ? [] : [text(link.id, link.fields ?? {}, 'label', 'Label')]),
    ...(ENDED.includes(link.connection) ? [
      ...endFields(link, 'src', named(session.content, link.source)),
      ...endFields(link, 'tgt', named(session.content, link.target)),
    ] : []),
  ],
})

/** One row chosen on its own (DT-27): its name and multiplicity, a field's type said as it reads. */
const rowSheet = (session: CanvasSession, id: string): PropertiesSheet | null => {
  const found = rowOf(session, id)
  if (!found) return null
  const { card, row } = found
  const collection = rowCollection(card)
  const subEdit = (key: string) => (value: string) => [{ op: 'diagram.subpart.edit' as const, node: card.id,
    collection: collection ?? 'attributes', part: row.id,
    fields: { [key]: value.trim() === '' ? null : value.trim() } }]
  return collection === 'literals' ? { heading: row.name, kind: 'literal', fields: [] } : {
    heading: row.name, kind: 'field', fields: [
      { control: 'text', key: 'name', label: 'Name', value: row.name, edit: subEdit('name') },
      { control: 'line', key: 'type', label: 'Type', value: row.type || 'untyped' },
      { control: 'text', key: 'multiplicity', label: 'Multiplicity', value: row.multiplicity,
        edit: subEdit('multiplicity') },
    ] }
}

/** The Properties panel for one selected card, package, diamond, relation or row. */
export const datatypeProperties = (node: string, session: CanvasSession): PropertiesSheet | null => {
  const found = session.content.nodes.find((one) => one.id === node)
  if (!found) {
    const link = linkOf(session.content, node)
    return link ? relationSheet(session, link) : rowSheet(session, node)
  }
  switch (found.kind) {
    case CLASSIFIER: return { heading: nameOf(found), kind: KIND_NAMES[kindOf(found)].toLowerCase(), fields: [
      text(found.id, found.fields, 'label', 'Name'), kindField(session, found),
      check(found.id, found.fields, 'is_abstract', 'Abstract'), text(found.id, found.fields, 'role', 'Role'),
      packageField(session, found)] }
    case PACKAGE: return { heading: nameOf(found), kind: 'package', fields: [text(found.id, found.fields, 'label',
      'Name')] }
    case NARY: return { heading: 'N-ary association', kind: 'association', fields: [] }
    default: return { heading: nameOf(found), kind: session.labelOf(found.kind).toLowerCase(), fields: [] }
  }
}

/** Naming a card or a package in place (DT-5, `F2`); a card's name the workspace has is warned of (DT-6, W333). */
export const datatypeNaming = (node: string, session: CanvasSession): InPlaceNaming | null => {
  const found = session.content.nodes.find((one) => one.id === node)
  if (!found || (found.kind !== CLASSIFIER && found.kind !== PACKAGE)) return null
  const naming = fieldNaming(found, 'label', null)
  return found.kind === CLASSIFIER
    ? { ...naming, warn: (typed) => nameClash(session.content, session.primitives, found.id, typed) } : naming
}
