// @vitest-environment jsdom
/**
 * Stepping through an element's relations (`R` / `Shift`+`R`) announces each by the words the ontology declares
 * for its type — on a data-type diagram "association", never the id "dt-association" — and the stop a relation's
 * line becomes is labelled the same way, on the diagram page and in a portable file alike.
 */
import { describe, expect, it } from 'vitest'
import { relationAnnouncement, relationStops } from '../readingKeyboard'

const relation = (conn_type: string) => ({ artifact_id: `r-${conn_type}`, conn_type, source: 'CLF-order',
  target: 'CLF-line', source_name: 'Order', target_name: 'Order Line' })

describe('a relation reached from the keyboard', () => {
  it.each([
    ['dt-association', 'association'],
    ['dt-aggregation', 'aggregation'],
    ['dt-composition', 'composition'],
    ['dt-generalization', 'generalization'],
    ['dt-dependency', 'dependency'],
    ['archimate-serving', 'serving'],
  ])('announces %s as "%s"', (connType, words) => {
    expect(relationAnnouncement(relation(connType), 'CLF-order', 1, 2)).toBe(`${words}, Order Line, 1 of 2`)
  })

  it('labels a data-type relation\'s stop by its words', () => {
    const line = document.createElementNS('http://www.w3.org/2000/svg', 'g')
    Object.assign(line, { getBBox: () => ({ x: 0, y: 0, width: 40, height: 4 }) })
    document.body.appendChild(line)
    const { stops } = relationStops(new Map([[line, relation('dt-association')]]), new Map())
    expect(stops[0]?.element.getAttribute('aria-label')).toMatch(/^association, /)
  })
})
