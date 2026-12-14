/**
 * What the canvas says of the layout rules a picture breaks while its layout is checked: the marks — a band along
 * a stretch of line, or an outline round each end of a line no route joins (`canvasDrawing.breachMarksOf`) — and,
 * for each outlined shape, its findings, what it breaks and what to do (`canvasBreaches.findingsOn`), set beside the
 * shapes the reader has asked about — selected, or under the keyboard — and announced with the shape's name. A line
 * banded for a stretch that breaks a rule says the same of itself, by the one note, beside the band, while the
 * reader asks about it — the pointer resting on it, or the line selected.
 */
import { computed } from 'vue'
import { breachFinding, distinctBreaches, findingsOn } from '../../../domain/layout/canvasBreaches'
import type { Extent, Point } from '../../../domain/layout/geometry'
import type { ArrangementSession } from '../../composables/useArrangementSession'
import { overlappingEnds } from './arrangingWarnings'
import { type BreachMark, breachMarksOf } from './canvasDrawing'

/** One note of findings, beside a shape (*alias*) or along a line (*line*, its place on the picture). */
export interface FindingsNote {
  readonly key: string
  readonly alias?: string
  readonly line?: number
  readonly extent: Extent
  readonly findings: readonly string[]
  /** The bottom of the pair a warning tag is set below, where the shape has one: the findings go under it. */
  readonly below?: number
}

/** Where a note about a stretch of line is set: the middle of its longest segment, which is on the line. */
const middleOf = (at: readonly Point[]): Point => {
  const segments = at.slice(1).map((end, index) => [at[index], end] as const)
  const [a, b] = segments.reduce((best, one) => (Math.hypot(one[1].x - one[0].x, one[1].y - one[0].y)
    > Math.hypot(best[1].x - best[0].x, best[1].y - best[0].y) ? one : best))
  return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 }
}

/**
 * *checking*: whether the layout is checked; *asked*: the shapes, by alias, whose findings are set beside them;
 * *askedLines*: the lines, by their place on the picture, whose banded stretches say what they break.
 */
export function useBreachFindings(
  session: ArrangementSession, checking: () => boolean, asked: () => readonly string[],
  askedLines: () => readonly (number | null)[] = () => [],
) {
  const extentOf = (alias: string): Extent | undefined =>
    session.placement.value?.elements.get(alias) ?? session.placement.value?.boxes.get(alias)

  const endsOf = (index: number): Extent[] => {
    const relation = session.geometry.value?.relations.find((one) => one.index === index)
    return relation ? [relation.source, relation.target].flatMap((alias) => extentOf(alias) ?? []) : []
  }
  const marks = computed((): BreachMark[] => (checking() ? breachMarksOf(session.breaches.value, endsOf) : []))

  const findingsAbout = (alias: string | null): readonly string[] =>
    (checking() && alias !== null ? findingsOn(session.breaches.value, alias, session.geometry.value) : [])

  /** The shapes the warnings tag as connected elements over each other (`ArrangingWarnings`), each with the
   * bottom of the pair its tag is set below: the findings go under the tag. */
  const tagged = computed((): ReadonlyMap<string, number> => {
    const relations = new Map((session.geometry.value?.relations ?? []).map((one) => [one.index, one]))
    const below = new Map<string, number>()
    for (const index of overlappingEnds(session.breaches.value)) {
      const relation = relations.get(index)
      const ends = relation ? [relation.source, relation.target] : []
      const bottom = Math.max(...ends.map((alias) => session.placement.value?.elements.get(alias)?.bottom
        ?? Number.NEGATIVE_INFINITY))
      for (const alias of ends) below.set(alias, Math.max(below.get(alias) ?? bottom, bottom))
    }
    return below
  })

  /** What the line *index* breaks along a stretch of it — the bands drawn on it — and where the first band is. */
  const lineFindings = (index: number): { findings: readonly string[]; at: Point } | null => {
    const banded = distinctBreaches(session.breaches.value)
      .filter(({ breach }) => breach.relation === index && !breach.boxes && breach.at.length >= 2)
    if (!checking() || banded.length === 0) return null
    const findings = [...new Set(banded.map(({ breach }) => breachFinding(breach, session.geometry.value)))]
    return { findings, at: middleOf(banded[0].breach.at) }
  }

  const findingsShown = computed((): FindingsNote[] => [
    ...[...new Set(asked())].flatMap((alias) => {
      const extent = extentOf(alias)
      const findings = findingsAbout(alias)
      return extent && findings.length > 0
        ? [{ key: alias, alias, extent, findings, below: tagged.value.get(alias) }] : []
    }),
    ...[...new Set(askedLines())].flatMap((line) => {
      const said = line === null ? null : lineFindings(line)
      if (line === null || said === null) return []
      const { x, y } = said.at
      return [{ key: `line:${line}`, line, extent: { left: x, top: y, right: x, bottom: y }, findings: said.findings }]
    }),
  ])

  return { marks, findingsAbout, findingsShown, lineFindings }
}
