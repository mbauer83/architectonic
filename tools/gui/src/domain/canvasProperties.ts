/**
 * The Properties panel of a structure canvas (CC-L8, SQ-8): the fields of the one selected node, each with the part
 * commands an edit of it proposes, and the in-place naming a new or renamed node gets (SQ-2, CC-K7 `F2`).
 *
 * Names no diagram type: a type's canvas builds its sheet from the properties its declaration serves
 * (`declaredFields`) and adds what only it can say (a sort chooser's choices, an activation's words).
 */
import type { PartCommand } from '../ports/diagramWriteBodies'
import type { Confirmation } from './canvasMenu'
import type { DiagramOwnEntityTypePropertySpec } from './schemas/diagram-types'
import type { StructureNode } from './structureOffers'
import { capitalised, kindWords } from './words'

/**
 * One choice of a choice field: its value, what it reads, and the commands choosing it makes — asked first, where
 * choosing it takes other things away (a kind change that orphans a card's rows, DT-7).
 */
export interface FieldChoice {
  readonly value: string
  readonly label: string
  readonly commands: readonly PartCommand[]
  readonly asks?: Confirmation
}

export type PropertyField =
  | { readonly control: 'text'; readonly key: string; readonly label: string; readonly value: string
    readonly edit: (value: string) => readonly PartCommand[] }
  | { readonly control: 'choice'; readonly key: string; readonly label: string; readonly value: string
    readonly choices: readonly FieldChoice[] }
  | { readonly control: 'check'; readonly key: string; readonly label: string; readonly value: boolean
    /** Why it cannot be set here; null where it can. */
    readonly unavailable: string | null
    readonly edit: (value: boolean) => readonly PartCommand[] }
  | { readonly control: 'binding'; readonly key: string; readonly label: string; readonly value: string | null
    /** The model element types it may represent. */
    readonly accepts: readonly string[]
    readonly edit: (id: string | null) => readonly PartCommand[] }
  | { readonly control: 'line'; readonly key: string; readonly label: string; readonly value: string }

/** What the panel shows for a selected node: its name as the heading, its kind as the tag, its fields. */
export interface PropertiesSheet {
  readonly heading: string
  readonly kind: string
  readonly fields: readonly PropertyField[]
}

/**
 * Naming a node in place (SQ-2, `F2`): the words the field opens with, a list of values under it where the type has
 * one (a lifeline's kinds), and the commands what is typed and chosen propose — none where nothing changed.
 */
export interface InPlaceNaming {
  readonly node: string
  readonly value: string
  readonly choice: { readonly values: readonly string[]; readonly current: string } | null
  /** What is typed in the further fields arrives in `also`, by field; a field left empty is kept empty. */
  readonly edit: (typed: string, chosen: string | null, also?: Readonly<Record<string, string>>)
    => readonly PartCommand[]
  /** What to say under the field of what is typed, without refusing it (a name the workspace has, W333). */
  readonly warn?: (typed: string) => string | null
  /** The first field's name where it is not "Name" ("Condition"). */
  readonly label?: string
  /**
   * Further fields of the same node typed in the same strip, `Tab` between them (a decision's then and else labels,
   * AC-11). Any of them, and the first, may be kept empty: nothing is invented, and the empty one stays marked.
   */
  readonly also?: readonly NamingField[]
  /** The node named next when `Tab` leaves the last field (the second of two new lanes, AC-2). */
  readonly next?: string
}

/** A further field in a naming strip: the node's field, its name, and what it holds now. */
export interface NamingField {
  readonly field: string
  readonly label: string
  readonly value: string
}

const textOf = (node: StructureNode, field: string): string =>
  (typeof node.fields[field] === 'string' ? String(node.fields[field]) : '')

/**
 * Naming a node by several of its fields in one strip (AC-11): the first is `field`, the others `also`; what is typed
 * and differs from what the node holds is one edit. Empty is allowed and kept — the declaration marks what it requires.
 */
