/**
 * Arranging several shapes of a data-type picture at once (DT-28, as B107 does for ArchiMate): the selected cards,
 * packages and diamonds moved together by one drag, and lined up or spread out from the selection's menu. Where each
 * goes is decided by the canvas's own align and distribute (`layoutIntents`, held equal to the server's); a package
 * carries what it holds by the same distance, as a single move does.
 */
import type { PictureReading } from '../../../domain/canvasPicture'
import type { Extent, Point } from '../../../domain/layout/geometry'
import {
  type AlignEdge, type DistributeAxis, LEAST_TO_ALIGN, LEAST_TO_DISTRIBUTE, aligned, distributed,
} from '../../../domain/layout/layoutIntents'
import { type LayoutStep, type PlacedAt, placedFrom } from '../../../domain/layout/sessionLayout'
import type { AddEntry } from '../../../domain/partCommands'
import type { StructureContent } from '../../../domain/structureOffers'
import type { CanvasSession } from '../../lib/structureCanvases'
import { CLASSIFIER, MEMBER, NARY, PACKAGE } from './datatypeContent'

/** The kinds that are placed on the picture: what a drag, an arrow, align and distribute move. */
export const MOVABLE: ReadonlySet<string> = new Set([CLASSIFIER, PACKAGE, NARY])

/** `node` and everything a package holds, however deep: what moves when it moves. */
export const carried = (content: StructureContent, node: string): readonly string[] => [node,
  ...content.links.filter((link) => link.connection === MEMBER && link.target === node)
    .flatMap((link) => (link.source === node ? [] : carried(content, link.source)))]

/** Each node of `moves` and what it carries, placed by that node's own travel from where the picture draws it. */
export const placedBy = (
  content: StructureContent, reading: PictureReading, moves: ReadonlyMap<string, Point>,
): Readonly<Record<string, PlacedAt>> => Object.fromEntries([...moves].flatMap(([node, by]) =>
  carried(content, node).flatMap((one) => {
    const box = reading.places.find((place) => place.node === one)?.box
    return box ? [[one, placedFrom(box, by.x, by.y)] as const] : []
  })))

/** The selected nodes that move, less any a selected package already carries. */
export const movedTogether = (content: StructureContent, nodes: readonly string[]): readonly string[] => {
  const movable = nodes.filter((node) => MOVABLE.has(content.nodes.find((one) => one.id === node)?.kind ?? ''))
  return movable.filter((node) => !movable.some((other) => other !== node && carried(content, other).includes(node)))
}

/** Where `nodes` are drawn, as extents by node. */
const extentsOf = (reading: PictureReading, nodes: readonly string[]): ReadonlyMap<string, Extent> =>
  new Map(nodes.flatMap((node) => {
    const box = reading.places.find((place) => place.node === node)?.box
    return box ? [[node, { left: box.x, top: box.y, right: box.x + box.width, bottom: box.y + box.height }] as const]
      : []
  }))

/** The step moving each of `nodes` to its corner in `corners`, carrying what packages hold. */
const toCorners = (
  content: StructureContent, reading: PictureReading, extents: ReadonlyMap<string, Extent>,
  corners: ReadonlyMap<string, Point>,
): LayoutStep => ({ kind: 'place', elements: placedBy(content, reading, new Map([...corners].map(([node, at]) => {
  const extent = extents.get(node)
  return [node, { x: at.x - (extent?.left ?? at.x), y: at.y - (extent?.top ?? at.y) }]
}))) })

const ALIGNS: readonly (readonly [AlignEdge, string])[] = [
  ['left', 'Align left edges'], ['centre_x', 'Align centres'], ['right', 'Align right edges'],
  ['top', 'Align top edges'], ['centre_y', 'Align middles'], ['bottom', 'Align bottom edges'],
]
const SPREADS: readonly (readonly [DistributeAxis, string])[] = [
  ['x', 'Distribute horizontally'], ['y', 'Distribute vertically'],
]

/** The selection menu's arranging entries: align from two shapes, distribute from three; none for fewer. */
export const arrangingEntries = (
  nodes: readonly string[], session: CanvasSession, reading: PictureReading | null,
): readonly AddEntry[] => {
  const moved = movedTogether(session.content, nodes)
  const extents = reading ? extentsOf(reading, moved) : new Map<string, Extent>()
  if (!reading || extents.size < LEAST_TO_ALIGN) return []
  const entry = (label: string, corners: ReadonlyMap<string, Point>): AddEntry => ({
    kind: CLASSIFIER, label, commands: [], says: label, layout: toCorners(session.content, reading, extents, corners),
  })
  return [
    ...ALIGNS.map(([edge, label]) => entry(label, aligned(extents, edge))),
    ...(extents.size < LEAST_TO_DISTRIBUTE ? [] : SPREADS.map(([axis, label]) => entry(label,
      distributed(extents, axis)))),
  ]
}
