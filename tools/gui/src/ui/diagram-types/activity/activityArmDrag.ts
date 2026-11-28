/**
 * Re-pointing an arm of a decision, a switch or a fork by dragging its end on the picture (AC-17): a press at the
 * point an arm arrives at its step — the middle of the step's top edge, where the picture draws every flow into a
 * step — picks that arm up; over another step the target is outlined and the tag says where the arm would go
 * ("then → ‘Check’"), and releasing there points the arm at it, as "Point an arm elsewhere" does from the menu. A
 * target whose loop the drawing cannot express is marked and its tag says the rule's warning (W049); it is taken as
 * the menu takes it, since a warning never blocks (CC-B8): the server judges every target once the arm is picked up
 * (CC-B7, the module rules are not mirrored here), as it judges the menu's target list. Built on the canvas's own
 * reading of the picture, not on PlantUML's lines.
 */
import type { PictureBox, PictureReading } from '../../../domain/canvasPicture'
import type { StructureLink, StructureNode } from '../../../domain/structureOffers'
import type { CanvasGesture, CanvasSession, GestureAt, PicturePoint } from '../../lib/structureCanvases'
import { ARMS, nameOf, nodeOf, quoted, stepsOf } from './activityContent'
import { LOOPS, repointed } from './activityConnect'
import { armWords } from './activityDeletion'

/** How near the point an arm arrives at a press has to be to pick the arm up. */
export const ARM_END_REACH = 8

const BRANCHING = new Set(['decision', 'switch', 'fork'])

/** Where the picture draws a flow arriving at a step: the middle of its top edge. */
const arrivalOf = (box: PictureBox): PicturePoint => ({ x: box.x + box.width / 2, y: box.y })

const within = (one: PicturePoint, other: PicturePoint): boolean =>
  Math.hypot(one.x - other.x, one.y - other.y) <= ARM_END_REACH

/** The arm whose end is drawn at `at`, with the branching step it leaves; null where no arm ends there. */
export const armEndAt = (
  session: CanvasSession, reading: PictureReading, at: PicturePoint,
): { readonly arm: StructureLink; readonly from: StructureNode } | null => {
  const arms = session.content.links.filter((link) => ARMS.includes(link.connection)
    && BRANCHING.has(nodeOf(session.content, link.source)?.kind ?? ''))
  const arrived = reading.places.find((place) => within(arrivalOf(place.box), at)
    && arms.some((link) => link.target === place.node))
  const arm = arrived ? arms.find((link) => link.target === arrived.node) : undefined
  const from = arm ? nodeOf(session.content, arm.source) : null
  return arm && from ? { arm, from } : null
}

/** Dragging the end of `arm`, leaving `from`, to another step. */
export const armDrag = (session: CanvasSession, from: StructureNode, arm: StructureLink): CanvasGesture => {
  const targets = stepsOf(session.content).filter((one) => one.id !== from.id && one.id !== arm.target)
  const entries = targets.map((target) => repointed(session, from, arm, target))
  /** What the server says of each target, once it has answered: its warning, or null. */
  const warned = new Map<string, string | null>()
  void session.judge?.(entries, LOOPS).then((said) => said.forEach((one, index) => {
    const target = targets[index]
    if (target) warned.set(target.id, one)
  }))
  const words = armWords(from, arm)
  return {
    over: (where): GestureAt | null => {
      const index = targets.findIndex((one) => one.id === where.place?.node)
      const target = targets[index]
      const entry = entries[index]
      if (!target || !entry || !where.place) return null
      const warning = warned.get(target.id)
      const goes = `${words} → ${quoted(nameOf(target, session))}`
      return { says: warning ? `${goes} · ${warning}` : goes,
        marks: [{ box: where.place.box, tone: warning ? 'breach' : 'target' }], release: { commands: entry.commands } }
    },
  }
}

/** The arm drag a press at `at` starts, if an arm of a branching step ends there. */
export const armDragAt = (session: CanvasSession, reading: PictureReading, at: PicturePoint): CanvasGesture | null => {
  const found = armEndAt(session, reading, at)
  return found ? armDrag(session, found.from, found.arm) : null
}
