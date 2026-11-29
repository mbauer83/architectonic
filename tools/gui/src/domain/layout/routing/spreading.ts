/**
 * Which port each end of a searched connector takes, once every connector has a first route.
 *
 * The TypeScript mirror of `src/domain/diagrams/layout/routing/spreading.py`: ends sharing a side are
 * spread along it; then each connector whose elements overlap across the sides its ends take is lined
 * up to run straight — at the middle of the overlap, or else where either end already is — wherever
 * that keeps both ends in their order along their sides and the ideal separation from every other end
 * there. A stated port stays as stated, and a free end lines up with it. A port whose stub runs into
 * another connector's is moved along its side by the ideal separation.
 */
import type { Extent } from '../geometry'
import { centreOf } from '../geometry'
import type { Side } from '../orthogonal'
import { halfUp, leavesLevel } from '../orthogonal'
import { LINE_CLEARANCE } from '../routeQuality'
import { Lines } from './lines'
import type { EndOnSide, Stub } from './ports'
import { across, facingSide, spread, stubOf } from './ports'
import type { Choice, Connector, RoutedConnector, RoutingScene } from './scene'
import { IDEAL_SEPARATION, byText, extentOf, runFor } from './scene'

const endsOnSides = (
  scene: RoutingScene,
  connectors: readonly Connector[],
  first: ReadonlyMap<string, RoutedConnector>,
): EndOnSide[] =>
  connectors.flatMap((connector) => {
    const routed = first.get(connector.key)
    if (!routed) return []
    const both = [
      [routed.sourcePort, connector.sourcePort, connector.target, connector.source],
      [routed.targetPort, connector.targetPort, connector.source, connector.target],
    ] as const
    return both.flatMap(([port, stated, other, element], which): EndOnSide[] => {
      if (stated) return []
      const centre = centreOf(extentOf(scene, other))
      const toward = leavesLevel(port.side) ? centre.y : centre.x
      return [{ connector: connector.key, which, element, side: port.side, toward }]
    })
  })

type Ports = Map<string, readonly [Choice, Choice]>

/** The port each end of *connectors* takes, by connector key, given the sides of its *first* route. */
export const portsSpread = (
  scene: RoutingScene,
  connectors: readonly Connector[],
  first: ReadonlyMap<string, RoutedConnector>,
): Ports => {
  const at = spread(endsOnSides(scene, connectors, first))
  const ports: Ports = new Map()
  for (const connector of connectors) {
    const routed = first.get(connector.key)
    if (!routed) continue
    ports.set(connector.key, [
      [routed.sourcePort.side, at.get(`${connector.key}\u00000`) ?? routed.sourcePort.at],
      [routed.targetPort.side, at.get(`${connector.key}\u00001`) ?? routed.targetPort.at],
    ])
  }
  return clearOfFacing(scene, connectors, linedUp(scene, connectors, ports))
}

const along = (extent: Extent, side: Side): [number, number] =>
  leavesLevel(side) ? [extent.top, extent.bottom] : [extent.left, extent.right]

const fractionAt = (extent: Extent, side: Side, coordinate: number): number => {
  const [low, high] = along(extent, side)
  return (coordinate - low) / (high - low)
}

const coordinateOf = (extent: Extent, side: Side, at: number): number => {
  const [low, high] = along(extent, side)
  return low + at * (high - low)
}

/**
 * Whether an end moved from *was* to *coordinate* passes no other end on its side and keeps the ideal
 * separation from each.
 */
const keepsItsPlace = (coordinate: number, was: number, others: readonly number[]): boolean =>
  others.every((other) => Math.abs(coordinate - other) >= IDEAL_SEPARATION && coordinate < other === was < other)

const sideKey = (element: string, side: Side): string => `${element}\u0000${side}`

/**
 * The coordinate across at which *connector* runs straight, keeping its free ends' places; null where
 * there is none. Tried at a stated end, else the middle of the overlap, else where either end is.
 */
const straightAt = (
  scene: RoutingScene,
  connector: Connector,
  chosen: readonly [Choice, Choice],
  onSides: ReadonlyMap<string, Map<string, number>>,
): number | null => {
  const ends = [connector.source, connector.target] as const
  const sides = [chosen[0][0], chosen[1][0]] as const
  const extents = [extentOf(scene, ends[0]), extentOf(scene, ends[1])] as const
  if (facingSide(extents[0], extents[1]) !== sides[0]) return null
  const overlap = across(extents[0], extents[1], sides)
  if (!overlap) return null
  const now = [0, 1].map((which) => coordinateOf(extents[which], sides[which], chosen[which][1]))
  const free = [connector.sourcePort, connector.targetPort].flatMap((port, which) => (port ? [] : [which]))
  const [low, high] = overlap
  const margin = Math.min(IDEAL_SEPARATION, (high - low) / 2)
  const candidates = free.length === 1
    ? [now[1 - free[0]]]
    : [
      halfUp((low + high) / 2),
      ...now.map((coordinate) => halfUp(Math.min(Math.max(coordinate, low + margin), high - margin))),
    ]
  const found = candidates.find((candidate) =>
    low <= candidate && candidate <= high && free.every((which) => {
      const others = [...(onSides.get(sideKey(ends[which], sides[which]))?.entries() ?? [])]
        .filter(([key]) => key !== `${connector.key}\u0000${which}`)
        .map(([, other]) => other)
      return keepsItsPlace(candidate, now[which], others)
    }),
  )
  return found ?? null
}

