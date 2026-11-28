/**
 * The activity canvas's Properties panel and in-place naming (AC-7, AC-24, CC-L8): a lane's Name and Represents; a
 * step's declared fields (an action's label, a decision's condition and arm labels, a switch's expression, an end's
 * kind, an object's state), its Lane — choosing another moves it there, same place in the flow (AC-20) — and what
 * it represents. A new step is named where it is drawn, by the field its kind is named by.
 */
import {
  type InPlaceNaming, type PropertiesSheet, type PropertyField, declaredFields, fieldNaming, representsField,
  stripNaming,
} from '../../../domain/canvasProperties'
import type { CanvasSession } from '../../lib/structureCanvases'
import { LANE, isStep, laneOf, lanesOf, moveToLane, nameOf, nodeOf } from './activityContent'

/** The field each kind is named by. */
const NAME_FIELD: Readonly<Record<string, string>> = { decision: 'condition', switch: 'expression', note: 'text' }
const nameField = (kind: string): string => NAME_FIELD[kind] ?? 'label'

/** Fields shown in other words, or not at all. */
const SHOWN_ELSEWHERE = new Set(['entity_id', 'link', 'type'])

const laneField = (session: CanvasSession, node: string): PropertyField[] => {
  const lane = laneOf(session.content, node)
  return lane ? [{ control: 'choice', key: 'lane', label: session.labelOf(LANE), value: lane,
    choices: lanesOf(session.content).map((one) => ({ value: one.id, label: nameOf(one),
      commands: one.id === lane ? [] : [moveToLane(session, node, one.id)] })) }] : []
}

/** The Properties panel for a selected node of an activity diagram. */
export const activityProperties = (id: string, session: CanvasSession): PropertiesSheet | null => {
  const node = nodeOf(session.content, id)
  if (!node) return null
  const declared = session.declared(node.kind)
  const named = nameField(node.kind)
  const nameText: PropertyField = { control: 'text', key: named, label: node.kind === LANE ? 'Name'
    : named === 'label' ? 'Label' : named.charAt(0).toUpperCase() + named.slice(1),
  value: typeof node.fields[named] === 'string' ? String(node.fields[named]) : '',
  edit: (value) => [{ op: 'diagram.part.edit', node: id, fields: { [named]: value } }] }
  const rest = declaredFields(node, declared, new Set([...SHOWN_ELSEWHERE, named]))
  return {
    heading: nameOf(node, session),
    kind: session.labelOf(node.kind).toLowerCase(),
    fields: [
      ...(node.kind === 'fork' ? [] : [nameText]),
      ...(isStep(node) ? [{ control: 'line', key: 'kind', label: 'Kind', value: session.labelOf(node.kind) } as const]
        : []),
      ...rest,
      ...laneField(session, id),
      ...representsField(node, declared),
    ],
  }
}

/**
 * Naming a node in place: by the field its kind is named by; a fork and an end have none. A decision is named in one
 * strip — Condition, then, else (AC-11, A8) — none invented; a lane's `Tab` goes on to the lane to its right (AC-2).
 */
export const activityNaming = (id: string, session: CanvasSession): InPlaceNaming | null => {
  const node = nodeOf(session.content, id)
  if (!node || ['fork', 'end'].includes(node.kind)) return null
  if (node.kind === 'decision') {
    return stripNaming(node, { field: 'condition', label: 'Condition' },
      [{ field: 'then_label', label: 'then' }, { field: 'else_label', label: 'else' }])
  }
  const lanes = lanesOf(session.content)
  const right = node.kind === LANE ? lanes[lanes.findIndex((lane) => lane.id === id) + 1] : undefined
  return { ...fieldNaming(node, nameField(node.kind), null), ...(right ? { next: right.id } : {}) }
}