export const stripNaming = (
  node: StructureNode, field: { readonly field: string; readonly label: string },
  also: readonly { readonly field: string; readonly label: string }[],
): InPlaceNaming => ({
  node: node.id, value: textOf(node, field.field), choice: null, label: field.label,
  also: also.map((one) => ({ ...one, value: textOf(node, one.field) })),
  edit: (typed, _chosen, more = {}) => {
    const typedFields: Readonly<Record<string, string>> = { ...more, [field.field]: typed }
    const fields = Object.fromEntries(Object.entries(typedFields)
      .map(([key, value]) => [key, value.trim()] as const)
      .filter(([key, value]) => value !== textOf(node, key)))
    return Object.keys(fields).length ? [{ op: 'diagram.part.edit', node: node.id, fields }] : []
  },
})

/** What the declaration serves about a kind: its properties and the model types it may represent. */
export interface DeclaredKind {
  readonly properties: readonly DiagramOwnEntityTypePropertySpec[]
  readonly represents: readonly string[]
}

const schemaWord = (schema: Readonly<Record<string, unknown>>, word: string): unknown => schema[word]

/** A declared property's JSON-schema type ("string", "boolean", "array", …); empty where it states none. */
export const propertyType = (schema: Readonly<Record<string, unknown>>): string => {
  const value = schemaWord(schema, 'type')
  return typeof value === 'string' ? value : ''
}

/** A declared property's enumerated values; empty where it is not an enumeration. */
export const propertyChoices = (schema: Readonly<Record<string, unknown>>): readonly string[] => {
  const value = schemaWord(schema, 'enum')
  return Array.isArray(value) ? value.filter((one): one is string => typeof one === 'string') : []
}

const words = (name: string): string => capitalised(kindWords(name))

const editOf = (node: string, field: string, value: unknown): readonly PartCommand[] =>
  [{ op: 'diagram.part.edit', node, fields: { [field]: value === '' ? null : value } }]

/**
 * The fields a node's declared properties give, in the order declared: an enumeration as a choice, a boolean as a
 * check, a string as text; arrays and the fields `skip` names are the type's to show (or not).
 */
export const declaredFields = (
  node: StructureNode, declared: DeclaredKind, skip: ReadonlySet<string> = new Set(),
): readonly PropertyField[] => declared.properties.filter((spec) => !skip.has(spec.name)).flatMap(
  (spec): PropertyField[] => {
    const type = propertyType(spec.schema)
    const value = node.fields[spec.name]
    const choices = propertyChoices(spec.schema)
    if (choices.length) {
      return [{ control: 'choice', key: spec.name, label: words(spec.name), value: typeof value === 'string'
        ? value : '', choices: choices.map((one) => ({ value: one, label: one,
        commands: editOf(node.id, spec.name, one) })) }]
    }
    if (type === 'boolean') {
      return [{ control: 'check', key: spec.name, label: words(spec.name), value: value === true, unavailable: null,
        edit: (next) => editOf(node.id, spec.name, next ? true : null) }]
    }
    if (type === 'string') {
      return [{ control: 'text', key: spec.name, label: words(spec.name), value: typeof value === 'string' ? value : '',
        edit: (next) => editOf(node.id, spec.name, next) }]
    }
    return []
  })

/** The *Represents* field where the kind may stand for a model element: the binding stored as `entity_id`. */
export const representsField = (node: StructureNode, declared: DeclaredKind): readonly PropertyField[] =>
  declared.represents.length === 0 ? [] : [{
    control: 'binding', key: 'entity_id', label: 'Represents', accepts: declared.represents,
    value: typeof node.fields['entity_id'] === 'string' ? node.fields['entity_id'] : null,
    edit: (id) => editOf(node.id, 'entity_id', id ?? ''),
  }]

/** Naming by one field of the node, and optionally choosing another's value from a list under it. */
export const fieldNaming = (
  node: StructureNode, field: string, choice: { readonly field: string; readonly values: readonly string[]
    readonly current: string } | null,
): InPlaceNaming => {
  const value = typeof node.fields[field] === 'string' ? String(node.fields[field]) : ''
  return {
    node: node.id, value, choice: choice ? { values: choice.values, current: choice.current } : null,
    edit: (typed, chosen) => {
      const name = typed.trim()
      const fields = {
        ...(name && name !== value ? { [field]: name } : {}),
        ...(choice && chosen !== null && chosen !== choice.current ? { [choice.field]: chosen } : {}),
      }
      return Object.keys(fields).length ? [{ op: 'diagram.part.edit', node: node.id, fields }] : []
    },
  }
}
