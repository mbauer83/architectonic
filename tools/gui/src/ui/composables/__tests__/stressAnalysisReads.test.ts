/**
 * Reads of a stress analysis that overlap: a reload (on mount, after a record, a rebase or an apply) and the read a
 * write asks for. The regression: each read showed what it fetched when it answered, so an earlier, slower read that
 * answered last brought back the tables a later one had replaced — a row just written was gone until the next read.
 * The read asked for last is the one shown, its failure included.
 */
import { describe, expect, it } from 'vitest'
import { Effect } from 'effect'
import type { ModelService } from '../../../application/ModelService'
import { NetworkError } from '../../../domain'
import { useStressAnalysis } from '../useStressAnalysis'

/** One read of the analysis's tables, answered when the test chooses. */
interface HeldRead { readonly answer: (rows: readonly string[]) => void; readonly refuse: (message: string) => void }

const tablesOf = (rows: readonly string[]) => ({
  tables: [{
    name: 'stressors', section: 'Stressors', found: true, missing_columns: [], undeclared_columns: [],
    rows: rows.map((stressor, index) => ({ row_id: `S${index + 1}`, values: { stressor } })),
  }],
})

const fakeService = () => {
  const held: HeldRead[] = []
  let documents = 0
  const svc = {
    getDocument: () => Effect.sync(() => { documents += 1; return { artifact_id: `DOC@1.a#${documents}`, extra: {} } }),
    readDocumentTables: () => Effect.async<ReturnType<typeof tablesOf>, NetworkError>((resume) => {
      held.push({
        answer: (rows) => resume(Effect.succeed(tablesOf(rows))),
        refuse: (message) => resume(Effect.fail(new NetworkError({ status: 503, message }))),
      })
    }),
    readAnalysisIncidence: () => Effect.succeed(null),
    readAnalysisProgress: () => Effect.succeed(null),
    readTestSet: () => Effect.succeed(null),
    compareCandidate: () => Effect.succeed(null),
    editDocumentTable: () => Effect.succeed({ added_row_ids: ['S2'] }),
  }
  return { svc: svc as unknown as ModelService, held }
}

/** Let every promise the composable is waiting on settle. */
const settle = async () => {
  for (let turn = 0; turn < 10; turn++) await new Promise((resolve) => setTimeout(resolve, 0))
}

const stressorsShown = (analysis: ReturnType<typeof useStressAnalysis>) =>
  analysis.stressors.value.map((row) => row.values.stressor)

describe('overlapping reads of a stress analysis', () => {
  it('a reload answering after the read a write asked for does not bring back the tables before the write', async () => {
    const { svc, held } = fakeService()
    const analysis = useStressAnalysis(svc, () => 'DOC@1.a')

    const reloading = analysis.reload()
    await settle()
    const written = analysis.edit('stressors', [{ op: 'add', cells: { stressor: 'two' } }])
    await settle()
    expect(held).toHaveLength(2)

    held[1].answer(['one', 'two'])
    await written
    expect(stressorsShown(analysis)).toEqual(['one', 'two'])

    held[0].answer(['one'])
    await reloading
    await settle()
    expect(stressorsShown(analysis)).toEqual(['one', 'two'])
    // The document shown is the one read with the tables shown, not the earlier read's.
    expect(analysis.document.value?.artifact_id).toBe('DOC@1.a#2')
  })

  it('a failure of a superseded read is not said over the read that answered after it', async () => {
    const { svc, held } = fakeService()
    const analysis = useStressAnalysis(svc, () => 'DOC@1.a')

    const first = analysis.reload()
    await settle()
    const second = analysis.reload()
    await settle()

    held[1].answer(['one'])
    await second
    held[0].refuse('the earlier read failed')
    await first

    expect(analysis.error.value).toBeNull()
    expect(stressorsShown(analysis)).toEqual(['one'])
  })

  it('a failure of the latest read is said', async () => {
    const { svc, held } = fakeService()
    const analysis = useStressAnalysis(svc, () => 'DOC@1.a')

    const first = analysis.reload()
    await settle()
    const second = analysis.reload()
    await settle()

    held[0].answer(['one'])
    await first
    held[1].refuse('the latest read failed')
    await second

    expect(analysis.error.value).toContain('the latest read failed')
  })

  it('stays loading until the reload asked for last has answered', async () => {
    const { svc, held } = fakeService()
    const analysis = useStressAnalysis(svc, () => 'DOC@1.a')

    const first = analysis.reload()
    await settle()
    const second = analysis.reload()
    await settle()

    held[0].answer(['old'])
    await first
    expect(analysis.loading.value).toBe(true)
    expect(analysis.stressors.value).toEqual([])

    held[1].answer(['new'])
    await second
    expect(analysis.loading.value).toBe(false)
    expect(stressorsShown(analysis)).toEqual(['new'])
  })
})
