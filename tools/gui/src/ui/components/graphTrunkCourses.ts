/**
 * Each bundle's course for every member, laid out in a plan (`graphTrunkPlan`): the ports on its
 * nodes' sides and tops, the corridor beside its hub, its stem through the gaps and the branch to
 * each member. Part of `graphTrunkRouting`, which says what a bundle is and why.
 */
import type { Point } from '../../domain/layout/geometry'
import { END_RUN } from '../../domain/layout/routeQuality'
import { BEND_PENALTY } from '../../domain/layout/routing/scene'
import {
  CORRIDOR_RUNS, DROP, Plan, SQUARE, TRUNK_CLEARANCE, TRUNK_SEPARATION, branchOf, sideFacing, spread,
  type Bundle, type Member, type Side, type TrunkNode,
} from './graphTrunkPlan'
interface SideUser { readonly key: string; readonly descends: boolean }
interface TopUser { readonly key: string; readonly from: number }

/**
 * Every bundle's course for each of its members, from the hub to the other end. A member the plan
 * cannot lay out is absent.
 */
export const coursesOf = (plan: Plan, bundles: readonly Bundle[]): Map<number, Point[]> => {
  const byId = new Map(plan.nodes.map((node) => [node.id, node]))
  // Ports first: where on a node's side, or its top, each bundle or branch meets it.
  const sideUsers = new Map<string, SideUser[]>()
  const topUsers = new Map<string, TopUser[]>()
  const fixed = new Map<string, number[]>()
  const addSide = (node: TrunkNode, side: Side, user: SideUser) =>
    sideUsers.set(`${node.id}|${side}`, [...(sideUsers.get(`${node.id}|${side}`) ?? []), user])
  const addTop = (node: TrunkNode, user: TopUser) => topUsers.set(node.id, [...(topUsers.get(node.id) ?? []), user])
  // The hubs' own sides first; then each branch met at a side takes the one facing its hub, unless
  // that side already holds as many runs as the corridor beside it, and the other holds fewer.
  const entered = (bundle: Bundle, member: Member) =>
    bundle.leaves === 'top' || member.relation === 'around'
  for (const bundle of bundles) {
    if (bundle.leaves === 'top') {
      const from = bundle.members.reduce((sum, member) => sum + member.other.x, 0) / bundle.members.length
      addTop(bundle.hub, { key: bundle.key, from })
      continue
    }
    addSide(bundle.hub, bundle.leaves, {
      key: bundle.key, descends: bundle.members.some((one) => one.relation === 'down' || one.relation === 'around'),
    })
    for (const member of bundle.members) {
      if (member.relation === 'down') addTop(member.other, { key: branchOf(bundle, member), from: bundle.hub.x })
    }
  }
  const entrySide = new Map<string, Side>()
  for (const bundle of bundles) {
    for (const member of bundle.members) {
      if (!entered(bundle, member)) continue
      const facing = sideFacing(member.other, bundle.hub)
      const away: Side = facing === 'left' ? 'right' : 'left'
      const count = (side: Side) => sideUsers.get(`${member.other.id}|${side}`)?.length ?? 0
      const side = count(facing) >= CORRIDOR_RUNS && count(away) < count(facing) ? away : facing
      entrySide.set(branchOf(bundle, member), side)
      addSide(member.other, side, { key: branchOf(bundle, member), descends: true })
    }
  }
  const offset = new Map<string, number>()
  const nodesByReach = [...plan.nodes].sort((one, other) =>
    (sideUsers.get(`${other.id}|left`)?.length ?? 0) + (sideUsers.get(`${other.id}|right`)?.length ?? 0)
    - (sideUsers.get(`${one.id}|left`)?.length ?? 0) - (sideUsers.get(`${one.id}|right`)?.length ?? 0)
    || (one.id < other.id ? -1 : 1))
  for (const node of nodesByReach) {
    for (const side of ['left', 'right'] as const) {
      const users = [...(sideUsers.get(`${node.id}|${side}`) ?? [])]
        .sort((one, other) => Number(one.descends) - Number(other.descends) || (one.key < other.key ? -1 : 1))
      const reserved = fixed.get(`${node.id}|${side}`) ?? []
      const free = spread(users.length + reserved.length, node.radius)
        .filter((at) => !reserved.some((taken) => Math.abs(taken - at) < TRUNK_SEPARATION - SQUARE))
      const places = reserved.length === 0 ? spread(users.length, node.radius) : free
      users.forEach((user, index) => offset.set(`${node.id}|${side}|${user.key}`, places[index] ?? 0))
    }
    // A straight member is level at both its ends: the far end's side keeps that height for it.
    for (const bundle of bundles) {
      if (bundle.hub !== node || bundle.leaves === 'top') continue
      const at = offset.get(`${node.id}|${bundle.leaves}|${bundle.key}`) ?? 0
      for (const member of bundle.members) {
        if (member.relation !== 'level') continue
        const far = `${member.other.id}|${sideFacing(member.other, node)}`
        fixed.set(far, [...(fixed.get(far) ?? []), at])
      }
    }
  }
  for (const [id, users] of topUsers) {
    const sorted = [...users].sort((one, other) => one.from - other.from || (one.key < other.key ? -1 : 1))
    const places = spread(sorted.length, byId.get(id)!.radius)
    sorted.forEach((user, index) => offset.set(`${id}|top|${user.key}`, places[index]))
  }
  const sideAt = (node: TrunkNode, side: Side, key: string) => node.y + (offset.get(`${node.id}|${side}|${key}`) ?? 0)
  const topAt = (node: TrunkNode, key: string) => node.x + (offset.get(`${node.id}|top|${key}`) ?? 0)
  const sidePoint = (node: TrunkNode, side: Side, y: number): Point =>
    ({ x: node.x + (side === 'right' ? node.radius : -node.radius), y })
  const topPoint = (node: TrunkNode, x: number): Point => ({ x, y: node.y - node.radius })

  // Every drop into a node's top is decided by its port: claim it before any corridor is chosen.
  for (const bundle of bundles) {
    if (bundle.leaves === 'top') {
      const layer = plan.layerOf.get(bundle.hub.id)!
      if (layer > 0) {
        const x = topAt(bundle.hub, bundle.key)
        plan.claim({ x, top: plan.gap(layer - 1).top, bottom: bundle.hub.y, owner: bundle.key })
      }
      continue
    }
    for (const member of bundle.members) {
      if (member.relation !== 'down') continue
      const layer = plan.layerOf.get(member.other.id)!
      plan.claim({
        x: topAt(member.other, branchOf(bundle, member)), top: plan.gap(layer - 1).top, bottom: member.other.y,
        owner: `${bundle.key}${DROP}`,
      })
    }
  }

  /**
   * The corridor beside *node* on *side* a run at height *y* turns into, reaching down to the gap
   * below its layer: beyond its label, and a straight run beyond its shape.
   */
  const besideOf = (
    owner: string, node: TrunkNode, side: Side, y: number, wanted: readonly number[] = [],
  ): { readonly desired: number; readonly top: number; readonly bottom: number; readonly xs: number[] } => {
    const out = side === 'right' ? 1 : -1
    const label = node.label ? (side === 'right' ? node.label.right : node.label.left) + out * TRUNK_CLEARANCE : node.x
    const shape = node.x + out * (node.radius + END_RUN)
    const desired = side === 'right' ? Math.max(label, shape) : Math.min(label, shape)
    const bottom = plan.tracksOf(plan.layerOf.get(node.id)!).lowest
    const xs = plan.corridors(owner, y, bottom, desired, out, (x) => Math.abs(x - desired), wanted)
      .filter((x) => plan.reaches(node, y, x))
    return { desired, top: y, bottom, xs }
  }

  /** Takes the nearest corridor beside *node*, or null. */
  const takeBeside = (owner: string, node: TrunkNode, side: Side, y: number): number | null => {
    const { top, bottom, xs } = besideOf(owner, node, side, y)
    if (xs.length === 0) return null
    plan.claim({ x: xs[0], top, bottom, owner })
    return xs[0]
  }

  type Stem = Map<number, { in: number; y: number | null; out: number | null }>

  /**
   * The stem of a bundle through the gaps from *first* towards *last* (step ±1), starting at *x*:
   * for each gap, the x it arrives at, the track it runs along (if it runs along one) and the x it
   * leaves by, all taken. *attach* gives the xs members branch off to in each gap. Where it must cross
   * a row elsewhere than it arrives, it keeps on towards the members still to come, and on the way it
   * set out (*heading*), so it does not wander back and forth.
   */
  const stemOf = (
    owner: string, x: number, first: number, last: number, step: 1 | -1, attach: (gap: number) => number[],
    heading: -1 | 0 | 1,
  ): { readonly stem: Stem; readonly cost: number } | null => {
    const stem: Stem = new Map()
    let current = x
    let cost = 0
    for (let gap = first; step > 0 ? gap <= last : gap >= last; gap += step) {
      let next: number | null = null
      if (gap !== last) {
        const lower = plan.tracksOf(step > 0 ? gap + 1 : gap)
        const upper = plan.tracksOf(step > 0 ? gap : gap - 1)
        const beyond: number[] = []
        for (let later = gap + step; step > 0 ? later <= last : later >= last; later += step) {
          beyond.push(...attach(later))
        }
        const lean = beyond.length > 0 ? beyond.reduce((sum, one) => sum + one, 0) / beyond.length : current
        const from = current
        const xs = plan.corridors(owner, upper.highest, lower.lowest, from, 0, (one) =>
          (Math.abs(one - from) < SQUARE ? 0 : BEND_PENALTY + Math.abs(one - from)) + Math.abs(one - lean) / 2
          + ((one - from) * heading < -SQUARE ? 2 * BEND_PENALTY : 0))
        if (xs.length === 0) return null
        next = xs[0]
        plan.claim({ x: next, top: upper.highest, bottom: lower.lowest, owner })
        if (Math.abs(next - current) > SQUARE) cost += BEND_PENALTY + Math.abs(next - current)
      }
      const xs = [current, ...(next === null ? [] : [next]), ...attach(gap)]
      const [left, right] = [Math.min(...xs), Math.max(...xs)]
      let y: number | null = null
      if (right - left > SQUARE) {
        y = plan.track(gap, left, right)
        if (y === null) return null
      }
      stem.set(gap, { in: current, y, out: next })
      if (next !== null) current = next
    }
    return { stem, cost }
  }

  /** How many corridors beside a hub are tried for a bundle's stem, nearest first. */
  const TRIED = 4

  const courses = new Map<number, Point[]>()
  for (const bundle of bundles) {
    const hub = bundle.hub
    const hubLayer = plan.layerOf.get(hub.id)!
    if (bundle.leaves !== 'top') {
      const side = bundle.leaves
      const portY = sideAt(hub, side, bundle.key)
      const start = sidePoint(hub, side, portY)
      for (const member of bundle.members) {
        if (member.relation !== 'level') continue
        const far = member.other
        courses.set(member.index, [start, sidePoint(far, sideFacing(far, hub), portY)])
      }
      const down = bundle.members.filter((member) => member.relation === 'down')
      // A member of the hub's own row with something between is met at its side, from the gap below.
      const around = new Map<number, { node: TrunkNode; side: Side; y: number; x: number }>()
      for (const member of bundle.members) {
        if (member.relation !== 'around') continue
        const far = entrySide.get(branchOf(bundle, member))!
        const y = sideAt(member.other, far, branchOf(bundle, member))
        const x = takeBeside(bundle.key, member.other, far, y)
        if (x !== null) around.set(member.index, { node: member.other, side: far, y, x })
      }
      if (down.length === 0 && around.size === 0) continue
      const deepest = Math.max(hubLayer + 1, ...down.map((member) => plan.layerOf.get(member.other.id)!))
      const attachX = (member: Member) => topAt(member.other, branchOf(bundle, member))
      const attach = (gap: number) => [
        ...down.filter((member) => plan.layerOf.get(member.other.id) === gap + 1).map(attachX),
        ...(gap === hubLayer ? [...around.values()].map((entry) => entry.x) : []),
      ]
      // The corridor beside the hub decides the whole stem: try the nearest few, and those straight
      // above a member, and keep the one whose stem bends least.
      const beside = besideOf(bundle.key, hub, side, portY, down.map(attachX))
      const above = down.map(attachX).filter((x) => beside.xs.includes(x))
      const tried = [...new Set([...beside.xs.slice(0, TRIED), ...above])]
      const choose = (x: number) => {
        plan.claim({ x, top: beside.top, bottom: beside.bottom, owner: bundle.key })
        return stemOf(bundle.key, x, hubLayer, deepest - 1, 1, attach, side === 'right' ? 1 : -1)
      }
      let best: { x: number; cost: number } | null = null
      for (const x of tried) {
        const before = plan.mark()
        const found = choose(x)
        plan.reset(before)
        const cost = found ? found.cost + Math.abs(x - beside.desired) : Infinity
        if (found && (!best || cost < best.cost)) best = { x, cost }
      }
      if (!best) continue
      const corridorX = best.x
      const stem = choose(corridorX)?.stem
      if (!stem) continue
      for (const [index, entry] of around) {
        const at = stem.get(hubLayer)!
        courses.set(index, [
          start, { x: corridorX, y: portY },
          ...(at.y === null ? [] : [{ x: corridorX, y: at.y }, { x: entry.x, y: at.y }]),
          { x: entry.x, y: entry.y }, sidePoint(entry.node, entry.side, entry.y),
        ])
      }
      for (const member of down) {
        const last = plan.layerOf.get(member.other.id)! - 1
        const course: Point[] = [start, { x: corridorX, y: portY }]
        for (let gap = hubLayer; gap <= last; gap += 1) {
          const at = stem.get(gap)!
          if (gap < last) {
            if (at.y !== null && at.out !== null) course.push({ x: at.in, y: at.y }, { x: at.out, y: at.y })
            continue
          }
          const x = attachX(member)
          if (at.y !== null) course.push({ x: at.in, y: at.y }, { x, y: at.y })
          course.push(topPoint(member.other, x))
        }
        courses.set(member.index, course)
      }
      continue
    }
    // Rising from the hub's top to the rows above: each member is met at its side.
    const x = topAt(hub, bundle.key)
    const highest = Math.min(...bundle.members.map((member) => plan.layerOf.get(member.other.id)!))
    const entries = new Map<number, { side: Side; y: number; x: number }>()
    for (const member of bundle.members) {
      const side = entrySide.get(branchOf(bundle, member))!
      const y = sideAt(member.other, side, branchOf(bundle, member))
      const corridorX = takeBeside(bundle.key, member.other, side, y)
      if (corridorX !== null) entries.set(member.index, { side, y, x: corridorX })
    }
    const stem = stemOf(bundle.key, x, hubLayer - 1, highest, -1, (gap) => bundle.members
      .filter((member) => plan.layerOf.get(member.other.id) === gap && entries.has(member.index))
      .map((member) => entries.get(member.index)!.x), 0)?.stem
    if (!stem) continue
    for (const member of bundle.members) {
      const entry = entries.get(member.index)
      if (!entry) continue
      const last = plan.layerOf.get(member.other.id)!
      const course: Point[] = [topPoint(hub, x)]
      for (let gap = hubLayer - 1; gap >= last; gap -= 1) {
        const at = stem.get(gap)!
        if (gap > last) {
          if (at.y !== null && at.out !== null) course.push({ x: at.in, y: at.y }, { x: at.out, y: at.y })
          continue
        }
        if (at.y !== null) course.push({ x: at.in, y: at.y }, { x: entry.x, y: at.y })
        course.push({ x: entry.x, y: entry.y }, sidePoint(member.other, entry.side, entry.y))
      }
      courses.set(member.index, course)
    }
  }
  return courses
}