/** *ports*, with each connector that can run straight between its elements moved to do so, in key order. */
const linedUp = (scene: RoutingScene, connectors: readonly Connector[], ports: Ports): Ports => {
  const onSides = new Map<string, Map<string, number>>()
  const place = (element: string, side: Side, key: string, coordinate: number): void => {
    const onSide = onSides.get(sideKey(element, side)) ?? new Map<string, number>()
    onSide.set(key, coordinate)
    onSides.set(sideKey(element, side), onSide)
  }
  for (const connector of connectors) {
    const chosen = ports.get(connector.key)
    if (!chosen) continue
    chosen.forEach(([side, at], which) => {
      const end = which === 0 ? connector.source : connector.target
      place(end, side, `${connector.key}\u0000${which}`, coordinateOf(extentOf(scene, end), side, at))
    })
  }
  const lined: Ports = new Map(ports)
  for (const connector of [...connectors].sort((one, other) => byText(one.key, other.key))) {
    const chosen = ports.get(connector.key)
    if (!chosen || (connector.sourcePort && connector.targetPort)) continue
    const straight = straightAt(scene, connector, chosen, onSides)
    if (straight === null) continue
    const ends = [connector.source, connector.target] as const
    const stated = [connector.sourcePort, connector.targetPort] as const
    const moved = ([0, 1] as const).map((which): Choice =>
      stated[which]
        ? chosen[which]
        : [chosen[which][0], fractionAt(extentOf(scene, ends[which]), chosen[which][0], straight)],
    )
    lined.set(connector.key, [moved[0], moved[1]])
    for (const which of [0, 1] as const) {
      place(ends[which], chosen[which][0], `${connector.key}\u0000${which}`, straight)
    }
  }
  return lined
}

const stubFor = (scene: RoutingScene, connector: Connector, which: number, [side, at]: Choice): Stub =>
  stubOf(
    extentOf(scene, which === 0 ? connector.source : connector.target),
    side,
    at,
    runFor(connector.decorated[which]),
  )

const meetsEarlier = (stub: Stub, earlier: Lines): boolean => {
  const [a, b] = stub.at.y === stub.end.y ? [stub.at.x, stub.end.x] : [stub.at.y, stub.end.y]
  return earlier.spansNear(stub.at, stub.end, LINE_CLEARANCE + 1).some(
    ([, low, high]) => Math.min(Math.max(a, b), high) > Math.max(Math.min(a, b), low),
  )
}

/** Keep both stubs of each connector clear of previously placed connectors. */
const clearOfFacing = (
  scene: RoutingScene,
  connectors: readonly Connector[],
  ports: Map<string, readonly [Choice, Choice]>,
): Map<string, readonly [Choice, Choice]> => {
  const earlier = new Lines()
  for (const connector of [...connectors].sort((a, b) => byText(a.key, b.key))) {
    const initial = ports.get(connector.key)
    if (!initial) continue
    const chosen: [Choice, Choice] = [...initial]
    const placed: Stub[] = []
    chosen.forEach(([side, at], which) => {
      let stub = stubFor(scene, connector, which, [side, at])
      const stated = which === 0 ? connector.sourcePort : connector.targetPort
      if (stated === undefined && meetsEarlier(stub, earlier)) {
        const extent = extentOf(scene, which === 0 ? connector.source : connector.target)
        const length = leavesLevel(side) ? extent.bottom - extent.top : extent.right - extent.left
        for (const shift of [1, -1, 2, -2]) {
          const moved = length > 0 ? at + shift * IDEAL_SEPARATION / length : at
          const trial = stubFor(scene, connector, which, [side, moved])
          if (moved > 0 && moved < 1 && !meetsEarlier(trial, earlier)) {
            chosen[which] = [side, moved]
            stub = trial
            break
          }
        }
      }
      placed.push(stub)
    })
    ports.set(connector.key, chosen)
    for (const stub of placed) earlier.add(stub.at, stub.end)
  }
  return ports
}
