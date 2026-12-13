/**
 * What the canvas says of the layout rules a picture breaks while its layout is checked: the marks — a band along
 * a stretch of line, or an outline round each end of a line no route joins (`canvasDrawing.breachMarksOf`) — and,
 * for each outlined shape, its findings, what it breaks and what to do (`canvasBreaches.findingsOn`), set beside the
 * shapes the reader has asked about — selected, or under the keyboard — and announced with the shape's name.
 */
import { computed } from 'vue'
import { findingsOn } from '../../../domain/layout/canvasBreaches'
import type { Extent } from '../../../domain/layout/geometry'
import type { ArrangementSession } from '../../composables/useArrangementSession'
import { overlappingEnds } from './arrangingWarnings'
import { type BreachMark, breachMarksOf } from './canvasDrawing'

/** *checking*: whether the layout is checked; *asked*: the shapes, by alias, whose findings are set beside them. */
export function useBreachFindings(
  session: ArrangementSession, checking: () => boolean, asked: () => readonly string[],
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

  const findingsShown = computed(() => [...new Set(asked())].flatMap((alias) => {
    const extent = extentOf(alias)
    const findings = findingsAbout(alias)
    return extent && findings.length > 0 ? [{ alias, extent, findings, below: tagged.value.get(alias) }] : []
  }))

  return { marks, findingsAbout, findingsShown }
}
