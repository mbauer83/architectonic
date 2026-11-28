/**
 * The owner's routing rules, asked of a whole picture of graph edges at once.
 *
 * `routeQuality` asks them of one course against others; a graph picture also needs the questions
 * only a set of edges can answer — which runs merge as a trunk and which merely crowd each other, and
 * whether two edges' heads land on one another. Hard: no line through text, no bend at or right behind
 * a head, no line along another line or a label's border. Soft: no heads together, no needless jog.
 */
import type { Extent, Point } from '../../../domain/layout/geometry'
import { SHORTEST_SEGMENT, bendsAtEnds, kinks, runsAlong, runsThroughText } from '../../../domain/layout/routeQuality'

/** One drawn edge: its course from source to target, its ends, and which ends carry a head. */
export interface DrawnEdge {
  readonly source: string
  readonly target: string
  readonly course: readonly Point[]
  readonly decorated: readonly [boolean, boolean]
}

/** How far apart two runs side by side keep, unless they merge into one. */
export const MINIMUM_GAP = 12

/** How long two runs may come close before they read as running along each other. */
const SHORT_RUN = SHORTEST_SEGMENT

/** How big a head is: two heads closer than this land on one another. */
const HEAD_SIZE = 12

const segments = (course: readonly Point[]): (readonly [Point, Point])[] =>
  course.slice(1).map((point, index) => [course[index], point] as const)

const sharesAnEnd = (one: DrawnEdge, other: DrawnEdge): boolean =>
  [one.source, one.target].some((end) => end === other.source || end === other.target)

/**
 * How far *b* runs beside *a* — within *gap* of it and near parallel — and how far apart they are
 * there. Null when they are not side by side at all.
 */
type Run = readonly [Point, Point]

const besideOf = (a: Run, b: Run, gap: number): { length: number; apart: number } | null => {
  const [dx, dy] = [a[1].x - a[0].x, a[1].y - a[0].y]
  const length = Math.hypot(dx, dy)
  const [ex, ey] = [b[1].x - b[0].x, b[1].y - b[0].y]
  const other = Math.hypot(ex, ey)
  if (length < 0.5 || other < 0.5) return null
  const [ux, uy] = [dx / length, dy / length]
  if (Math.abs(ux * ey - uy * ex) / other > Math.sin(Math.PI / 36)) return null
  const across = (p: Point) => (p.x - a[0].x) * -uy + (p.y - a[0].y) * ux
  const along = (p: Point) => (p.x - a[0].x) * ux + (p.y - a[0].y) * uy
  const apart = Math.max(Math.abs(across(b[0])), Math.abs(across(b[1])))
  if (apart >= gap) return null
  const [low, high] = [Math.min(along(b[0]), along(b[1])), Math.max(along(b[0]), along(b[1]))]
  const shared = Math.min(length, high) - Math.max(0, low)
  return shared > 0 ? { length: shared, apart } : null
}

/**
 * Every pair of edges whose runs crowd each other: closer than *gap* for longer than a short run,
 * unless they merge.
 */
export const crowdedPairs = (edges: readonly DrawnEdge[], gap = MINIMUM_GAP): string[] => {
  const found: string[] = []
  edges.forEach((one, i) => edges.slice(i + 1).forEach((other, offset) => {
    for (const a of segments(one.course)) {
      for (const b of segments(other.course)) {
        const beside = besideOf(a, b, gap)
        if (!beside || beside.length <= SHORT_RUN) continue
        // Runs that coincide exactly are one line: a trunk, which only edges sharing an end may form.
        if (beside.apart < 0.5 && sharesAnEnd(one, other)) continue
        found.push(`${i} ${one.source}→${one.target} and ${i + offset + 1} ${other.source}→${other.target}`
          + ` run ${beside.apart.toFixed(1)} apart for ${beside.length.toFixed(0)}`)
        return
      }
    }
  }))
  return found
}

/** Each head an edge draws: where its tip is and which way it points. */
const headsOf = (edge: DrawnEdge): { tip: Point; way: Point; node: string }[] => {
  const course = edge.course
  const heads: { tip: Point; way: Point; node: string }[] = []
  const way = (from: Point, to: Point): Point => {
    const length = Math.hypot(to.x - from.x, to.y - from.y) || 1
    return { x: (to.x - from.x) / length, y: (to.y - from.y) / length }
  }
  if (edge.decorated[0]) heads.push({ tip: course[0], way: way(course[1], course[0]), node: edge.source })
  if (edge.decorated[1]) {
    const [last, before] = [course[course.length - 1], course[course.length - 2]]
    heads.push({ tip: last, way: way(before, last), node: edge.target })
  }
  return heads
}

/**
 * Every pair of heads that land on one another: closer than a head's size. Heads of a merged trunk
 * coincide exactly — one head drawn once for the edges joined there — and are not a pair.
 */
export const headsTogether = (edges: readonly DrawnEdge[]): string[] => {
  const heads = edges.flatMap((edge, index) => headsOf(edge).map((head) => ({ ...head, index })))
  const found: string[] = []
  heads.forEach((one, i) => heads.slice(i + 1).forEach((other) => {
    const apart = Math.hypot(one.tip.x - other.tip.x, one.tip.y - other.tip.y)
    if (apart >= HEAD_SIZE) return
    const merged = apart < 0.5 && one.node === other.node
      && Math.abs(one.way.x - other.way.x) < 0.01 && Math.abs(one.way.y - other.way.y) < 0.01
    if (!merged) found.push(`heads of ${one.index} and ${other.index} at ${one.node} are ${apart.toFixed(1)} apart`)
  }))
  return found
}

/** Every edge running through a label, or through a node other than its own ends. */
export const throughText = (
  edges: readonly DrawnEdge[], labels: ReadonlyMap<string, Extent>, shapes: ReadonlyMap<string, Extent>,
): string[] =>
  edges.flatMap((edge, index) => [
    ...[...labels].filter(([, label]) => runsThroughText(edge.course, label))
      .map(([id]) => `${index} through ${id}'s label`),
    ...[...shapes]
      .filter(([id, shape]) => id !== edge.source && id !== edge.target && runsThroughText(edge.course, shape))
      .map(([id]) => `${index} through ${id}`),
  ])

/** Every edge that bends at or right behind a head, or runs along a label's border. */
export const badEnds = (edges: readonly DrawnEdge[], labels: ReadonlyMap<string, Extent>): string[] =>
  edges.flatMap((edge, index) => [
    ...bendsAtEnds(edge.course, edge.decorated).map((end) => `${index} bends at ${end}`),
    ...runsAlong(edge.course, [], [...labels.values()])
      .map((at) => `${index} runs along a label's border at segment ${at}`),
  ])

/** Every edge with a needless jog: a step shorter than a segment may be, or a run turning back twice. */
export const jogs = (edges: readonly DrawnEdge[]): string[] =>
  edges.flatMap((edge, index) => kinks(edge.course).map((at) => `${index} jogs at segment ${at}`))
