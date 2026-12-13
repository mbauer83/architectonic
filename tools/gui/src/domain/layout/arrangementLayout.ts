/**
 * An arrangement and the layout block a diagram states for it, both ways, and what an edit changed.
 *
 * - `arrangedBy` reads a stored block onto PlantUML's picture: each element at its corner, at its
 *   stated size or the one PlantUML drew; each box at its stated extent. Positions a block does not
 *   state stay where PlantUML put them, as the composer leaves them.
 * - `layoutOf` writes an arrangement down, as a first layout is (`first_layout.py`): every element at
 *   its corner — one holding its parts too — sized only where resized or stated; a grouping box only where
 *   it is stated — read from the stored block or sized in the session — since every other one is fitted
 *   round its members (owner, 2026-11-29).
 * - `layoutPatchBetween` is the patch that turns the stored block into another one, each entry
 *   checked against what was read, so a layout changed meanwhile is refused rather than overwritten.
 * - `arrangedUnits` counts what an edit arranged: a box moved with its contents is one change, not
 *   one per member, and a box that only grew around a moved member is not a change of its own;
 *   `shapedLines` names each line whose stated route an edit changed.
 *
 * A relation's route is written as the block spells it (`Route`): only what was stated, by relation key.
 */
import type { Extent } from './geometry'
import { heightOf, unionOf, widthOf } from './geometry'
import type { DiagramLayoutSchema } from '../schemas/diagramLayout'
import type { LayoutGeometry } from '../schemas/diagramLayoutGeometry'
import type { Route } from './orthogonal'
import { halfUp } from './orthogonal'
import { fraction } from './attachment'
import type { Arrangement } from './canvasArrangement'
import { type PictureInSession, childrenOf, drawnArrangement } from './canvasArrangement'
import { placementOf } from './canvasRouting'
import { statedWhole } from './canvasRouteEdits'
import type { RoutedConnector } from './routing/scene'

/**
 * *geometry* less the elements *removed* names, by alias, and every line into them. A box that held one keeps
 * what it was drawn round (`drawn_round`), so it is fitted to what is left with the margins it had.
 */
export const withoutElements = (geometry: PictureInSession, removed: ReadonlySet<string>): PictureInSession => {
  if (removed.size === 0) return geometry
  const drawn = new Map([...geometry.elements, ...geometry.boxes].map((shape) => [shape.alias, shape.extent]))
  const held = childrenOf(geometry)
  return {
    ...geometry,
    elements: geometry.elements.filter((one) => !removed.has(one.alias)),
    boxes: geometry.boxes.map((box) => {
      const inside = held.get(box.alias) ?? []
      return box.drawn_round || !inside.some((alias) => removed.has(alias)) ? box
        : { ...box, drawn_round: unionOf(inside.map((alias) => drawn.get(alias) as Extent)) }
    }),
    relations: geometry.relations.filter((one) => !removed.has(one.source) && !removed.has(one.target)),
  }
}

/** A shape's place as a layout block states it: its corner, and its size where it states one. */
export interface Placed {
  readonly x: number
  readonly y: number
  readonly w?: number
  readonly h?: number
}

/** The sections of a layout block an arrangement states. */
export interface ArrangedLayout {
  readonly elements: Readonly<Record<string, Placed>>
  readonly boxes: Readonly<Record<string, Placed>>
  readonly relations?: Readonly<Record<string, Route>>
  /** The stacking, by the key that names the shape in `elements` or `boxes`. */
  readonly z?: Readonly<Record<string, number>>
}

/** The sections of a stored block an arrangement reads and writes: the layout contract's own. */
export type StoredLayout = Pick<typeof DiagramLayoutSchema.Type, 'elements' | 'boxes' | 'relations' | 'z'>

/** The layout a diagram arranged by hand states: *layout* where it places a shape or stacks one, else null. */
export const placingLayout = <L extends StoredLayout>(layout: L | null | undefined): L | null =>
  (layout && (layout.elements || layout.boxes || layout.z) ? layout : null)

/** Every shape's alias by the key a layout names it by; a shape the layout cannot name is absent. */
const aliasesByKey = (geometry: LayoutGeometry): ReadonlyMap<string, string> =>
  new Map([...geometry.elements, ...geometry.boxes].flatMap((shape) =>
    (shape.key === undefined ? [] : [[shape.key, shape.alias] as const])))

