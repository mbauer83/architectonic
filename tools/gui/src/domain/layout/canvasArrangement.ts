/**
 * Where everything on a picture being arranged is after the moves and resizes made so far. The layout
 * block that states it is `arrangementLayout`'s to write.
 *
 * The box rule is the composer's (`src/infrastructure/rendering/layout/arrangement.py`): a box is what
 * its contents need with the padding PlantUML gave it, never narrower than its title, widened to what
 * is stated for it and never narrowed. So a member stays inside its box because the box grows to hold
 * it, and moving a box moves what it holds. Membership never changes here: which box an element is in
 * is the diagram's to say, not a drag's. `tests/fixtures/layout_geometry/boxes.json` holds `fittedBoxes` to the
 * composer's `fitted_boxes`.
 */
import type { Extent, Point } from './geometry'
import { unionOf, widthOf } from './geometry'
import { reattached } from './attachment'
import type { Route } from './orthogonal'
import type { GeometryBox, LayoutGeometry, MeasuredWord } from '../schemas/diagramLayoutGeometry'

/**
 * What has been moved, resized or shaped: every element where it is now, each box stated by size, and
 * each drawn relation's stated route by relation key — the ports, bends and label anchor the user set,
 * which the router keeps.
 */
export interface Arrangement {
  readonly elements: ReadonlyMap<string, Extent>
  readonly stated: ReadonlyMap<string, Extent>
  readonly routes: ReadonlyMap<string, Route>
  /** The stated stacking among siblings, by alias (`stacking`); a shape it does not name is at 0. */
  readonly z?: ReadonlyMap<string, number>
}

/** The least room kept either side of a box's title. */
const TITLE_MARGIN = 8

/** The most room beside a box's title that is kept as the title's own: enough for the glyph an element holding its
 * parts draws before its name. Room beyond it was left for what the box held, not for the title. */
const TITLE_ROOM = 24

/** The smallest an element may be resized to, either way. */
export const SMALLEST_ELEMENT = 24

/**
 * The least size a shape may be resized to: *across* and *down* either way, and for an element with a label, the
 * least height at each width (`least_heights`, the composer's: narrowest first, the narrower pair holding between
 * two), since a narrower element sets its label on more lines.
 */
export interface LeastSize {
  readonly across: number
  readonly down: number
  readonly heights?: readonly (readonly [number, number])[]
}

/** The least size *alias* may be resized to, across and down: a box its contents hold open (`fittedBoxes`); an
 * element no narrower than its longest word and glyph (A-02.08), whose label is never broken inside a word, and
 * never lower than the lines its width sets its label on. */
export const leastSizeOf = (geometry: LayoutGeometry, alias: string): LeastSize => {
  if (geometry.boxes.some((box) => box.alias === alias)) return { across: 1, down: 1 }
  const element = geometry.elements.find((one) => one.alias === alias)
  return { across: Math.max(SMALLEST_ELEMENT, element?.least_width ?? 0), down: SMALLEST_ELEMENT,
    heights: element?.least_heights }
}

/** The least height *least* allows at *width*: the last pair no wider than it. */
const leastDownAt = (least: LeastSize, width: number): number =>
  Math.max(least.down, ...(least.heights ?? []).filter(([across]) => across <= width + 1e-6).slice(-1)
    .map(([, down]) => down))

/** The least width *least* allows at *height*: the narrowest pair it holds; where it holds none, *otherwise*. */
const leastAcrossAt = (least: LeastSize, height: number, otherwise: number): number => {
  if (!least.heights?.length) return least.across
  const held = least.heights.find(([, down]) => down <= height + 1e-6)
  return Math.max(least.across, held ? held[0] : otherwise)
}

export const translated = (extent: Extent, dx: number, dy: number): Extent => ({
  left: extent.left + dx,
  top: extent.top + dy,
  right: extent.right + dx,
  bottom: extent.bottom + dy,
})

/** PlantUML's arrangement: every element where it drew it, nothing stated. */
export const drawnArrangement = (geometry: LayoutGeometry): Arrangement => ({
  elements: new Map(geometry.elements.map((element) => [element.alias, element.extent])),
  stated: new Map(),
  routes: new Map(),
})

/** Every shape's alias under the box it is drawn directly inside; `null` for the canvas. */
export const childrenOf = (geometry: LayoutGeometry): ReadonlyMap<string | null, readonly string[]> => {
  const children = new Map<string | null, string[]>()
  for (const shape of [...geometry.boxes, ...geometry.elements]) {
    const parent = shape.inside ?? null
    children.set(parent, [...(children.get(parent) ?? []), shape.alias])
  }
  return children
}

