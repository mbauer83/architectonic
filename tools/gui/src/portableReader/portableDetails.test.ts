// @vitest-environment jsdom
/**
 * A portable file shows what the diagram page's sidebar shows of a selected element: its body, its standing and
 * what it is bound to in the model (acceptance criteria AC1–AC3, AC6, AC7 and failure modes FM5–FM7 of 0.14.1;
 * the writer's side is `tests/rendering/test_a_portable_file_shows_what_the_sidebar_shows.py`).
 */
import { describe, expect, it, vi } from 'vitest'
import { MODEL_CORRESPONDENCE } from '../ui/lib/readingWords'
import { portableReadingFrom, type PortableElement } from './portableReading'
import { renderPanel, type PanelState } from './readerPanel'

const ACTIONS = { select: vi.fn(), reach: vi.fn(), toggleFlow: vi.fn() }
const HOSTILE = '<img src=x onerror=alert(1)>'
const EVIDENCE = 'Computed in `src/pricing.py`, which rounds per line.'

const bound: PortableElement = {
  artifact_id: 'FN@1.a.price', name: 'Price the order', artifact_type: 'function', summary: 'Prices it.',
  attributes: { Owner: 'Pricing team' }, display_alias: 'FN_a', status: 'active', domain: 'common',
  content: `## Price the order\n\nPrices it.\n\n## Notes\n\n${EVIDENCE}`, correspondences: [],
}
const step: PortableElement = {
  artifact_id: 'ACT@1.b.flow#action/price', name: 'Price', artifact_type: 'action', summary: '', attributes: {},
  display_alias: 'price', status: '', domain: '', content: '',
  correspondences: [{ kind: 'represents', element: bound }],
}

const panelFor = (selected: PortableElement): HTMLElement => {
  const state: PanelState = {
    selected: [selected], relation: null, incoming: [], outgoing: [], reach: { incoming: 1, outgoing: 1 },
    flowOn: false, flowOffered: false, follows: '', terms: '',
  }
  const panel = document.createElement('aside')
  renderPanel(panel, state, ACTIONS)
  return panel
}

describe('a selected element in a portable file', () => {
  it('AC3: a bound step lists what it corresponds to, by kind, with the bound element', () => {
    const list = panelFor(step).querySelector('.pr-correspondences')
    expect(list?.querySelector('h3')?.textContent).toBe(MODEL_CORRESPONDENCE)
    expect(list?.querySelector('.pr-kind')?.textContent).toBe('represents')
    expect(list?.querySelector('.pr-bound h2')?.textContent).toBe('Price the order')
  })

  it('AC1: the bound element shows its body below its restated name, evidence included', () => {
    const bodyOf = panelFor(step).querySelector('.pr-bound')
    expect([...bodyOf?.querySelectorAll('.pr-summary') ?? []].map((one) => one.textContent))
      .toEqual(['Prices it.', EVIDENCE])
    expect(bodyOf?.querySelector('h2')?.textContent).toBe('Price the order')
  })

  it('AC1: a heading of the body is shown as a heading, by its words', () => {
    const headings = panelFor(step).querySelectorAll('.pr-bound .pr-section')
    expect([...headings].map((one) => one.textContent)).toEqual(['Notes'])
  })

  it('AC2: it shows its domain and status as chips, and nothing where there are none', () => {
    const panel = panelFor(step)
    expect([...panel.querySelectorAll('.pr-bound .pr-standing .pr-chip')].map((chip) => chip.textContent))
      .toEqual(['common', 'active'])
    expect(panel.querySelector(':scope > .pr-element > .pr-standing')).toBeNull()
  })

  it('AC7: an element of a file written before bodies were carried shows its summary', () => {
    const older = { ...bound, content: '', summary: 'Prices it.' }
    expect(panelFor(older).querySelector('.pr-summary')?.textContent).toBe('Prices it.')
  })

  it('AC6/FM5: stored text holding markup is shown as its characters, and makes no element', () => {
    const hostile = { ...bound, name: HOSTILE, content: `${HOSTILE}\n\n## Notes\n\n${HOSTILE}`, status: HOSTILE }
    const panel = panelFor({ ...step, correspondences: [{ kind: HOSTILE, element: hostile }] })
    expect(panel.querySelector('img')).toBeNull()
    expect(panel.textContent).toContain(HOSTILE)
  })
})

const fileWith = (elements: unknown): string => JSON.stringify({ diagram_id: 'ACT@1.b.flow', elements })

describe('reading what the file states of an element', () => {
  it('AC7: a file written before 0.14.1 reads, with no body, standing or correspondences', () => {
    const [element] = portableReadingFrom(fileWith([
      { artifact_id: 'x', name: 'X', artifact_type: 'action', summary: 's', attributes: {}, display_alias: 'x' },
    ])).elements
    expect(element).toMatchObject({ content: '', status: '', domain: '', correspondences: [] })
  })

  it('FM6: malformed correspondences are left out and the rest is read', () => {
    const [element] = portableReadingFrom(fileWith([{
      artifact_id: 'x', name: 'X', content: 7, status: ['active'],
      correspondences: [
        { kind: 'represents', element: 'not an object' }, { kind: 'represents', element: { name: 'no id' } }, 'junk',
        { kind: 'refines', element: { artifact_id: 'FN@1.a.price', name: 'Price the order' } },
      ],
    }])).elements
    expect(element?.content).toBe('')
    expect(element?.status).toBe('')
    expect(element?.correspondences.map((item) => [item.kind, item.element.artifact_id]))
      .toEqual([['refines', 'FN@1.a.price']])
  })

  it('FM6: correspondences that are not a list read as none', () => {
    const [element] = portableReadingFrom(fileWith([{ artifact_id: 'x', correspondences: { not: 'a list' } }])).elements
    expect(element?.correspondences).toEqual([])
  })

  it('FM7: a bound element\'s own correspondences are not followed', () => {
    const cycle = { artifact_id: 'a', name: 'A', correspondences: [] as unknown[] }
    cycle.correspondences.push({ kind: 'represents', element: cycle })
    const [element] = portableReadingFrom(JSON.stringify({
      elements: [{ artifact_id: 'a', correspondences: [{ kind: 'represents', element: { ...cycle, correspondences: [
        { kind: 'represents', element: { artifact_id: 'deeper' } }] } }] }],
    })).elements
    expect(element?.correspondences[0]?.element.correspondences).toEqual([])
  })
})
