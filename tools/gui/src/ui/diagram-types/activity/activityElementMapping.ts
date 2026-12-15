import {
  type DiagramMapContext, type DiagramElementMap, registerElementMap, sentinelTarget,
} from '../../lib/diagramViewerExtensions'
import type { PictureBox, PicturePlace } from '../../../domain/canvasPicture'
import { buildAliasToId } from '../../lib/diagramAliases'
import { shapeBoxOf } from '../../lib/svgShapeBox'
import { drawnActivityFlows } from './activityDrawnFlows'
import { gatherFlowLines } from './activityFlowLines'
import { barsIn, readActivityPicture } from './activityPicture'

/** A step's attached note as stored in the diagram-entities payload. */
export type StepNote = { side: string; text: string }

/**
 * The activity module's diagram-only types whose label the renderer wraps in a sentinel link, so a
 * diagram-local one can be resolved by its `display_alias`.
 *
 * Every kind whose label or title the renderer wraps: lanes, actions, decisions, switches, object nodes and the two
 * groupings. `fork` and `end` are absent because
 * PlantUML accepts no link on them — `fork [[url]]` is a syntax error, which `_step_links.py` records
 * — so a fork bears no sentinel to resolve. `swimlane` was absent for no reason: the renderer emits
 * `|[[arch://author Author]]|` and PlantUML renders a real anchor, but an unbound lane's sentinel is
 * its own local id, and without the lane's type here that id resolved to nothing and the anchor was
 * skipped. The header was a link that selected nothing.
 */
const _SENTINEL_BEARING_TYPES = new Set(['swimlane', 'action', 'decision', 'switch', 'object_node', 'partition',
  'interruptible_region'])

/**
 * Maps a sentinel value (either a bound entity's own artifact id, or a diagram-local step's
 * local id — see `_step_links.py`'s `sentinel_target`) to the artifact id the frontend should
 * select. A bound sentinel already IS the target artifact id; an unbound one is looked up by
 * the diagram-local placeholder entity's `display_alias` (`extract_diagram_entities` sets it
 * to the element's own local id), scoped to the types that bear a sentinel so a local id cannot
 * collide with something else's alias.
 */
type SentinelTarget = { artifactId: string; artifactType: string }

function buildSentinelIndex(entities: DiagramMapContext['entities']): Map<string, SentinelTarget> {
  const index = new Map<string, SentinelTarget>()
  for (const e of entities) {
    const target: SentinelTarget = { artifactId: e.artifact_id, artifactType: e.artifact_type }
    index.set(e.artifact_id, target)
    if (_SENTINEL_BEARING_TYPES.has(e.artifact_type) && e.display_alias) {
      index.set(e.display_alias, target)
    }
  }
  return index
}

/**
 * A lane header is a label in the lane band and has no shape of its own, so the shape-then-label
 * pairing below does not describe it. Measured on a real three-lane render: the first lane's anchor
 * happens to follow a `<polygon>` belonging to the content above it, so pairing would have adopted an
 * unrelated element and highlighted it whenever the lane was selected. The later two follow `<text>`
 * and would have paired with nothing — the same header behaving two ways in one diagram.
 */
const _TYPES_WITHOUT_A_SHAPE = new Set(['swimlane'])

const _SHAPE_TAGS = new Set(['rect', 'polygon'])

/**
 * The step's shape is the rect or polygon before the sentinel. A decision can also have the
 * text of its first branch between the polygon and the condition's sentinel.
 */
function stepShapeFor(a: SVGAElement, type: string): Element | null {
  let prev = a.previousElementSibling
  while (type === 'decision' && prev?.tagName.toLowerCase() === 'text') prev = prev.previousElementSibling
  return prev && _SHAPE_TAGS.has(prev.tagName.toLowerCase()) ? prev : null
}

/**
 * Activity diagrams: PlantUML's activity syntax gives fork no label/link position at all
 * (unselectable — see `_step_links.py`), and provides no `<g>` per step. The sentinel
 * `[[arch://…]]` link wraps the step's label (see `sentinel_wrapped`), so the `<a>` plus —
 * when structurally identifiable — the step's shape element (the rect/polygon PlantUML emits
 * immediately before the label) are the selectable, highlightable elements: clicking anywhere
 * on the step selects it, not only the label text.
 */