const SAME = 0.5

const extentAt = (placed: Placed, drawn: Extent): Extent => ({
  left: placed.x,
  top: placed.y,
  right: placed.x + (placed.w ?? widthOf(drawn)),
  bottom: placed.y + (placed.h ?? heightOf(drawn)),
})

/** The arrangement *stored* states over PlantUML's picture *geometry*. */
export const arrangedBy = (geometry: LayoutGeometry, stored: StoredLayout): Arrangement => {
  const drawn = drawnArrangement(geometry)
  const elementsStated = stored.elements ?? {}
  const boxesStated = stored.boxes ?? {}
  const elements = new Map([...drawn.elements].map(([alias, extent]) => {
    const key = geometry.elements.find((one) => one.alias === alias)?.key
    const placed = key === undefined ? undefined : elementsStated[key]
    return [alias, placed ? extentAt(placed, extent) : extent] as const
  }))
  const stated = new Map(geometry.boxes.flatMap((box): [string, Extent][] => {
    const placed = box.key === undefined ? undefined
      : (box.section === 'elements' ? elementsStated : boxesStated)[box.key]
    return placed ? [[box.alias, extentAt(placed, box.extent)]] : []
  }))
  const drawnKeys = new Set(geometry.relations.flatMap((one) => (one.key === undefined ? [] : [one.key])))
  const routes = new Map(Object.entries(stored.relations ?? {}).filter(([key]) => drawnKeys.has(key)))
  const aliases = aliasesByKey(geometry)
  const z = new Map(Object.entries(stored.z ?? {}).flatMap(([key, value]): [string, number][] => {
    const alias = aliases.get(key)
    return alias === undefined ? [] : [[alias, value]]
  }))
  return { elements, stated, routes, ...(z.size ? { z } : {}) }
}

/*
 * The layout block states every position, size, bend and offset as a whole number and every place along a side as a
 * fraction from 0 to 1, and refuses anything else (`layout_block.py`). The canvas works in PlantUML's picture, whose
 * extents are fractional, and from the pointer at whatever zoom is shown, so a gesture can reach any number at all —
 * a box snapped to the grid from a fractional edge carries the bends of the lines it holds by the same fraction.
 * The two writers below are where the arrangement becomes the block, and the one place it is rounded, by the one
 * rounding both languages share (`halfUp`).
 */
const placedAt = (extent: Extent, sized: boolean): Placed => ({
  x: halfUp(extent.left),
  y: halfUp(extent.top),
  ...(sized ? { w: Math.max(1, halfUp(widthOf(extent))), h: Math.max(1, halfUp(heightOf(extent))) } : {}),
})

const whole = ([x, y]: readonly [number, number]): readonly [number, number] => [halfUp(x), halfUp(y)]
const wholeOffset = (offset: { readonly dx: number; readonly dy: number }) =>
  ({ dx: halfUp(offset.dx), dy: halfUp(offset.dy) })

/** *route* as the layout block states one: its bends and offsets whole numbers, its places along a side fractions. */
export const writtenRoute = (route: Route): Route => ({
  ...route,
  ...(route.from ? { from: { ...route.from, at: fraction(route.from.at) } } : {}),
  ...(route.to ? { to: { ...route.to, at: fraction(route.to.at) } } : {}),
  ...(route.via ? { via: route.via.map(whole) } : {}),
  ...(route.label ? { label: { at: fraction(route.label.at), ...wholeOffset(route.label) } } : {}),
  ...(route.from_text ? { from_text: wholeOffset(route.from_text) } : {}),
  ...(route.to_text ? { to_text: wholeOffset(route.to_text) } : {}),
})

const resized = (now: Extent, drawn: Extent): boolean =>
  Math.abs(widthOf(now) - widthOf(drawn)) > SAME || Math.abs(heightOf(now) - heightOf(drawn)) > SAME

