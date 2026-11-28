/**
 * The drags a data-type picture starts (DT-12, DT-20, DT-28): from a card's edge to another card draws a relation —
 * the ghost line follows the pointer, the card under it is outlined, and releasing there opens the relation chooser
 * for the pair; from inside a card, a package's box or an n-ary diamond, the drag moves it (free layout) — the
 * outline follows the pointer, and a package carries what it holds. Dropped inside a package's box, a card or a
 * package also joins it; dropped outside the package it was in, it leaves it (a package is a box in the 0.12.0 sense,
 * DT-20). Moving is one step with its membership change, so one Undo takes both back. A press on a row's grip — the
 * strip at the card's left where its visibility mark is — drags the row along its card instead (DT-11): a slot line
 * shows where it goes, tagged "path → 2nd (was 5th)".
 */
import { type PictureBox, type PictureReading, partAt } from '../../../domain/canvasPicture'
import type { LayoutStep, PlacedAt } from '../../../domain/layout/sessionLayout'
import type { StructureContent, StructureNode } from '../../../domain/structureOffers'
import type { PartCommand } from '../../../ports/diagramWriteBodies'
import type {
  CanvasArrow, CanvasGesture, CanvasSession, CanvasStep, CanvasWhere, GestureAt, PicturePoint,
} from '../../lib/structureCanvases'
import { CLASSIFIER, MEMBER, NARY, PACKAGE, nameOf, packageOf } from './datatypeContent'
import { MOVABLE, carried, movedTogether, placedBy } from './datatypeArranging'
import { resizeAt } from './datatypeResize'
import { linePressAt } from './datatypeLines'
import { relationChooser } from './datatypeRelations'
import { rowMovedTo, rowOf } from './datatypeRows'

/** How close to a card's border a press starts a relation rather than moving the card. */
const EDGE = 7

/** How wide a row's grip is: the strip at the card's left its visibility mark is drawn in. */
const GRIP = 16

/** How far one arrow moves a card, as ArchiMate's arrows do: one grid step. */
export const GRID = 10

const nearEdge = (box: PictureBox, at: PicturePoint): boolean =>
  Math.min(at.x - box.x, box.x + box.width - at.x, at.y - box.y, box.y + box.height - at.y) <= EDGE

const centre = (box: PictureBox): PicturePoint => ({ x: box.x + box.width / 2, y: box.y + box.height / 2 })

const inside = (box: PictureBox, at: PicturePoint): boolean =>
  at.x >= box.x && at.x <= box.x + box.width && at.y >= box.y && at.y <= box.y + box.height

const nodeAt = (session: CanvasSession, where: CanvasWhere): StructureNode | null =>
  session.content.nodes.find((node) => node.id === where.place?.node) ?? null

const nodeNamed = (content: StructureContent, id: string): StructureNode | undefined =>
  content.nodes.find((node) => node.id === id)

/** `nodes`, each with what it carries, placed `dx`, `dy` from where the picture draws them. */
const placements = (
  session: CanvasSession, reading: PictureReading, nodes: readonly string[], dx: number, dy: number,
): Readonly<Record<string, PlacedAt>> => placedBy(session.content, reading,
  new Map(nodes.map((node) => [node, { x: dx, y: dy }])))

/** The innermost package whose box holds `at`, other than those the drag carries. */
const packageUnder = (
  session: CanvasSession, reading: PictureReading, at: PicturePoint, carriedNodes: readonly string[],
): StructureNode | null => {
  const under = reading.places
    .filter((place) => place.kind === PACKAGE && !carriedNodes.includes(place.node) && inside(place.box, at))
    .sort((one, other) => one.box.width * one.box.height - other.box.width * other.box.height)[0]
  return under ? nodeNamed(session.content, under.node) ?? null : null
}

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

/** The membership commands that put `node` into `into` (null: on the paper), from the package it is in now. */
const regrouped = (session: CanvasSession, node: string, into: string | null): readonly PartCommand[] => {
  const member = session.content.links.find((link) => link.connection === MEMBER && link.source === node)
  const leave: PartCommand[] = member ? [{ op: 'diagram.part.disconnect', link: member.id }] : []
  return into === null ? leave : [...leave,
    { op: 'diagram.part.connect', link: session.mint(MEMBER), connection: MEMBER, source: node, target: into }]
}

