/**
 * A line banded by Check layout says what it breaks and what to do, by the note a shape outlined has (unit 25):
 * below the band, while the pointer rests on the line or the line is selected. The band said nothing; its words were
 * only on the band's own stroke, which few pointers find.
 */
import { describe, expect, it } from 'vitest'
import { ref } from 'vue'
import type { Breach } from '../../../../domain/layout/canvasBreaches'
import { breachFinding } from '../../../../domain/layout/canvasBreaches'
import type { LayoutGeometry } from '../../../../domain/schemas/diagramLayoutGeometry'
import type { ArrangementSession } from '../../../composables/useArrangementSession'
import { useBreachFindings } from '../useBreachFindings'

const geometry = {
  artifact_id: 'ARC@1.a.test', name: 'Test', backdrop: [], elements: [], boxes: [],
  relations: [{ index: 0, source: 'A', target: 'B' }, { index: 1, source: 'B', target: 'C' }],
} as unknown as LayoutGeometry

const band: Breach = {
  relation: 0, rule: 'crosses-an-element', tier: 'hard',
  at: [{ x: 100, y: 0 }, { x: 100, y: 40 }, { x: 200, y: 40 }, { x: 200, y: 20 }],
}
const sameBandAgain: Breach = { ...band }
const outlineOnly: Breach = { relation: 1, rule: 'unroutable', tier: 'hard', at: [] }

const findings = (asked: (number | null)[], checking = true) => {
  const session = {
    breaches: ref([band, sameBandAgain, outlineOnly]), geometry: ref(geometry), placement: ref(null),
  } as unknown as ArrangementSession
  return useBreachFindings(session, () => checking, () => [], () => asked)
}

describe('a banded line asked about', () => {
  it('has one note of its findings, at the middle of the longest stretch of its band', () => {
    const shown = findings([0, null]).findingsShown.value
    expect(shown).toHaveLength(1)
    expect(shown[0]).toMatchObject({ key: 'line:0', line: 0, extent: { left: 150, top: 40, right: 150, bottom: 40 } })
    expect(shown[0].findings).toEqual([breachFinding(band, geometry)])
  })

  it('has none for a line marked only by the outlines of its ends, which its ends already say', () => {
    expect(findings([1]).findingsShown.value).toEqual([])
  })

  it('has none while the layout is not checked', () => {
    expect(findings([0], false).findingsShown.value).toEqual([])
  })

  it('is said once however it was asked about, hovered and selected', () => {
    expect(findings([0, 0]).findingsShown.value).toHaveLength(1)
  })
})