/** *arrangement* written down by the key the layout names each shape by: every element, and each box it states. */
export const layoutOf = (geometry: LayoutGeometry, arrangement: Arrangement): ArrangedLayout => {
  const placement = placementOf(geometry, arrangement)
  const elements: Record<string, Placed> = {}
  const boxes: Record<string, Placed> = {}
  for (const element of geometry.elements) {
    const now = placement.elements.get(element.alias)
    if (element.key !== undefined && now) elements[element.key] = placedAt(now, resized(now, element.extent))
  }
  for (const box of geometry.boxes) {
    const now = placement.boxes.get(box.alias)
    if (box.key === undefined || !now) continue
    const sized = arrangement.stated.has(box.alias)
    // An element holding its parts is an element: always placed, sized only where stated. A grouping box only
    // where stated, since every other one is fitted round its members.
    if (box.section === 'elements') elements[box.key] = placedAt(now, sized)
    else if (sized) boxes[box.key] = placedAt(now, true)
  }
  const keys = new Map([...aliasesByKey(geometry)].map(([key, alias]) => [alias, key]))
  const z = Object.fromEntries([...arrangement.z ?? []].flatMap(([alias, value]): [string, number][] => {
    const key = keys.get(alias)
    return key === undefined ? [] : [[key, value]]
  }))
  const relations = Object.fromEntries([...arrangement.routes].map(([key, route]) => [key, writtenRoute(route)]))
  return { elements, boxes, relations, ...(Object.keys(z).length ? { z } : {}) }
}

/** One entry of a layout patch: what it becomes (null removes it) and what it was read as. */
export interface EntryChange<Value = Placed> {
  readonly value: Value | null
  readonly based_on: Value | null
}

export type ArrangementPatch = {
  readonly elements: Readonly<Record<string, EntryChange>>
  readonly boxes: Readonly<Record<string, EntryChange>>
  readonly relations: Readonly<Record<string, EntryChange<Route>>>
  readonly z: Readonly<Record<string, EntryChange<number>>>
}

const samePlaced = (one: Placed | undefined, other: Placed | undefined): boolean =>
  one?.x === other?.x && one?.y === other?.y && one?.w === other?.w && one?.h === other?.h

/** Whether two routes state the same: the same parts, each the same, whatever order they were written in. */
export const sameRoute = (one: Route | undefined, other: Route | undefined): boolean => {
  const written = (route: Route | undefined) => route && JSON.stringify([route.from, route.to, route.via, route.label])
  return written(one) === written(other)
}

const sectionPatch = <Value>(
  stored: Readonly<Record<string, Value>>, wanted: Readonly<Record<string, Value>>,
  same: (one: Value | undefined, other: Value | undefined) => boolean,
): Record<string, EntryChange<Value>> =>
  Object.fromEntries([...new Set([...Object.keys(stored), ...Object.keys(wanted)])].flatMap((key) =>
    same(stored[key], wanted[key]) ? []
      : [[key, { value: wanted[key] ?? null, based_on: stored[key] ?? null }]]))

/** The patch turning *stored* into *wanted*; null for *wanted* removes every entry *stored* holds. */
export const layoutPatchBetween = (stored: StoredLayout, wanted: ArrangedLayout | null): ArrangementPatch => ({
  elements: sectionPatch(stored.elements ?? {}, wanted?.elements ?? {}, samePlaced),
  boxes: sectionPatch(stored.boxes ?? {}, wanted?.boxes ?? {}, samePlaced),
  relations: sectionPatch<Route>(stored.relations ?? {}, wanted?.relations ?? {}, sameRoute),
  z: sectionPatch<number>(stored.z ?? {}, wanted?.z ?? {}, (one, other) => one === other),
})

export const patchIsEmpty = (patch: ArrangementPatch): boolean =>
  [patch.elements, patch.boxes, patch.relations, patch.z].every((section) => Object.keys(section).length === 0)

/** Whether two extents are the same place and size, to within rounding; never where either is missing. */
export const sameExtent = (one: Extent | undefined, other: Extent | undefined): boolean =>
  one !== undefined && other !== undefined && Math.abs(one.left - other.left) <= SAME
  && Math.abs(one.top - other.top) <= SAME && !resized(one, other)

const shiftOf = (from: Extent, to: Extent): readonly [number, number] => [to.left - from.left, to.top - from.top]

/**
 * The shapes an edit arranged from *before* to *after*, by alias: an element moved or resized, a box
 * stated anew. A shape carried by a box that moved by the same amount is the box's change, not its own.
 */
