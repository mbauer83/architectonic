/**
 * What the lines of the canvas's picture break: each relation's breaches of the rules, by tier.
 *
 * Asked of the rules as they are stated, not restated: the readability rules and their tiers come from
 * `routeQuality` (`RULE_TIERS`), staying attached from `attachment`. Hard: a line through text, a bend
 * at a decorated end, a run along another line or a border, a line through another element (I5), a
 * line no route reaches, two connected elements over each other. Soft: a jog. The two other soft rules
 * — heads together, a label obscured — have no browser mirror yet, so the canvas does not count them.
 *
 * And one rule of the arrangement itself, not of a line: two boxes drawn over each other where neither
 * is inside the other (B200 4.6) — an own box dragged across a layer box. Soft: both are drawn where they
 * are and nothing is refused; it mirrors the picture check the verifier reports as W372, with its margin.
 */
import type { Extent, Point } from './geometry'
import { elementsCrossed, endsConflict } from './attachment'
import { RULE_TIERS, bendsAtEnds, kinks, runIndex, runsAlongIn, textsCrossed } from './routeQuality'
import type { Tier } from './routeQuality'
import type { LayoutGeometry } from '../schemas/diagramLayoutGeometry'
import type { Placement } from './canvasRouting'

export type Rule =
  | 'text'
  | 'bend-at-an-end'
  | 'runs-along'
  | 'jog'
  | 'crosses-an-element'
  | 'unroutable'
  | 'ends-overlap'
  | 'boxes-overlap'

/** Staying attached is never given up, so every rule of it is hard. */
const ATTACHMENT_TIERS: Readonly<Record<'crosses-an-element' | 'unroutable' | 'ends-overlap', Tier>> = {
  'crosses-an-element': 'hard',
  unroutable: 'hard',
  'ends-overlap': 'hard',
}

/** The place a breach of no line states for its relation. */
export const NO_RELATION = -1

/** How much two boxes must share, in each direction, to count as drawn over each other (`picture_checks`). */
const OVERLAP_MARGIN = 1

export const tierOf = (rule: Rule): Tier =>
  rule === 'boxes-overlap' ? 'soft' : rule in ATTACHMENT_TIERS
    ? ATTACHMENT_TIERS[rule as keyof typeof ATTACHMENT_TIERS]
    : (RULE_TIERS[rule] ?? 'hard')

export interface Breach {
  /** The relation's place on the picture; `NO_RELATION` for a breach of no line. */
  readonly relation: number
  readonly rule: Rule
  readonly tier: Tier
  /** Where to mark it: the stretch of line that breaks it, or the whole line. */
  readonly at: readonly Point[]
  /** For two boxes drawn over each other: their aliases, and the area both cover, which is what is marked. */
  readonly boxes?: readonly [string, string]
  readonly area?: Extent
}

const breach = (relation: number, rule: Rule, at: readonly Point[]): Breach =>
  ({ relation, rule, tier: tierOf(rule), at })

const segment = (course: readonly Point[], index: number): Point[] => [course[index], course[index + 1]]

const boxesAround = (geometry: LayoutGeometry, alias: string): Set<string> => {
  const inside = new Map(geometry.boxes.map((box) => [box.alias, box.inside]))
  const around = new Set<string>()
  for (let outer = inside.get(alias); outer !== undefined && !around.has(outer); outer = inside.get(outer)) {
    around.add(outer)
  }
  return around
}

/** Each pair of boxes drawn over each other where neither is drawn inside the other. */
export const boxOverlaps = (geometry: LayoutGeometry, placement: Placement): Breach[] => {
  const extentOf = (alias: string): Extent | undefined => placement.boxes.get(alias) ?? placement.elements.get(alias)
  const around = new Map(geometry.boxes.map((box) => [box.alias, boxesAround(geometry, box.alias)]))
  return geometry.boxes.flatMap((first, index) => geometry.boxes.slice(index + 1).flatMap((second): Breach[] => {
    const one = extentOf(first.alias)
    const other = extentOf(second.alias)
    if (!one || !other || around.get(first.alias)?.has(second.alias) || around.get(second.alias)?.has(first.alias)) {
      return []
    }
    const area: Extent = {
      left: Math.max(one.left, other.left), top: Math.max(one.top, other.top),
      right: Math.min(one.right, other.right), bottom: Math.min(one.bottom, other.bottom),
    }
    if (area.right - area.left <= OVERLAP_MARGIN || area.bottom - area.top <= OVERLAP_MARGIN) return []
    return [{
      relation: NO_RELATION, rule: 'boxes-overlap', tier: tierOf('boxes-overlap'), at: [],
      boxes: [first.alias, second.alias], area,
    }]
  }))
}

