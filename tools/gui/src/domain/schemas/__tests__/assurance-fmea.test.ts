import { describe, expect, it } from 'vitest'

import { decodeFactorsRationale, decodeFmeaMatrix } from '../assurance-fmea'

describe('decodeFactorsRationale', () => {
  it('reads the whole drafted rationale from a failure mode\'s factor answer', () => {
    const body = {
      failure_mode_id: 'FMD@1', occurrence_evidence: {
        key: 'APP@one|', element_id: 'APP@one', concern_class: '', rationale_draft: '- one\n- two',
      },
    }

    expect(decodeFactorsRationale(body)).toBe('- one\n- two')
  })

  it('reads nothing where the failure mode has no element to know anything about', () => {
    expect(decodeFactorsRationale({ occurrence_evidence: null })).toBe('')
  })
})

describe('a matrix page\'s evidence', () => {
  it('decodes the count of each kind of fact a page left out', () => {
    const matrix = decodeFmeaMatrix({
      analysis_id: 'FMEA@1', rows: [], total: 0, next_cursor: null, next_actions: {}, occurrence_scale: [],
      evidence: { 'APP@one|': {
        element_id: 'APP@one', concern_class: '', rationale_draft: '- one',
        capped_kinds: { 'common-cause': { count: 70, shown: 10 } },
      } },
    })

    expect(matrix.evidence['APP@one|'].capped_kinds?.['common-cause']).toEqual({ count: 70, shown: 10 })
  })
})
