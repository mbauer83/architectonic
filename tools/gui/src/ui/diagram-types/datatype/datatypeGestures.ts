/**
 * The drags a data-type picture starts (DT-12, DT-20): from a card's edge to another card draws a relation — the
 * ghost line follows the pointer, the card under it is outlined, and releasing there opens the relation chooser for
 * the pair; from inside a card into a package makes it a member there, and out onto the paper ends its membership.
 */
import type { PictureBox, PictureReading } from '../../../domain/canvasPicture'
import type { StructureNode } from '../../../domain/structureOffers'
import type {
  CanvasGesture, CanvasSession, CanvasWhere, GestureAt, PicturePoint,
} from '../../lib/structureCanvases'
import { CLASSIFIER, MEMBER, PACKAGE, nameOf, packageOf } from './datatypeContent'
import { relationChooser } from './datatypeRelations'

/** How close to a card's border a press starts a relation rather than moving the card. */
const EDGE = 7

const nearEdge = (box: PictureBox, at: PicturePoint): boolean =>
  Math.min(at.x - box.x, box.x + box.width - at.x, at.y - box.y, box.y + box.height - at.y) <= EDGE

const centre = (box: PictureBox): PicturePoint => ({ x: box.x + box.width / 2, y: box.y + box.height / 2 })

const nodeAt = (session: CanvasSession, where: CanvasWhere): StructureNode | null =>
  session.content.nodes.find((node) => node.id === where.place?.node) ?? null

/** Drawing a relation from `source`, whose card is drawn in `box`. */
const relationDrag = (session: CanvasSession, source: StructureNode, box: PictureBox): CanvasGesture => ({
  over: (where, at): GestureAt | null => {
    const target = nodeAt(session, where)
    const ghost = { line: { x1: centre(box).x, y1: centre(box).y, x2: at.x, y2: at.y }, tone: 'ghost' as const }
    if (!target || target.kind !== CLASSIFIER || !where.place) return { refused: 'draw it onto another card',
      marks: [ghost] }
    return { says: `${nameOf(source)} → ${nameOf(target)}`, marks: [ghost, { box: where.place.box, tone: 'target' }],
      release: { follow: { chooser: relationChooser(session, source, target) } } }
  },
})

/** Moving `card` into the package under the pointer, or out of the one it is in onto the paper. */
const membershipDrag = (session: CanvasSession, card: StructureNode, reading: PictureReading): CanvasGesture => {
  const holder = packageOf(session.content, card.id)
  const member = session.content.links.find((link) => link.connection === MEMBER && link.source === card.id)
  const leave = member ? [{ op: 'diagram.part.disconnect' as const, link: member.id }] : []
  return {
    over: (where): GestureAt | null => {
      const under = nodeAt(session, where)
      const pkg = under?.kind === PACKAGE ? under
        : under ? session.content.nodes.find((node) => node.id === packageOf(session.content, under.id)) ?? null : null
      const box = pkg ? reading.places.find((place) => place.node === pkg.id)?.box : undefined
      if (pkg && box && pkg.id !== holder) {
        return { says: `Into ${nameOf(pkg)}`, marks: [{ box, tone: 'target' }], release: { commands: [...leave,
          { op: 'diagram.part.connect', link: session.mint(MEMBER), connection: MEMBER, source: card.id,
            target: pkg.id }] } }
      }
      if (!pkg && !under && holder) {
        return { says: `Out of ${nameOf(session.content.nodes.find((node) => node.id === holder) ?? card)}`,
          marks: [], release: { commands: leave } }
      }
      return null
    },
  }
}

export const datatypePressAt = (
  where: CanvasWhere, at: PicturePoint, reading: PictureReading, session: CanvasSession,
): CanvasGesture | null => {
  const card = nodeAt(session, where)
  if (!card || card.kind !== CLASSIFIER || !where.place) return null
  return nearEdge(where.place.box, at) ? relationDrag(session, card, where.place.box)
    : membershipDrag(session, card, reading)
}
