import { describe, expect, it } from 'vitest'

import { decodeFactorsEvidence, decodeFmeaMatrix } from '../assurance-fmea'

const ROW = { kind: 'dependents', statement: '2 typed dependent(s) rely on APP@one, weighted 8', count: 2, digest: 'd-1' }

describe('decodeFactorsEvidence', () => {
  it('reads the rows, one page of instances and the cursor of the next', () => {
    const body = {
      failure_mode_id: 'FMD@1', occurrence_evidence: {
        key: 'APP@one|', element_id: 'APP@one', concern_class: '', fact_lines: '- one\n- two', rows: [ROW],
        total: 70, next_cursor: 'abc',
      },
    }

    expect(decodeFactorsEvidence(body)).toEqual({ rows: [ROW], lines: '- one\n- two', nextCursor: 'abc' })
  })

  it('reads nothing, and no next page, where the failure mode has no element to know anything about', () => {
    expect(decodeFactorsEvidence({ occurrence_evidence: null })).toEqual({ rows: [], lines: '', nextCursor: null })
  })
})

describe('a matrix page\'s evidence', () => {
  it('decodes the first page of an entry, its total and where it continues', () => {
    const matrix = decodeFmeaMatrix({
      analysis_id: 'FMEA@1', rows: [], total: 0, next_cursor: null, next_actions: {}, occurrence_scale: [],
      evidence: { 'APP@one|': {
        element_id: 'APP@one', concern_class: '', fact_lines: '- one', rows: [ROW], total: 70, next_cursor: 'abc',
      } },
    })

    expect(matrix.evidence['APP@one|']).toMatchObject({ total: 70, next_cursor: 'abc' })
  })
})