export const arrangedUnits = (
  geometry: LayoutGeometry, before: Arrangement, after: Arrangement,
): readonly string[] => {
  const inside = new Map([...geometry.boxes, ...geometry.elements].map((shape) => [shape.alias, shape.inside]))
  const was = placementOf(geometry, before)
  const now = placementOf(geometry, after)
  const extentIn = (placement: typeof was, alias: string): Extent | undefined =>
    placement.elements.get(alias) ?? placement.boxes.get(alias)
  const changed = (alias: string): boolean => {
    const box = geometry.boxes.some((one) => one.alias === alias)
    const [from, to] = [extentIn(was, alias), extentIn(now, alias)]
    if (!box) return !sameExtent(from, to)
    const statedAnew = (before.stated.has(alias) || after.stated.has(alias))
      && !sameExtent(before.stated.get(alias), after.stated.get(alias))
    // Moved whole, contents and all; a box that only grew round a moved member is not arranged.
    const movedWhole = from !== undefined && to !== undefined && !resized(from, to) && !sameExtent(from, to)
    return statedAnew || movedWhole
  }
  const carried = (alias: string): boolean => {
    const parent = inside.get(alias)
    const [from, to, parentFrom, parentTo] = [
      extentIn(was, alias), extentIn(now, alias),
      parent === undefined ? undefined : extentIn(was, parent),
      parent === undefined ? undefined : extentIn(now, parent),
    ]
    if (!parent || !from || !to || !parentFrom || !parentTo || !changed(parent)) return false
    const [dx, dy] = shiftOf(from, to)
    const [px, py] = shiftOf(parentFrom, parentTo)
    return Math.abs(dx - px) <= SAME && Math.abs(dy - py) <= SAME
  }
  const restacked = (alias: string): boolean => (before.z?.get(alias) ?? 0) !== (after.z?.get(alias) ?? 0)
  return [...inside.keys()].filter((alias) => (changed(alias) && !carried(alias)) || restacked(alias))
}

/** The lines whose stated route an edit changed from *before* to *after*, by their place on the picture. */
export const shapedLines = (geometry: LayoutGeometry, before: Arrangement, after: Arrangement): readonly number[] =>
  geometry.relations.filter((relation) => relation.key !== undefined
    && !sameRoute(before.routes.get(relation.key), after.routes.get(relation.key))).map((relation) => relation.index)

/**
 * The lines an edit arranged of themselves (sketch 01·6): stated anew from *before* to *after* while
 * neither end was placed elsewhere. A line that follows an end moved, or carried by its box, is part of
 * that end's arranging and no change of its own.
 */
export const linesArranged = (geometry: LayoutGeometry, before: Arrangement, after: Arrangement): readonly number[] => {
  const [was, now] = [placementOf(geometry, before), placementOf(geometry, after)]
  const stayed = (alias: string): boolean => sameExtent(
    was.elements.get(alias) ?? was.boxes.get(alias), now.elements.get(alias) ?? now.boxes.get(alias))
  const ends = new Map(geometry.relations.map((relation) => [relation.index, [relation.source, relation.target]]))
  return shapedLines(geometry, before, after).filter((index) => (ends.get(index) ?? []).every(stayed))
}

/**
 * What Save states for the lines the session moved (owner, 2026-11-24): each line with an end on an
 * element now placed elsewhere than in *reference* is written as the course the editor showed, so a
 * saved diagram keeps the lines that were seen. So is each line in *rerouted* — one something moved
 * across, which the composer would otherwise route again (`linesRoutedAgain`): the saved picture is
 * the one shown, and the server has no line left to route. Lines nothing moved stay PlantUML's, and a
 * route the user stated by hand (*stated*) is kept as stated.
 */
export const shownRoutesOfMoved = (
  geometry: LayoutGeometry, reference: Arrangement, now: Arrangement,
  routed: ReadonlyMap<string, RoutedConnector>, rerouted: ReadonlySet<number> = new Set(),
): Record<string, Route> => {
  const moved = (alias: string) => !sameExtent(reference.elements.get(alias), now.elements.get(alias))
  return Object.fromEntries(geometry.relations.flatMap((relation): [string, Route][] => {
    const connector = routed.get(String(relation.index))
    if (relation.key === undefined || now.routes.has(relation.key) || connector === undefined) return []
    return moved(relation.source) || moved(relation.target) || rerouted.has(relation.index)
      ? [[relation.key, statedWhole(connector)]] : []
  }))
}

