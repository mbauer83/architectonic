/**
 * Diagrams an edit session creates at Save (SQ-26 "+ New sequence diagram '…', opened after Save"). Until Save a part
 * names its new diagram by an id the session minted for it; Save creates each new diagram the session's commands still
 * name — undoing the step that named one takes its creation with it — and writes the commands with the real ids in
 * the placeholders' places. The only place a part names another diagram is a field value, so only fields are read and
 * rewritten.
 */
import type { PartCommand } from '../ports/diagramWriteBodies'

/** A diagram the session will create at Save: the id its parts name it by until then, its name and its type. */
export interface PendingDiagram {
  readonly id: string
  readonly name: string
  readonly diagramType: string
}

/** Every string a field value holds, however deep in lists and records. */
const stringsIn = (value: unknown): readonly string[] => {
  if (typeof value === 'string') return [value]
  if (Array.isArray(value)) return value.flatMap(stringsIn)
  return value !== null && typeof value === 'object' ? Object.values(value).flatMap(stringsIn) : []
}

/** The value with every string that is a placeholder replaced by its real id. */
const swapped = (value: unknown, ids: ReadonlyMap<string, string>): unknown => {
  if (typeof value === 'string') return ids.get(value) ?? value
  if (Array.isArray(value)) return value.map((one) => swapped(one, ids))
  return value !== null && typeof value === 'object'
    ? Object.fromEntries(Object.entries(value).map(([key, one]) => [key, swapped(one, ids)])) : value
}

const fieldsOf = (command: PartCommand): Readonly<Record<string, unknown>> | undefined =>
  command.op === 'diagram.part.create' || command.op === 'diagram.part.edit' ? command.fields : undefined

/** The pending diagrams `commands` still name, in the order they were made. */
export const namedBy = (
  commands: readonly PartCommand[], pending: readonly PendingDiagram[],
): readonly PendingDiagram[] => {
  const named = new Set(commands.flatMap((command) => stringsIn(fieldsOf(command) ?? {})))
  return pending.filter((one) => named.has(one.id))
}

const swappedFields = (
  fields: Readonly<Record<string, unknown>>, ids: ReadonlyMap<string, string>,
): Readonly<Record<string, unknown>> =>
  Object.fromEntries(Object.entries(fields).map(([key, value]) => [key, swapped(value, ids)]))

/** The commands with each placeholder replaced by the id its diagram was created with. */
export const withCreatedIds = (
  commands: readonly PartCommand[], ids: ReadonlyMap<string, string>,
): readonly PartCommand[] => commands.map((command): PartCommand => {
  switch (command.op) {
    case 'diagram.part.create':
      return command.fields ? { ...command, fields: swappedFields(command.fields, ids) } : command
    case 'diagram.part.edit':
      return { ...command, fields: swappedFields(command.fields, ids) }
    default:
      return command
  }
})
