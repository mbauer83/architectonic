/**
 * The room a layered picture has for trunks, and what has been taken of it (`graphTrunkRouting`).
 *
 * A cluster layout is a stack of layers — rows of nodes with their labels — and gaps between them.
 * The plan knows where those are, which corridors between labels and which tracks in the gaps are
 * taken, and hands out the next free one; the constants say how much room a cluster layout leaves.
 */
import type { Extent, Point } from '../../domain/layout/geometry'
import { END_RUN, SHORTEST_SEGMENT } from '../../domain/layout/routeQuality'
import { BUFFER, IDEAL_SEPARATION, PARALLEL_SEPARATION } from '../../domain/layout/routing/scene'

/** How far a run keeps from every node and every label. */
export const TRUNK_CLEARANCE = BUFFER

/** How far apart two runs of different bundles keep, side by side. */
export const TRUNK_SEPARATION = PARALLEL_SEPARATION

/**
 * The gap between two rows a cluster layout leaves: a straight run into the row below, and room for
 * three tracks above it — two at the least, where the row below draws its edges a little further out
 * than its shapes.
 */
export const TRUNK_CHANNEL = TRUNK_CLEARANCE + 2 * TRUNK_SEPARATION + END_RUN

/**
 * The gap between two labels side by side a cluster layout leaves: three corridors — a node with
 * edges of several looks or both directions sends a bundle of each down beside its label.
 */
export const TRUNK_CORRIDOR = 2 * TRUNK_CLEARANCE + 2 * TRUNK_SEPARATION

export interface TrunkNode {
  readonly id: string
  readonly x: number
  readonly y: number
  /** How far short of the centre an edge stops: the shape, and the gap before its decoration. */
  readonly radius: number
  readonly label: Extent | null
}

export interface TrunkEdge {
  readonly source: string
  readonly target: string
  readonly decorated: readonly [boolean, boolean]
  /** How the edge looks: only edges that look alike may share a run. */
  readonly style: string
}

export interface TrunkRoute {
  /** Source to target. */
  readonly course: readonly Point[]
  /** Whether the bundle this edge belongs to is joined at the target, where the runs merge. */
  readonly mergesAtTarget: boolean
}

export type Side = 'left' | 'right'

export interface Layer { readonly top: number; readonly bottom: number }

export interface Member {
  readonly index: number
  readonly other: TrunkNode
  /**
   * Beside the hub in its row; beside it with something between, and so reached by the gap below;
   * a row below; a row above.
   */
  readonly relation: 'level' | 'around' | 'down' | 'up'
}

export interface Bundle {
  readonly key: string
  readonly hub: TrunkNode
  readonly hubIsSource: boolean
  /** Where it leaves the hub: a side, or the top. */
  readonly leaves: Side | 'top'
  readonly members: Member[]
}

interface Vertical { readonly x: number; readonly top: number; readonly bottom: number; readonly owner: string }
interface Horizontal { readonly y: number; readonly left: number; readonly right: number }

export const SQUARE = 0.5

/** What a bundle's branches into the tops of its members are owned as. */
export const DROP = '#drop'

/** How many runs the corridor beside a label holds, by `TRUNK_CORRIDOR`. */
export const CORRIDOR_RUNS = 3

/** What a member's own branch — its port at its other end — is known by. */
export const branchOf = (bundle: Bundle, member: Member): string => `${bundle.key}#${member.index}`

export const shapeOf = (node: TrunkNode): Extent => ({
  left: node.x - node.radius, top: node.y - node.radius, right: node.x + node.radius, bottom: node.y + node.radius,
})

export const grownBy = (extent: Extent, by: number): Extent => ({
  left: extent.left - by, top: extent.top - by, right: extent.right + by, bottom: extent.bottom + by,
})

const footBottom = (node: TrunkNode): number => Math.max(node.y + node.radius, node.label?.bottom ?? -Infinity)

/**
 * *end* moved along its run from *next* until it meets the round node at *centre*: a run attached to
 * the side of the square a node occupies is, off the side's middle, short of the circle drawn inside
 * it, and would end in the air beside its node.
 */
