import { describe, expect, it } from 'vitest'

import { fileGaps } from './analysisCompleteness'

describe('fileGaps', () => {
  it('files each gap under its own check and leaves the argument pass out', () => {
    const filed = fileGaps(
      { risk_has_owner: { passed: false, gap_count: 2 }, risk_has_treatment: { passed: true, gap_count: 0 } },
      [
        { check: 'risk_has_owner', node_id: 'RSK@1', name: 'One' },
        { check: 'case.loss_has_hazard', node_id: 'LSS@1', name: 'Loss' },
        { check: 'risk_has_owner', node_id: 'RSK@2', name: 'Two' },
      ],
    )

    expect(filed.risk_has_owner.gaps.map((gap) => gap.node_id)).toEqual(['RSK@1', 'RSK@2'])
    expect(filed.risk_has_treatment.gaps).toEqual([])
    expect(Object.keys(filed)).toEqual(['risk_has_owner', 'risk_has_treatment'])
  })
})
