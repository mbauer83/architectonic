import { describe, expect, it } from 'vitest'

import { decodeFactorsRationale, decodeFmeaMatrix } from '../assurance-fmea'

describe('decodeFactorsRationale', () => {
  it('reads one page of the drafted rationale and the cursor of the next', () => {
    const body = {
      failure_mode_id: 'FMD@1', occurrence_evidence: {
        key: 'APP@one|', element_id: 'APP@one', concern_class: '', rationale_draft: '- one\n- two',
        total: 70, next_cursor: 'abc',
      },
    }

    expect(decodeFactorsRationale(body)).toEqual({ rationale: '- one\n- two', nextCursor: 'abc' })
  })

  it('reads nothing, and no next page, where the failure mode has no element to know anything about', () => {
    expect(decodeFactorsRationale({ occurrence_evidence: null })).toEqual({ rationale: '', nextCursor: null })
  })
})

describe('a matrix page\'s evidence', () => {
  it('decodes the first page of an entry, its total and where it continues', () => {
    const matrix = decodeFmeaMatrix({
      analysis_id: 'FMEA@1', rows: [], total: 0, next_cursor: null, next_actions: {}, occurrence_scale: [],
      evidence: { 'APP@one|': {
        element_id: 'APP@one', concern_class: '', rationale_draft: '- one', total: 70, next_cursor: 'abc',
      } },
    })

    expect(matrix.evidence['APP@one|']).toMatchObject({ total: 70, next_cursor: 'abc' })
  })
})
