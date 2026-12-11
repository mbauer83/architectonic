// @vitest-environment jsdom
import { Effect } from 'effect'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { stressAnalysisMethods } from './HttpStressAnalysisRepository'

const standings = {
  document: 'STA@1.a', naive_candidate: 'CAND@1.n', design_stressors: 4, unwritten_perspectives: [],
  architectures: [{
    architecture: 'naive', integrated: false, usable: 3, judged: 3, survives: 1, degrades: 0, fails: 2,
    naive_survives: 1,
  }],
  stage: { naive_judged: true, adapted: false, integrated: false, integration_judged: false },
}
const stressor = (id: string) => ({
  id, stressor: `Stressor ${id}`, usable: true,
  verdicts: [{ id: `V-${id}`, architecture: 'naive', verdict: 'fails', usable: true, reasoning: 'walked' }],
})

/**
 * The test set is served a page of stressors at a time, and the workspace holds apart every stressor of
 * it: a first page taken for the whole would let the rest back into the design tabs.
 */
describe('reading a test set', () => {
  afterEach(() => { vi.unstubAllGlobals() })

  it('walks every page and answers the stressors of all of them beside the standings', async () => {
    const pages: Record<string, unknown> = {
      '': { ...standings, items: [stressor('S1'), stressor('S2')], next_cursor: 'after-2', total: 3 },
      'after-2': { ...standings, items: [stressor('S3')], next_cursor: null, total: 3 },
    }
    const asked: string[] = []
    vi.stubGlobal('fetch', (input: string) => {
      asked.push(input)
      const cursor = new URL(input, 'http://x').searchParams.get('cursor') ?? ''
      return Promise.resolve(new Response(JSON.stringify(pages[cursor]), { status: 200 }))
    })

    const read = await Effect.runPromise(stressAnalysisMethods().readTestSet('STA@1.a'))

    expect(read.items.map((one) => one.id)).toEqual(['S1', 'S2', 'S3'])
    expect(read.items[2].verdicts[0].verdict).toBe('fails')
    expect(read.architectures[0].survives).toBe(1)
    expect(asked).toHaveLength(2)
    expect(decodeURIComponent(new URL(asked[0], 'http://x').pathname)).toContain('/stress-analyses/STA@1.a/test-set')
  })
})