export function activityMapElements(svgRoot: SVGSVGElement, ctx: DiagramMapContext): DiagramElementMap {
  const nodes = new Map<string, Element[]>()
  const sentinelIndex = buildSentinelIndex(ctx.entities)

  for (const a of Array.from(svgRoot.querySelectorAll<SVGAElement>('a'))) {
    const sentinel = sentinelTarget(a)
    if (sentinel === null) continue
    const target = sentinelIndex.get(sentinel)
    if (!target) continue
    const elements = nodes.get(target.artifactId) ?? []
    const shape = _TYPES_WITHOUT_A_SHAPE.has(target.artifactType) ? null : stepShapeFor(a, target.artifactType)
    if (shape) elements.push(shape)
    elements.push(a)
    nodes.set(target.artifactId, elements)
  }

  return { nodes, ...mapActivityFlows(svgRoot, ctx, nodes) }
}

type Point = readonly [number, number]
type Segment = { element: Element, box: PictureBox, ends: readonly Point[] }

const inside = ([x, y]: Point, box: PictureBox, slack = 0): boolean =>
  x >= box.x - slack && x <= box.x + box.width + slack && y >= box.y - slack && y <= box.y + box.height + slack

const touches = (point: Point, box: PictureBox): boolean =>
  inside(point, box, 0.1) && !inside(point, box, -0.1)

/** PlantUML leaves activity connectors as ungrouped orthogonal line segments and separate arrowheads. */
const connectorInk = (svg: Element, tag: 'line' | 'polygon'): Element[] =>
  [...svg.querySelectorAll(`${tag}[style]`)].filter((element) =>
    (element.getAttribute('style') ?? '').split(';').some((declaration) => declaration.trim() === 'stroke-width:1'))

const segmentsIn = (svg: Element): Segment[] => connectorInk(svg, 'line').flatMap((element) => {
  const box = shapeBoxOf(element)
  return box && (box.width === 0 || box.height === 0) && box.width + box.height > 0
    ? [{ element, box, ends: [[box.x, box.y], [box.x + box.width, box.y + box.height]] }]
    : []
})

/** A junction has a segment endpoint on it. Crossing strokes with neither endpoint there stay independent. */
const joinedSegments = (segments: readonly Segment[], junctions: readonly Segment[],
  lanes: readonly PictureBox[]): ReadonlyMap<Segment, Segment[]> => {
  const columns = new Map<number, Segment[]>()
  const rows = new Map<number, Segment[]>()
  for (const segment of segments) {
    const [index, coordinate] = segment.box.width === 0 ? [columns, segment.box.x] : [rows, segment.box.y]
    index.set(coordinate, [...index.get(coordinate) ?? [], segment])
  }
  const joins = new Map(segments.map((segment): [Segment, Segment[]] => [segment, []]))
  const join = (first: Segment, second: Segment): void => {
    joins.get(first)?.push(second)
    joins.get(second)?.push(first)
  }
  for (const segment of segments) {
    for (const point of segment.ends) {
      for (const other of [...columns.get(point[0]) ?? [], ...rows.get(point[1]) ?? []]) {
        if (segment === other || !inside(point, other.box)) continue
        join(segment, other)
      }
    }
  }
  // PlantUML can leave a gap between the two stubs of a horizontal lane crossing.
  for (const [y, row] of rows) {
    const ordered = [...row].sort((a, b) => a.box.x - b.box.x)
    for (const [index, first] of ordered.entries()) {
      const second = ordered[index + 1]
      const end = first.box.x + first.box.width
      if (second && lanes.some((lane) => end < lane.x && lane.x < second.box.x
        && y >= lane.y && y <= lane.y + lane.height)) join(first, second)
    }
  }
  for (const junction of junctions) {
    const touching = segments.filter((segment) => segment.ends.some((point) => touches(point, junction.box)))
    joins.set(junction, touching)
    for (const segment of touching) joins.get(segment)?.push(junction)
  }
  return joins
}