export const ontoTheCircle = (end: Point, next: Point, centre: Point, radius: number): Point => {
  const level = Math.abs(end.y - next.y) < 0.01
  const across = level ? end.y - centre.y : end.x - centre.x
  if (Math.abs(across) >= radius) return end
  const along = Math.sqrt(radius * radius - across * across)
  return level
    ? { x: centre.x + Math.sign(next.x - centre.x) * along, y: end.y }
    : { x: end.x, y: centre.y + Math.sign(next.y - centre.y) * along }
}

/** *course* without repeated points and without points in the middle of a straight run. */
export const simplified = (course: readonly Point[]): Point[] => {
  const distinct = course.filter((point, index) =>
    index === 0 || Math.abs(point.x - course[index - 1].x) > 0.01 || Math.abs(point.y - course[index - 1].y) > 0.01)
  return distinct.filter((point, index) => {
    if (index === 0 || index === distinct.length - 1) return true
    const [before, after] = [distinct[index - 1], distinct[index + 1]]
    return !((Math.abs(before.x - point.x) < 0.01 && Math.abs(after.x - point.x) < 0.01)
      || (Math.abs(before.y - point.y) < 0.01 && Math.abs(after.y - point.y) < 0.01))
  })
}

/** The closest two ports on one side may come, where the side has too little room for the full separation. */
const PORT_PITCH = IDEAL_SEPARATION

/** How far inside a node's ring its outermost port keeps, so a run still meets the ring squarely. */
const PORT_MARGIN = 6

/**
 * Offsets *count* ports keep along a side of a node of *radius*, centred on its middle: a separation
 * apart, closer where the side is short, never closer than `PORT_PITCH`. A port that still does not
 * fit lies off the ring, and its edge is left to the caller.
 */
export const spread = (count: number, radius: number): number[] => {
  const room = count > 1 ? (2 * (radius - PORT_MARGIN)) / (count - 1) : TRUNK_SEPARATION
  const pitch = Math.max(PORT_PITCH, Math.min(TRUNK_SEPARATION, room))
  return Array.from({ length: count }, (_, index) => (index - (count - 1) / 2) * pitch)
}

export class Plan {
  readonly layers: Layer[] = []
  readonly layerOf = new Map<string, number>()
  /** Every node's shape and label, grown by the clearance, by the node they belong to. */
  readonly obstacles: { readonly box: Extent; readonly id: string }[]
  readonly verticals: Vertical[] = []
  readonly tracks = new Map<number, Horizontal[]>()

  constructor(readonly nodes: readonly TrunkNode[]) {
    const ordered = [...nodes].sort((one, other) => (one.y - one.radius) - (other.y - other.radius))
    let current: { top: number; bottom: number } | null = null
    for (const node of ordered) {
      const top = node.y - node.radius
      if (!current || top >= current.bottom + TRUNK_CLEARANCE) {
        current = { top, bottom: footBottom(node) }
        this.layers.push(current)
      } else {
        current.bottom = Math.max(current.bottom, footBottom(node))
      }
      this.layerOf.set(node.id, this.layers.length - 1)
    }
    this.obstacles = nodes.flatMap((node) => [
      { box: grownBy(shapeOf(node), TRUNK_CLEARANCE), id: node.id },
      ...(node.label ? [{ box: grownBy(node.label, TRUNK_CLEARANCE), id: node.id }] : []),
    ])
  }

  /** The gap below layer *index*: from its bottom to the next layer's top. */
  gap(index: number): Layer {
    const top = this.layers[index].bottom
    const below = this.layers[index + 1]
    return { top, bottom: below ? below.top : top + TRUNK_CHANNEL }
  }

  /**
   * Where gap *index*'s tracks may run: clear of the row above, and a straight run above the row
   * below — a branch drops from its track into a node's top, perhaps onto a decoration.
   */
  tracksOf(index: number): { readonly highest: number; readonly lowest: number } {
    const gap = this.gap(index)
    const highest = gap.top + TRUNK_CLEARANCE
    return { highest, lowest: Math.max(highest, gap.bottom - END_RUN) }
  }

