/**
 * Where a cluster layout's elbows run: edges that share an end merge into one trunk and branch near
 * their other ends.
 *
 * A cluster layout puts its nodes in rows, each label hanging below its node, so the picture is a
 * stack of layers with clear gaps between them. Routing every edge on its own through the general
 * orthogonal router (`domain/layout/routing`) kept each one clear of the labels, but around a node
 * with many relations it drew six or seven runs a few pixels apart, arrived at one end from several
 * sides and sent the lower nodes on long detours. Here the edges of one node with the same look and
 * the same direction are one bundle, drawn as a tree:
 *
 * - the bundle leaves its node once: from the side, at the node's height, where the label below it
 *   is not in the way — or from the top, for a bundle rising to the rows above;
 * - it runs down (or up) a corridor between the labels of its row, and along a track in the gap
 *   between two rows, where each member branches off into its other end;
 * - a member in the node's own row is a straight line between the two facing sides, or, with
 *   something between them, goes round by the gap below and comes up beside the far node.
 *
 * Distinct bundles keep `TRUNK_SEPARATION` apart wherever they run side by side, every run keeps
 * `TRUNK_CLEARANCE` from every node and label, and an end that carries a decoration is reached on a
 * straight run of `END_RUN`. The cluster layout leaves rows and columns far enough apart for this
 * (`TRUNK_CHANNEL`, `TRUNK_CORRIDOR`). An edge that finds no room in its bundle — a full gap, a side
 * with no port or corridor left — is tried again on its own, joined at its other end. One that still
 * does not fit — between two nodes of one layer at different heights, or one whose course would
 * touch something — is left out of the answer, and the caller routes it on its own.
 *
 * Generic by contract, like the canvas: nodes and edges are positions, extents and ids.
 */
import type { Point } from '../../domain/layout/geometry'
import { bendsAtEnds, runsThroughText } from '../../domain/layout/routeQuality'
import { coursesOf } from './graphTrunkCourses'
import {
  Plan, SQUARE, TRUNK_SEPARATION, ontoTheCircle, shapeOf, sideFacing, simplified,
  type Bundle, type Member, type Side, type TrunkEdge, type TrunkNode, type TrunkRoute,
} from './graphTrunkPlan'

/** Which end of an edge its bundle is joined at: the end with more edges; the larger node; the first id. */
const hubOf = (source: TrunkNode, target: TrunkNode, degree: ReadonlyMap<string, number>): TrunkNode => {
  const [one, other] = [degree.get(source.id) ?? 0, degree.get(target.id) ?? 0]
  if (one !== other) return one > other ? source : target
  if (source.radius !== target.radius) return source.radius > target.radius ? source : target
  return source.id <= target.id ? source : target
}

/**
 * Groups every edge that fits the layered shape into bundles; the rest are not drawn here. An edge in
 * *alone* is a bundle of its own, joined at the end its bundle would not have been.
 */
const bundlesOf = (
  plan: Plan, byId: ReadonlyMap<string, TrunkNode>, edges: readonly TrunkEdge[], alone: ReadonlySet<number>,
): Bundle[] => {
  const degree = new Map<string, number>()
  for (const edge of edges) {
    for (const end of [edge.source, edge.target]) degree.set(end, (degree.get(end) ?? 0) + 1)
  }
  const groups = new Map<string, { hub: TrunkNode; hubIsSource: boolean; members: Member[] }>()
  edges.forEach((edge, index) => {
    const [source, target] = [byId.get(edge.source), byId.get(edge.target)]
    if (!source || !target || source === target) return
    const preferred = hubOf(source, target, degree)
    const hub = alone.has(index) ? (preferred === source ? target : source) : preferred
    const other = hub === source ? target : source
    const [hubLayer, otherLayer] = [plan.layerOf.get(hub.id)!, plan.layerOf.get(other.id)!]
    if (hubLayer === otherLayer && Math.abs(hub.y - other.y) > SQUARE) return
    const between = plan.nodes.some((node) => node !== hub && node !== other
      && Math.min(hub.x, other.x) < node.x && node.x < Math.max(hub.x, other.x)
      && Math.abs(node.y - hub.y) < node.radius + TRUNK_SEPARATION)
    const relation: Member['relation'] = otherLayer !== hubLayer ? (otherLayer > hubLayer ? 'down' : 'up')
      : between ? 'around' : 'level'
    const key = `${hub.id}|${hub === source}|${edge.style}${alone.has(index) ? `|alone${index}` : ''}`
    const group = groups.get(key) ?? { hub, hubIsSource: hub === source, members: [] }
    group.members.push({ index, other, relation })
    groups.set(key, group)
  })
  const bundles: Bundle[] = []
  for (const [key, { hub, hubIsSource, members }] of groups) {
    const down = members.filter((member) => member.relation === 'down')
    const up = members.filter((member) => member.relation === 'up')
    const level = members.filter((member) => member.relation === 'level' || member.relation === 'around')
    const meanDx = down.reduce((sum, member) => sum + member.other.x - hub.x, 0) / Math.max(1, down.length)
    const downSide: Side = meanDx >= 0 ? 'right' : 'left'
    for (const side of ['left', 'right'] as const) {
      const here = [
        ...level.filter((member) => sideFacing(hub, member.other) === side), ...(side === downSide ? down : []),
      ]
      if (here.length > 0) bundles.push({ key: `${key}|${side}`, hub, hubIsSource, leaves: side, members: here })
    }
    if (up.length > 0) bundles.push({ key: `${key}|top`, hub, hubIsSource, leaves: 'top', members: up })
  }
  return bundles.sort((one, other) => other.members.length - one.members.length || (one.key < other.key ? -1 : 1))
}