/** The shortest run of strokes between two drawn ends. An implicit split or merge can be part of the run. */
const routeBetween = (source: PictureBox, targets: readonly PictureBox[], segments: readonly Segment[],
  joins: ReadonlyMap<Segment, Segment[]>): Segment[] => {
  const starts = segments.filter((segment) => segment.ends.some((point) => touches(point, source)))
  const previous = new Map<Segment, Segment | null>(starts.map((segment) => [segment, null]))
  for (const segment of starts) {
    if (segment.ends.some((point) => targets.some((target) => touches(point, target)))) {
      const path = [segment]
      for (let before = previous.get(segment); before; before = previous.get(before)) path.push(before)
      return path
    }
    for (const next of joins.get(segment) ?? []) {
      if (previous.has(next)) continue
      previous.set(next, segment)
      starts.push(next)
    }
  }
  return []
}

const activityLanes = (places: readonly PicturePlace[]): PictureBox[] =>
  places.filter((place) => place.kind === 'swimlane' && places.some((other) =>
    other.node === place.node && other.box.height < place.box.height)).map((place) => place.box)

const enclosed = (inner: PictureBox, outer: PictureBox): boolean => inner !== outer
  && inside([inner.x, inner.y], outer) && inside([inner.x + inner.width, inner.y + inner.height], outer)

/**
 * Place the unlabelled fork and end shapes using the activity picture reader's result. An end is its ring and the
 * dot inside it: the dot is where a click on its middle lands, and it fades with the ring.
 */
const mapUnlabelled = (svg: Element, places: readonly PicturePlace[], nodes: Map<string, Element[]>): void => {
  const shapes = [...svg.querySelectorAll('rect, ellipse')]
  for (const place of places) {
    if (place.kind !== 'fork' && place.kind !== 'end') continue
    const found = shapes.find((shape) => {
      const box = shapeBoxOf(shape)
      return box?.x === place.box.x && box.y === place.box.y
        && box.width === place.box.width && box.height === place.box.height
    })
    if (!found) continue
    const dots = place.kind === 'end' ? shapes.filter((shape) => shape.tagName.toLowerCase() === 'ellipse'
      && shape !== found && enclosed(shapeBoxOf(shape) ?? place.box, place.box)) : []
    nodes.set(place.node, [found, ...dots])
  }
}