const acrossWords = (words: readonly MeasuredWord[]): readonly [number, number] | null =>
  words.length === 0
    ? null
    : [Math.min(...words.map((word) => word.x)), Math.max(...words.map((word) => word.x + word.width))]

/** *needed* widened about its middle until the box's title fits with the margin PlantUML gave it, up to
 * `TITLE_ROOM`: a box whose title set its width keeps it, a box drawn wide for what it held narrows to it. */
const wideEnoughForItsTitle = (needed: Extent, box: GeometryBox): Extent => {
  const across = acrossWords(box.words)
  if (!across) return needed
  const drawn = box.extent
  const beside = Math.min(across[0] - drawn.left, drawn.right - across[1], TITLE_ROOM)
  const least = across[1] - across[0] + 2 * Math.max(TITLE_MARGIN, beside)
  if (widthOf(needed) >= least) return needed
  const grow = (least - widthOf(needed)) / 2
  return { ...needed, left: needed.left - grow, right: needed.right + grow }
}

/**
 * A picture as a session holds it: the served one, where a box some of whose elements the session removed
 * says what it had been drawn round (`withoutElements`). Its margins are measured from that, so the room of
 * what left is not kept as margin. The served picture never says it, and is a picture in session as it is.
 */
export type PictureInSession = Omit<LayoutGeometry, 'boxes'> & {
  readonly boxes: readonly (GeometryBox & { readonly drawn_round?: Extent })[]
}

/** Every box where it is drawn now, given where the elements are and what is stated for boxes. */
export const fittedBoxes = (geometry: PictureInSession, arrangement: Arrangement): ReadonlyMap<string, Extent> => {
  const children = childrenOf(geometry)
  const boxes = new Map(geometry.boxes.map((box) => [box.alias, box]))
  const drawn = new Map(
    [...geometry.elements, ...geometry.boxes].map((shape) => [shape.alias, shape.extent] as const),
  )
  const fitted = new Map<string, Extent>()
  const now = (alias: string): Extent =>
    arrangement.elements.get(alias) ?? fit(alias)
  const fit = (alias: string): Extent => {
    const known = fitted.get(alias)
    if (known) return known
    const box = boxes.get(alias)
    if (!box) return drawn.get(alias) as Extent
    const inside = children.get(alias) ?? []
    let needed = box.extent
    if (inside.length > 0) {
      const before = box.drawn_round ?? unionOf(inside.map((child) => drawn.get(child) as Extent))
      const after = unionOf(inside.map(now))
      needed = {
        left: after.left - (before.left - box.extent.left),
        top: after.top - (before.top - box.extent.top),
        right: after.right + (box.extent.right - before.right),
        bottom: after.bottom + (box.extent.bottom - before.bottom),
      }
    }
    needed = wideEnoughForItsTitle(needed, box)
    const stated = arrangement.stated.get(alias)
    const result = stated ? unionOf([needed, stated]) : needed
    fitted.set(alias, result)
    return result
  }
  for (const box of geometry.boxes) fit(box.alias)
  return fitted
}

/** Every shape drawn inside *alias*, at any depth. */
export const descendantsOf = (geometry: LayoutGeometry, alias: string): readonly string[] =>
  descendantsIn(childrenOf(geometry), alias)

/** Everything *alias* holds, at any depth, from the shapes under each box (`childrenOf`). */
export const descendantsIn = (
  children: ReadonlyMap<string | null, readonly string[]>, alias: string,
): readonly string[] => {
  const walk = (parent: string): string[] =>
    (children.get(parent) ?? []).flatMap((child) => [child, ...walk(child)])
  return walk(alias)
}

/**
 * *arrangement* with the shapes *aliases* moved together by (dx, dy): a box carries everything it holds,
 * and a shape both chosen and carried moves once.
 */
export const movedTogether = (
  geometry: LayoutGeometry, arrangement: Arrangement, aliases: readonly string[], dx: number, dy: number,
): Arrangement => {
  const carried = new Set(aliases.flatMap((alias) => [alias, ...descendantsOf(geometry, alias)]))
  const shift = (entries: ReadonlyMap<string, Extent>): Map<string, Extent> =>
    new Map([...entries].map(([key, extent]) => [key, carried.has(key) ? translated(extent, dx, dy) : extent]))
  const elements = shift(arrangement.elements)
  return {
    ...arrangement, elements, stated: shift(arrangement.stated),
    routes: routesFollowing(geometry, arrangement.routes, elements, carried, [dx, dy]),
  }
}