/** Every breach of every relation, given each relation's course now (by its place) and where shapes are;
 * and after them the boxes drawn over each other. */
export const breachesOf = (
  geometry: LayoutGeometry,
  placement: Placement,
  courses: ReadonlyMap<number, readonly Point[]>,
  text: ReadonlyMap<string, Extent>,
  unroutable: ReadonlySet<number> = new Set(),
): Breach[] => {
  const extents = new Map([...placement.elements, ...placement.boxes])
  const runs = runIndex(courses, [...extents.values()])
  return [...geometry.relations.flatMap((relation): Breach[] => {
    const source = extents.get(relation.source)
    const target = extents.get(relation.target)
    const conflict = source && target && endsConflict(source, target)
      ? [breach(relation.index, 'ends-overlap', [])]
      : []
    const course = courses.get(relation.index)
    if (unroutable.has(relation.index) || !course) return [...conflict, breach(relation.index, 'unroutable', [])]
    return [
      ...conflict,
      ...textsCrossed(course, text).map(() => breach(relation.index, 'text', course)),
      ...bendsAtEnds(course, relation.decorated).map((end) =>
        breach(relation.index, 'bend-at-an-end', end === 'A:source' ? course.slice(0, 2) : course.slice(-2))),
      ...runsAlongIn(course, runs, relation.index).map((index) =>
        breach(relation.index, 'runs-along', segment(course, index))),
      ...kinks(course).map((index) => breach(relation.index, 'jog', segment(course, index))),
      ...elementsCrossed(course, placement.elements, [relation.source, relation.target]).map(() =>
        breach(relation.index, 'crosses-an-element', course)),
    ]
  }), ...boxOverlaps(geometry, placement)]
}

/** How many breaches there are of each tier. */
export const countByTier = (breaches: readonly Breach[]): Readonly<Record<Tier, number>> => ({
  hard: breaches.filter((one) => one.tier === 'hard').length,
  soft: breaches.filter((one) => one.tier === 'soft').length,
})

/** Each rule in a reader's words, as a line breaking it is described. */
const RULE_WORDS: Readonly<Record<Rule, string>> = {
  text: 'runs through text',
  'bend-at-an-end': 'bends at a decorated end',
  'runs-along': 'runs along another line or a border',
  jog: 'jogs',
  'crosses-an-element': 'crosses an element it does not join',
  unroutable: 'has no route that keeps every rule',
  'ends-overlap': 'joins two elements drawn over each other',
  'boxes-overlap': 'overlaps',
}

const keyOf = (one: Breach): string =>
  `${one.relation}:${one.rule}:${one.at.map((point) => `${point.x},${point.y}`).join(' ')}${
    one.boxes ? `:${one.boxes.join(',')}` : ''}`

type Box = LayoutGeometry['boxes'][number]

/** A box as a sentence names it, by kind as well as label: two boxes may carry one label (B200 4.6). */
const boxNamed = (box: Box): string => {
  const kind = box.kind === 'domain' ? 'the automatic layer box '
    : box.kind === 'type' ? 'the automatic type box '
      : box.kind === 'authored-grouping' ? 'the box ' : ''
  return `${kind}“${box.label}”`
}

/** The breaches a reader is shown: a rule broken twice over the same stretch of a line is one breach. */
export const distinctBreaches = (breaches: readonly Breach[]): { key: string; breach: Breach }[] =>
  [...new Map(breaches.map((one) => [keyOf(one), one])).entries()].map(([key, breach]) => ({ key, breach }))

/** A breach in a reader's words: the line, by the elements it joins, and the rule it breaks. */
export const breachSentence = (breach: Breach, geometry: LayoutGeometry | null): string => {
  if (breach.boxes) {
    const [first, second] = breach.boxes.map((alias) => {
      const box = geometry?.boxes.find((one) => one.alias === alias)
      return box ? boxNamed(box) : alias
    })
    return `${first.charAt(0).toUpperCase()}${first.slice(1)} ${RULE_WORDS[breach.rule]} ${second}`
  }
  const relation = geometry?.relations.find((one) => one.index === breach.relation)
  const named = (alias: string): string =>
    geometry?.elements.find((one) => one.alias === alias)?.label
    ?? geometry?.boxes.find((one) => one.alias === alias)?.label ?? alias
  const line = relation ? `${named(relation.source)} → ${named(relation.target)}` : 'A line'
  return `${line} ${RULE_WORDS[breach.rule]}`
}