function mapActivityFlows(svg: SVGSVGElement, context: DiagramMapContext,
  nodes: Map<string, Element[]>): Pick<DiagramElementMap, 'edges' | 'walked' | 'ink' | 'lines'> {
  const edges = new Map<string, Element[]>()
  const walked = new Map<string, Element[]>()
  if (!context.connections.length) return { edges }
  const ids = buildAliasToId(context.entities)
  const stated = context.connections.flatMap((connection) => {
    const source = ids.get(connection.source_alias ?? '')
    const target = ids.get(connection.target_alias ?? '')
    if (!source || !target || !('conn_type' in connection) || typeof connection.conn_type !== 'string') return []
    return [{
      artifact_id: connection.artifact_id, conn_type: connection.conn_type, source, target, of: connection.artifact_id,
    }]
  })
  const kinds = new Map(context.entities.map((entity) => [entity.artifact_id, entity.artifact_type]))
  // The picture's places are read from the flows as stated; its lines are matched to the flows as drawn.
  const placed = stated.map(({ artifact_id, conn_type, source, target }) =>
    ({ id: artifact_id, connection: conn_type, source, target }))
  // Each drawn flow keeps the stated one it is drawn for (`of`): a merge edge's, from every arm's end.
  const links = drawnActivityFlows(stated, (id) => kinds.get(id))
    .map(({ artifact_id, conn_type, source, target, of }) =>
      ({ id: artifact_id, connection: conn_type, source, target, of }))
  const entities = context.entities.map((entity) =>
    ({ id: entity.artifact_id, kind: entity.artifact_type,
      fields: { entity_id: entity.display_alias || entity.artifact_id } }))
  const places = readActivityPicture(svg, { links: placed, nodes: entities })?.places ?? []
  mapUnlabelled(svg, places, nodes)
  const boxes = new Map([...nodes].map(([id, shapes]) => [id, shapes.flatMap((shape) => shapeBoxOf(shape) ?? [])]))
  const segments = segmentsIn(svg)
  const heads = connectorInk(svg, 'polygon').flatMap((element) => {
    const box = shapeBoxOf(element)
    return box ? [{ element, box }] : []
  })
  const named = new Set([...nodes.values()].flat())
  // PlantUML draws the implicit merge and else-if diamonds without a sentinel, and the bar a fork's arms join at
  // without one. They join their incoming and outgoing strokes, while a shape named by a sentinel, or a fork's own
  // bar, terminates a relation.
  const diamonds = [...svg.querySelectorAll('polygon[style]')].filter((element) => element.getAttribute('style')
    ?.split(';').some((declaration) => declaration.trim() === 'stroke-width:0.5'))
  const junctions = [...diamonds, ...barsIn(svg)].flatMap((element) => {
    const box = shapeBoxOf(element)
    return box && !named.has(element) ? [{ element, box, ends: [] }] : []
  })
  // The start, and a stop the picture implies: circles no node is drawn as.
  const terminals = [...svg.querySelectorAll('ellipse')].filter((element) => !named.has(element))
  const joins = joinedSegments(segments, junctions, activityLanes(places))
  const drawnRoutes: { link: (typeof links)[number], route: Set<Segment> }[] = []
  for (const link of links) {
    const target = boxes.get(link.target) ?? []
    if (!target.length) continue
    const sources = boxes.get(link.source) ?? []
    const route = new Set(sources.flatMap((source) => routeBetween(source, target, segments, joins)))
    if (route.size === 0) continue
    drawnRoutes.push({ link, route })
    const ink = [...route].map((segment) => segment.element)
    for (const head of heads) {
      if ([...route].some((segment) => segment.ends.some((point) => inside(point, head.box)))) ink.push(head.element)
    }
    // Its lines are the stated connection's, which selecting one of them selects; a flow drawn in a merge edge's
    // place is walked by a reading under an id of its own.
    edges.set(link.of, [...new Set([...edges.get(link.of) ?? [], ...ink])])
    if (link.id !== link.of) walked.set(link.id, ink)
  }
  // A decision's arm label ("yes", "no") is drawn beside the line of its arm and belongs to it: it fades with it.
  for (const label of armLabels(svg, named)) {
    const nearest = nearestRoute(label, drawnRoutes)
    if (!nearest) continue
    const { link } = nearest
    edges.set(link.of, [...edges.get(link.of) ?? [], label.element])
    if (link.id !== link.of) walked.set(link.id, [...walked.get(link.id) ?? [], label.element])
  }
  // The strokes no flow is drawn along — from the start, to an implicit stop — step back with whatever a
  // reading does not reach, rather than stand at full strength against the steps they meet; and so do the start,
  // the stop, and a junction no flow is drawn through.
  const matched = new Set([...edges.values()].flat())
  const ink = [...segments.map((segment) => segment.element), ...heads.map((head) => head.element),
    ...junctions.map((junction) => junction.element), ...terminals]
    .filter((element) => !matched.has(element))
  return { edges, walked, ink, lines: gatherFlowLines(svg, edges) }
}

/** How far from its line PlantUML sets an arm's label: beside it, a few units off. */
const ARM_LABEL_REACH = 12

type Label = { element: Element, box: PictureBox }

/** The texts drawn for no step: a step's label, a lane header and a grouping title are its link's, or its shape's. */
const armLabels = (svg: Element, named: ReadonlySet<Element>): Label[] =>
  [...svg.querySelectorAll('text')].flatMap((element) => {
    if (element.closest('a') || named.has(element)) return []
    const box = shapeBoxOf(element)
    return box ? [{ element, box }] : []
  })

/** The gap between two boxes, 0 where they meet or overlap. */
const gap = (one: PictureBox, other: PictureBox): number => Math.hypot(
  Math.max(0, one.x - (other.x + other.width), other.x - (one.x + one.width)),
  Math.max(0, one.y - (other.y + other.height), other.y - (one.y + one.height)))

/** The drawn route whose line *label* is set beside, within `ARM_LABEL_REACH`; none where no line is that near. */
const nearestRoute = <Route extends { route: ReadonlySet<Segment> }>(label: Label, routes: readonly Route[]):
  Route | undefined => {
  let best: { route: Route, distance: number } | undefined
  for (const route of routes) {
    for (const segment of route.route) {
      const distance = gap(label.box, segment.box)
      if (distance <= ARM_LABEL_REACH && (!best || distance < best.distance)) best = { route, distance }
    }
  }
  return best?.route
}

/** Declare the activity element map: for the diagram page and for a portable file's reader alike. */
export const registerActivityElementMap = (): void => registerElementMap('activity', activityMapElements)
