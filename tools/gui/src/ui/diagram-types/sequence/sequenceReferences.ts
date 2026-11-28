/**
 * References on a sequence canvas (SQ-26, SQ-ref2): a reference covers lifelines and points at a stored sequence
 * diagram — "Reference over…" opens the form with the lifelines under the pointer (or selected) checked and a
 * type-ahead over the stored sequence diagrams; its menu offers changing what it refers to; its panel shows Refers
 * to, Covers and After; and it is opened explicitly (`linkOf`).
 */
import type { DiagramLinkForm, LinkedDiagram } from '../../../domain/canvasMenu'
import type { InsertionAt } from '../../../domain/canvasPicture'
import type { PropertyField } from '../../../domain/canvasProperties'
import type { AddEntry } from '../../../domain/partCommands'
import type { StructureNode } from '../../../domain/structureOffers'
import type { CanvasSession } from '../../lib/structureCanvases'
import { createAnchored, editPart, lifelinesOf, messagesOf, named } from './sequenceContent'
import { nameOf } from './sequencePicture'

export const REFERENCE = 'interaction_use'
const SEQUENCE = 'sequence'

const linkForm = (
  session: CanvasSession, checked: readonly string[], current: LinkedDiagram | null,
  make: DiagramLinkForm['make'],
): DiagramLinkForm => ({
  title: `${session.labelOf(REFERENCE)} over`, partsLabel: 'Covers', diagramType: SEQUENCE,
  diagramNoun: 'sequence diagram', current, make,
  parts: lifelinesOf(session.content).map((one) => ({ id: one.id, label: nameOf(one),
    checked: checked.includes(one.id) })),
})

/** "Reference over…": the form, with `checked` covered to begin with; it is created after `at`. */
export const referenceEntry = (
  session: CanvasSession, label: string, checked: readonly string[], at: InsertionAt | null,
): AddEntry => ({
  kind: REFERENCE, label, commands: [],
  follow: { link: linkForm(session, checked, null, (lifelines, diagram) => [createAnchored(session, REFERENCE,
    { label: diagram.name, refers_to: diagram.id, lifeline_ids: [...lifelines] }, at)]) },
})

/** The lifeline at `index` and its neighbours: what a reference over the pointer's stem covers to begin with. */
export const aroundLifeline = (session: CanvasSession, index: number): readonly string[] =>
  lifelinesOf(session.content).slice(Math.max(0, index - 1), index + 2).map((one) => one.id)

const coveredOf = (node: StructureNode): readonly string[] =>
  (Array.isArray(node.fields['lifeline_ids']) ? node.fields['lifeline_ids'] : []).map(String)

/** The stored diagram a reference points at, or null where it names none. */
export const linkOf = (node: StructureNode): LinkedDiagram | null => {
  const id = node.fields['refers_to']
  return node.kind === REFERENCE && typeof id === 'string' && id ? { id, name: nameOf(node) } : null
}

/** "Refers to…" on an existing reference: the same form, its lifelines and its diagram filled in. */
export const refersToEntry = (session: CanvasSession, node: StructureNode): AddEntry => ({
  kind: REFERENCE, label: 'Refers to…', commands: [],
  follow: { link: linkForm(session, coveredOf(node), linkOf(node), (lifelines, diagram) => [editPart(node.id,
    { label: diagram.name, refers_to: diagram.id, lifeline_ids: [...lifelines] })]) },
})

/** What a reference refers to, in its panel: a new diagram is said to be one, since it exists only once saved. */
const refersTo = (session: CanvasSession, node: StructureNode): string => {
  const target = linkOf(node)
  if (!target) return 'nothing yet'
  return session.isNewDiagram(target.id) ? `${target.name} (new — created at Save)` : target.name
}

/** The panel of a reference (SQ-ref2): what it refers to, the lifelines it covers, the message it follows. */
export const referenceFields = (session: CanvasSession, node: StructureNode): readonly PropertyField[] => {
  const covered = coveredOf(node)
  const order = lifelinesOf(session.content).filter((one) => covered.includes(one.id))
  const after = messagesOf(session.content).findIndex((one) => one.id === node.fields['after_message_id'])
  return [
    { control: 'line', key: 'refers_to', label: 'Refers to', value: refersTo(session, node) },
    { control: 'line', key: 'lifeline_ids', label: 'Covers', value: order.length > 2
      ? `${nameOf(order[0])} … ${nameOf(order[order.length - 1])} (${order.length})`
      : order.map((one) => named(session.content, one.id)).join(', ') },
    { control: 'line', key: 'after_message_id', label: 'After', value: after < 0 ? 'the start'
      : `${after + 1} · ${nameOf(messagesOf(session.content)[after])}` },
  ]
}
