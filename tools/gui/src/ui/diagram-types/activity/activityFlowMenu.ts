/**
 * The menu of a "+" on a flow (AC-3, AC-8, sketch `00-02-act`): the step kinds that may go there, each inserted in
 * the "+"'s own lane and named in place, and a note on the step before it. An object node only on a plain flow, an end
 * only where nothing follows (OD-norefuse: nothing else is listed).
 */
import type { AddEntry } from '../../../domain/partCommands'
import type { InsertionPoint } from '../../../domain/canvasPicture'
import type { StructureNode } from '../../../domain/structureOffers'
import type { CanvasMenu, CanvasSession } from '../../lib/structureCanvases'
import {
  type InsertPlace, NOTE, STEP_KINDS, createNote, insertStep, isStep, named, nodeOf, quoted,
} from './activityContent'
import { flowPoint, insertPlace } from './activityPoints'

/** The key each inserted kind is offered under. */
const KEYS: Readonly<Record<string, string>> = { action: 'A', decision: 'D', fork: 'F' }
/** The kinds named in place once they are drawn: what has words of its own. */
const NAMED = new Set(['action', 'decision', 'switch', 'object_node'])

const offers = (session: CanvasSession, kind: string): boolean => session.structure.kinds.includes(kind)

export const noteEntry = (session: CanvasSession, step: StructureNode, side: 'left' | 'right'): AddEntry => {
  const made = createNote(session, step.id, side)
  return { kind: NOTE, label: `Note on ${quoted(named(session, step.id))}${side === 'left' ? ', left' : ''}`,
    commands: [made], ...(made.op === 'diagram.part.create' ? { names: made.node } : {}) }
}

/** How an end ends (AC-15): the declared kinds, each with what it means; chosen as the end is made. */
const ENDS: readonly { readonly kind: string; readonly label: string }[] = [
  { kind: 'stop', label: 'Stop — the activity ends' },
  { kind: 'kill', label: 'Kill — the activity is aborted' },
  { kind: 'detach', label: 'Detach — only this flow ends' },
]

/** An end, its kind chosen in a further menu rather than set afterwards in the panel (AC-15). */
const endEntry = (session: CanvasSession, place: InsertPlace): AddEntry => ({
  kind: 'end', label: `${session.labelOf('end')}…`, commands: [], follow: { menu: {
    heading: `${session.labelOf('end')}: how does it end?`,
    entries: ENDS.map((one) => ({ kind: 'end', label: one.label,
      commands: insertStep(session, 'end', place, { end_kind: one.kind }) })),
  } },
})

export const flowMenu = (session: CanvasSession, point: InsertionPoint): CanvasMenu => {
  const flow = flowPoint(point)
  const place = flow ? insertPlace(session.content, flow) : null
  if (!place) return { heading: point.heading, entries: [] }
  const before = nodeOf(session.content, place.link?.source ?? place.after)
  const plainFlow = place.link === null || ['step-flow', 'object-flow'].includes(place.link.connection)
  const fromObject = before?.kind === 'object_node'
  const kinds = STEP_KINDS.filter((kind) => offers(session, kind)
    && (kind !== 'end' || place.link === null)
    && (kind !== 'object_node' || (plainFlow && !fromObject))
    && (!fromObject || kind === 'action'))
  const noted = before !== null && session.content.links.some((link) => link.target === before.id
    && link.connection === 'step-note-of')
  return {
    heading: point.heading,
    entries: [
      ...kinds.map((kind): AddEntry => {
        if (kind === 'end') return endEntry(session, place)
        const commands = insertStep(session, kind, place)
        const made = commands.find((one) => one.op === 'diagram.part.create')
        return { kind, label: session.labelOf(kind), ...(KEYS[kind] ? { key: KEYS[kind] } : {}), commands,
          ...(made?.op === 'diagram.part.create' && NAMED.has(kind) ? { names: made.node } : {}) }
      }),
      ...(before && isStep(before) && !noted && offers(session, NOTE) ? [noteEntry(session, before, 'right')] : []),
    ],
  }
}