/** Whether *course* touches no label and no node but its own ends', and keeps its decorations' runs straight. */
const isClean = (
  course: readonly Point[], edge: TrunkEdge, nodes: readonly TrunkNode[], byId: ReadonlyMap<string, TrunkNode>,
): boolean => {
  if (bendsAtEnds(course, edge.decorated).length > 0) return false
  // Each end on its node's ring: a side holding more ports than it has room for would leave one in the air.
  const attached = ([end, id]: readonly [Point, string]) => {
    const node = byId.get(id)!
    return Math.abs(Math.hypot(end.x - node.x, end.y - node.y) - node.radius) < SQUARE
  }
  const ends = [[course[0], edge.source], [course[course.length - 1], edge.target]] as const
  if (!ends.every(attached)) return false
  return nodes.every((node) =>
    !(node.label && runsThroughText(course, node.label))
    && (node.id === edge.source || node.id === edge.target || !runsThroughText(course, shapeOf(node))))
}

/**
 * The trunk-and-branch course of every edge of a layered picture that fits it, by index in *edges*.
 */
export const trunkRoutes = (nodes: readonly TrunkNode[], edges: readonly TrunkEdge[]): Map<number, TrunkRoute> => {
  const byId = new Map(nodes.map((node) => [node.id, node]))
  // An edge that finds no room in its bundle — a full gap, a side with no port left — is tried again
  // on its own, joined at its other end, while that lays out more edges than before.
  let best = attempt(nodes, byId, edges, new Set())
  for (let round = 0; round < ALONE_ROUNDS; round += 1) {
    const alone = new Set(edges.map((_, index) => index).filter((index) => !best.has(index)))
    if (alone.size === 0) break
    const next = attempt(nodes, byId, edges, alone)
    if (next.size <= best.size) break
    best = next
  }
  return best
}

/** How many times the edges left over are tried again on their own. */
const ALONE_ROUNDS = 2

const attempt = (
  nodes: readonly TrunkNode[], byId: ReadonlyMap<string, TrunkNode>, edges: readonly TrunkEdge[],
  alone: ReadonlySet<number>,
): Map<number, TrunkRoute> => {
  const plan = new Plan(nodes)
  const bundles = bundlesOf(plan, byId, edges, alone)
  const courses = coursesOf(plan, bundles)
  const hubIsSourceOf = new Map(bundles.flatMap((bundle) =>
    bundle.members.map((member) => [member.index, bundle.hubIsSource])))
  const routes = new Map<number, TrunkRoute>()
  for (const [index, drawn] of courses) {
    const edge = edges[index]
    const hubIsSource = hubIsSourceOf.get(index)!
    const fromHub = simplified(drawn)
    if (fromHub.length < 2) continue
    const [source, target] = [byId.get(edge.source)!, byId.get(edge.target)!]
    const [hub, other] = hubIsSource ? [source, target] : [target, source]
    const attached = [
      ontoTheCircle(fromHub[0], fromHub[1], hub, hub.radius),
      ...fromHub.slice(1, -1),
      ontoTheCircle(fromHub[fromHub.length - 1], fromHub[fromHub.length - 2], other, other.radius),
    ]
    const course = hubIsSource ? attached : [...attached].reverse()
    if (!isClean(course, edge, nodes, byId)) continue
    routes.set(index, { course, mergesAtTarget: !hubIsSource })
  }
  return routes
}