/** Moving `node` — and, for a package, what it holds — by the pointer's travel from `start`. */
const moveDrag = (
  session: CanvasSession, node: StructureNode, box: PictureBox, start: PicturePoint, reading: PictureReading,
): CanvasGesture => {
  const moving = carried(session.content, node.id)
  const holder = packageOf(session.content, node.id)
  const joins = node.kind !== NARY
  return {
    over: (_where, at): GestureAt => {
      const [dx, dy] = [at.x - start.x, at.y - start.y]
      const layout: LayoutStep = { kind: 'place', elements: placements(session, reading, [node.id], dx, dy) }
      const ghost = { box: { ...box, x: box.x + dx, y: box.y + dy }, tone: 'zone' as const }
      const pkg = joins ? packageUnder(session, reading, at, moving) : null
      const pkgBox = pkg ? reading.places.find((place) => place.node === pkg.id)?.box : undefined
      if (pkg && pkgBox && pkg.id !== holder) {
        return { says: `Into ${nameOf(pkg)}`, marks: [ghost, { box: pkgBox, tone: 'target' }],
          release: { commands: regrouped(session, node.id, pkg.id), layout } }
      }
      if (!pkg && holder && joins) {
        const was = nodeNamed(session.content, holder)
        return { says: `Out of ${was ? nameOf(was) : holder}`, marks: [ghost],
          release: { commands: regrouped(session, node.id, null), layout } }
      }
      return { says: `Move ${node.kind === NARY ? 'the diamond' : nameOf(node)}`, marks: [ghost],
        release: { commands: [], layout } }
    },
  }
}

/** Moving the selected `nodes` together by the pointer's travel from `start` (B107's multi-move): only moved, never
 * joining or leaving a package. */
const groupDrag = (
  session: CanvasSession, nodes: readonly string[], start: PicturePoint, reading: PictureReading,
): CanvasGesture => ({
  over: (_where, at): GestureAt => {
    const [dx, dy] = [at.x - start.x, at.y - start.y]
    const marks = nodes.flatMap((node) => {
      const box = reading.places.find((place) => place.node === node)?.box
      return box ? [{ box: { ...box, x: box.x + dx, y: box.y + dy }, tone: 'zone' as const }] : []
    })
    return { says: `Move ${nodes.length} shapes`, marks,
      release: { commands: [], layout: { kind: 'place', elements: placements(session, reading, nodes, dx, dy) } } }
  },
})

/** Dragging the row `row` of a card along it (DT-11): the position is where the pointer is among the other rows. */
const rowDrag = (session: CanvasSession, row: string, reading: PictureReading): CanvasGesture | null => {
  const found = rowOf(session, row)
  if (!found) return null
  const rows = (reading.parts ?? []).filter((part) => rowOf(session, part.node)?.card.id === found.card.id)
  return {
    over: (_where, at): GestureAt | null => {
      const to = rows.filter((part) => part.node !== row && part.box.y + part.box.height / 2 < at.y).length
      const step = rowMovedTo(row, to, session)
      if (!step || !('commands' in step)) return null
      const others = rows.filter((part) => part.node !== row)
      const above = others[to - 1]?.box
      const y = above ? above.y + above.height : (others[0]?.box.y ?? at.y)
      const across = rows[0]?.box
      const slot = { line: { x1: across?.x ?? at.x, y1: y, x2: (across?.x ?? at.x) + (across?.width ?? 0), y2: y },
        tone: 'slot' as const }
      return { says: step.says, marks: [slot], release: { commands: step.commands } }
    },
  }
}

export const datatypePressAt = (
  where: CanvasWhere, at: PicturePoint, reading: PictureReading, session: CanvasSession,
  selected: readonly string[] = [],
): CanvasGesture | null => {
  const line = linePressAt(at, reading, session, selected)
  if (line) return line
  const node = nodeAt(session, where)
  if (!node || !where.place || !MOVABLE.has(node.kind)) return null
  const resize = resizeAt(node.id, at, reading, session, selected)
  if (resize) return resize
  const together = selected.includes(node.id) ? movedTogether(session.content, selected) : []
  const fromLeft = at.x - where.place.box.x
  const row = node.kind === CLASSIFIER && fromLeft > EDGE && fromLeft <= GRIP ? partAt(reading, at.x, at.y) : null
  if (row) return rowDrag(session, row.node, reading)
  if (node.kind === CLASSIFIER && nearEdge(where.place.box, at)) return relationDrag(session, node, where.place.box)
  return together.length > 1 ? groupDrag(session, together, at, reading)
    : moveDrag(session, node, where.place.box, at, reading)
}

const STEPS: Readonly<Record<CanvasArrow, readonly [number, number]>> = {
  ArrowLeft: [-GRID, 0], ArrowRight: [GRID, 0], ArrowUp: [0, -GRID], ArrowDown: [0, GRID],
}

/** An arrow on a card, a package or a diamond moves it one grid step; a row's arrows walk the rows instead. */
export const datatypeNudge = (
  node: string, arrow: CanvasArrow, session: CanvasSession, reading: PictureReading,
): CanvasStep | null => {
  const moved = nodeNamed(session.content, node)
  if (!moved || !MOVABLE.has(moved.kind)) return null
  const [dx, dy] = STEPS[arrow]
  const elements = placements(session, reading, [node], dx, dy)
  return Object.keys(elements).length === 0 ? null
    : { commands: [], says: `Move ${moved.kind === NARY ? 'the diamond' : nameOf(moved)}`,
      layout: { kind: 'place', elements } }
}