/**
 * *routes* once the shapes *changed* have moved, by *shift* where they were only moved, to where
 * *elements* says: a stated route whose two ends moved together moves with them, bends and all; one
 * with a single end among them keeps its shape and stays attached (`reattached`, I3 then I4). A route
 * that states no bends has nothing to carry: its ports ride on their elements.
 */
const routesFollowing = (
  geometry: LayoutGeometry, routes: ReadonlyMap<string, Route>, elements: ReadonlyMap<string, Extent>,
  changed: ReadonlySet<string>, shift: readonly [number, number] | null,
): ReadonlyMap<string, Route> => {
  if (routes.size === 0) return routes
  const ends = new Map(geometry.relations.flatMap((one) => (one.key === undefined ? [] : [[one.key, one] as const])))
  return new Map([...routes].map(([key, route]) => {
    const relation = ends.get(key)
    if (!relation || !route.via?.length) return [key, route]
    const [sourceMoved, targetMoved] = [changed.has(relation.source), changed.has(relation.target)]
    if (sourceMoved && targetMoved && shift) {
      return [key, { ...route, via: route.via.map(([x, y]) => [x + shift[0], y + shift[1]] as const) }]
    }
    const [source, target] = [elements.get(relation.source), elements.get(relation.target)]
    return [key, (sourceMoved || targetMoved) && source && target ? reattached(route, source, target) : route]
  }))
}

/** *arrangement* with the shape *alias* moved by (dx, dy): a box carries everything it holds. */
export const moved = (
  geometry: LayoutGeometry, arrangement: Arrangement, alias: string, dx: number, dy: number,
): Arrangement => movedTogether(geometry, arrangement, [alias], dx, dy)

/** *arrangement* with each element of *corners* moved so its top-left corner is there, carrying what it holds. */
export const placedAt = (
  geometry: LayoutGeometry, arrangement: Arrangement, corners: ReadonlyMap<string, Point>,
): Arrangement => [...corners].reduce((now, [alias, to]) => {
  const from = arrangement.elements.get(alias)
  return from ? moved(geometry, now, alias, to.x - from.left, to.y - from.top) : now
}, arrangement)

/** *arrangement* with the shape *alias* given *extent*: an element's own size, a box's stated size. */
export const resized = (
  geometry: LayoutGeometry, arrangement: Arrangement, alias: string, extent: Extent,
): Arrangement => {
  if (geometry.boxes.some((box) => box.alias === alias)) {
    return { ...arrangement, stated: new Map([...arrangement.stated, [alias, extent]]) }
  }
  const elements = new Map([...arrangement.elements, [alias, extent]])
  const routes = routesFollowing(geometry, arrangement.routes, elements, new Set([alias]), null)
  return { ...arrangement, elements, routes }
}

export type Handle = 'n' | 's' | 'e' | 'w' | 'ne' | 'nw' | 'se' | 'sw'

export const HANDLES: readonly Handle[] = ['nw', 'n', 'ne', 'e', 'se', 's', 'sw', 'w']

/**
 * *start* with the edges *handle* names dragged by (dx, dy), never smaller than *least* either way — or, given
 * a least size (`leastSizeOf`), than that across and down, and never lower than its label needs at the width the
 * drag leaves. A handle that moves only a side keeps the height, so it stops at the width that height holds the
 * label at; one that moves the top or bottom takes the width as it is first.
 */
export const resizedExtent = (
  start: Extent, handle: Handle, dx: number, dy: number, least: number | LeastSize,
): Extent => {
  const size: LeastSize = typeof least === 'number' ? { across: least, down: least } : least
  const sideOnly = !handle.includes('n') && !handle.includes('s')
  const across = sideOnly ? leastAcrossAt(size, start.bottom - start.top, widthOf(start)) : size.across
  const left = handle.includes('w') ? Math.min(start.left + dx, start.right - across) : start.left
  const right = handle.includes('e') ? Math.max(start.right + dx, start.left + across) : start.right
  const down = leastDownAt(size, right - left)
  const top = handle.includes('n') ? Math.min(start.top + dy, start.bottom - down) : start.top
  const bottom = handle.includes('s') ? Math.max(start.bottom + dy, start.top + down) : start.bottom
  return { left, top, right, bottom }
}