  /**
   * Whether a vertical run of *owner*'s at *x* would merge with *run* rather than run beside it: the
   * same bundle's stem, or exactly on one of its own branches into a node's top.
   */
  private static joins(run: Vertical, x: number, owner: string): boolean {
    return run.owner === owner || (run.owner === `${owner}${DROP}` && Math.abs(run.x - x) < SQUARE)
  }

  /** Whether a level run at *y* from *node*'s side to *x* passes no other node or label. */
  reaches(node: TrunkNode, y: number, x: number): boolean {
    const [left, right] = [Math.min(node.x, x), Math.max(node.x, x)]
    return !this.obstacles.some(({ box, id }) =>
      id !== node.id && box.top < y && box.bottom > y && box.left < right && box.right > left)
  }

  /** Whether a vertical run at *x* between *top* and *bottom* stays clear of everything taken. */
  private clearAt(x: number, top: number, bottom: number, owner: string): boolean {
    return !this.obstacles.some(({ box }) => box.top < bottom && box.bottom > top && box.left < x && box.right > x)
      && !this.verticals.some((run) => !Plan.joins(run, x, owner)
        && run.top < bottom && run.bottom > top && Math.abs(run.x - x) < TRUNK_SEPARATION - SQUARE)
  }

  /**
   * The clear xs for a vertical run of *owner*'s between *top* and *bottom*, best first by *cost*:
   * only on *toward*'s side of *from* when that is given, and otherwise either at *from* or a whole
   * segment away from it — a step shorter than that is a jog.
   */
  corridors(
    owner: string, top: number, bottom: number, from: number, toward: -1 | 0 | 1, cost: (x: number) => number,
    wanted: readonly number[] = [],
  ): number[] {
    const candidates = [from, ...wanted]
    for (const { box } of this.obstacles) {
      if (box.top < bottom && box.bottom > top) candidates.push(box.left, box.right)
    }
    for (const run of this.verticals) {
      if (run.owner === owner || run.top >= bottom || run.bottom <= top) continue
      candidates.push(run.x - TRUNK_SEPARATION, run.x + TRUNK_SEPARATION)
      if (run.owner === `${owner}${DROP}`) candidates.push(run.x)
    }
    return [...new Set(candidates)]
      .filter((x) => (toward === 0
        ? Math.abs(x - from) < SQUARE || Math.abs(x - from) >= SHORTEST_SEGMENT
        : (x - from) * toward >= -SQUARE))
      .filter((x) => this.clearAt(x, top, bottom, owner))
      .sort((one, other) => cost(one) - cost(other) || one - other)
  }

  /** Takes a vertical run, so later corridors keep clear of it. */
  claim(run: Vertical): void { this.verticals.push(run) }

  /** Where the plan stands, to go back to after trying a choice out. */
  mark(): { readonly verticals: number; readonly tracks: Map<number, number> } {
    const tracks = new Map([...this.tracks].map(([gap, runs]) => [gap, runs.length]))
    return { verticals: this.verticals.length, tracks }
  }

  /** Forgets everything taken since *mark*. */
  reset(mark: ReturnType<Plan['mark']>): void {
    this.verticals.length = mark.verticals
    for (const [gap, runs] of this.tracks) this.tracks.set(gap, runs.slice(0, mark.tracks.get(gap) ?? 0))
  }

  /**
   * A track in gap *index* for a run from *left* to *right*, the highest free one, taken; null when the
   * gap has none left — a run squeezed in beside the others would run along them.
   */
  track(index: number, left: number, right: number): number | null {
    const { highest, lowest } = this.tracksOf(index)
    const taken = this.tracks.get(index) ?? []
    for (let y = highest; y <= lowest + SQUARE; y += TRUNK_SEPARATION / 2) {
      const crowded = taken.some((run) => run.left < right + TRUNK_SEPARATION && run.right > left - TRUNK_SEPARATION
        && Math.abs(run.y - y) < TRUNK_SEPARATION - SQUARE)
      if (crowded) continue
      this.tracks.set(index, [...taken, { y, left, right }])
      return y
    }
    return null
  }
}

export const sideFacing = (from: TrunkNode, to: TrunkNode): Side => (to.x >= from.x ? 'right' : 'left')
