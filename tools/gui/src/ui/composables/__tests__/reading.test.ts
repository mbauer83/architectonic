// @vitest-environment jsdom
//
// The reading both the diagram page and the graph explorers hold: what a focus reaches along the drawn
// relations, and the latching flow toggle. One core, so a reach or a flow means the same on each surface.

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent, ref } from 'vue'
import type { ReadingRelation } from '../../../domain/diagramReading'
import { STORAGE_KEYS } from '../../lib/applicationStorage'
import { useReading } from '../useReading'

const RELATIONS: ReadingRelation[] = [
  { id: 'ab', source: 'A', target: 'B', directed: true },
  { id: 'bc', source: 'B', target: 'C', directed: true },
  { id: 'cd', source: 'C', target: 'D', directed: false },
  { id: 'xa', source: 'X', target: 'A', directed: true },
]

const prefersReducedMotion = (reduce: boolean) => {
  vi.stubGlobal('matchMedia', (query: string) => ({
    matches: reduce && query.includes('prefers-reduced-motion: reduce'),
    media: query, addEventListener: () => {}, removeEventListener: () => {},
  }))
}

const readingOf = (selected: readonly string[]) => {
  const focus = ref(selected)
  const relations = ref(RELATIONS)
  let api!: ReturnType<typeof useReading>
  createApp(defineComponent({
    setup() {
      api = useReading({ focus, relations })
      return () => null
    },
  })).mount(document.createElement('div'))
  return { ...api, focus, relations }
}

beforeEach(() => { localStorage.clear(); prefersReducedMotion(false) })
afterEach(() => { vi.unstubAllGlobals() })

describe('a reading', () => {
  it('reaches one step each way from the focus, and is no reading without one', () => {
    const reading = readingOf(['A'])
    expect(reading.reading.value).toBe(true)
    expect(reading.reached.value.outgoing).toEqual(['B'])
    expect(reading.reached.value.incoming).toEqual(['X'])
    expect([...reading.reached.value.relations].sort()).toEqual(['ab', 'xa'])

    reading.focus.value = []
    expect(reading.reading.value).toBe(false)
    expect(reading.reached.value.relations.size).toBe(0)
  })

  it('follows the reach it is given', () => {
    const reading = readingOf(['A'])
    reading.reach.value = { incoming: 0, outgoing: 'all' }
    expect(reading.reached.value.incoming).toEqual([])
    expect(reading.reached.value.outgoing).toEqual(['B', 'C', 'D'])
  })

  it('shows no flow until the toggle is on, then the reached relations with their direction', () => {
    const reading = readingOf(['B'])
    expect(reading.flow.value).toBeNull()

    reading.toggleFlow()
    expect(reading.flowOn.value).toBe(true)
    expect([...(reading.flow.value?.keys() ?? [])].sort()).toEqual(['ab', 'bc'])

    reading.reach.value = { incoming: 0, outgoing: 2 }
    expect([...(reading.flow.value?.entries() ?? [])].map(([id, relation]) => [id, relation.directed]))
      .toEqual([['bc', true], ['cd', false]])

    reading.focus.value = []
    expect(reading.flow.value).toBeNull()
  })

  it('remembers the flow toggle for the next surface that reads', () => {
    readingOf(['A']).toggleFlow()
    expect(localStorage.getItem(STORAGE_KEYS.readingFlow)).toBe('1')
    expect(readingOf(['A']).flowOn.value).toBe(true)

    readingOf(['A']).toggleFlow()
    expect(readingOf(['A']).flowOn.value).toBe(false)
  })

  it('leaves the toggle where it is under reduced motion', () => {
    prefersReducedMotion(true)
    const reading = readingOf(['A'])
    expect(reading.flowOffered.value).toBe(false)
    reading.toggleFlow()
    expect(reading.flowOn.value).toBe(false)
    expect(localStorage.getItem(STORAGE_KEYS.readingFlow)).toBeNull()
  })

  it('offers no flow under reduced motion and draws none, whatever was remembered', () => {
    localStorage.setItem(STORAGE_KEYS.readingFlow, '1')
    prefersReducedMotion(true)
    const reading = readingOf(['A'])

    expect(reading.flowOffered.value).toBe(false)
    expect(reading.flowOn.value).toBe(false)
    expect(reading.flow.value).toBeNull()
  })
})

describe('the flow on the whole diagram', () => {
  const wholeOf = (selected: readonly string[], offered = true) => {
    const focus = ref(selected)
    let api!: ReturnType<typeof useReading>
    createApp(defineComponent({
      setup() {
        api = useReading({ focus, relations: ref(RELATIONS), wholeOffered: ref(offered) })
        return () => null
      },
    })).mount(document.createElement('div'))
    return { ...api, focus }
  }

  it('is off until the reader switches it on, and then shows every relation while nothing is selected', () => {
    const reading = wholeOf([])
    expect(reading.whole.value).toBe(false)
    expect(reading.flow.value).toBeNull()

    reading.toggleWholeFlow()

    expect(reading.whole.value).toBe(true)
    expect([...reading.flow.value!.keys()].sort()).toEqual(['ab', 'bc', 'cd', 'xa'])
  })

  it('narrows to what a selection reaches, and returns to the whole when the selection is cleared', () => {
    const reading = wholeOf([])
    reading.toggleWholeFlow()

    reading.focus.value = ['A']
    expect(reading.whole.value).toBe(false)
    expect([...reading.flow.value!.keys()].sort()).toEqual(['ab', 'xa'])

    reading.focus.value = []
    expect(reading.flow.value!.size).toBe(RELATIONS.length)
  })

  it('is remembered for the next diagram', () => {
    wholeOf([]).toggleWholeFlow()

    expect(localStorage.getItem(STORAGE_KEYS.readingWholeFlow)).toBe('1')
    expect(wholeOf([]).whole.value).toBe(true)
  })

  it('is not offered under reduced motion, and nothing is drawn in its place, whatever was remembered', () => {
    localStorage.setItem(STORAGE_KEYS.readingWholeFlow, '1')
    prefersReducedMotion(true)
    const reading = wholeOf([])

    expect(reading.wholeFlowOffered.value).toBe(false)
    expect(reading.whole.value).toBe(false)
    expect(reading.flow.value).toBeNull()
    reading.focus.value = ['A']
    expect(reading.flow.value).toBeNull()
  })

  it('is not shown where the surface does not offer it, whatever was remembered', () => {
    localStorage.setItem(STORAGE_KEYS.readingWholeFlow, '1')

    expect(wholeOf([], false).flow.value).toBeNull()
    expect(readingOf([]).flow.value).toBeNull()
  })
})
