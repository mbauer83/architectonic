import { describe, expect, it } from 'vitest'
import { LARGEST_PAGE, walkPagesBy } from '../../../adapters/http/pageWalk'
import {
  citedFacts,
  factorRequestBody,
  initialDraft,
  isSubmittable,
  RATIONALE_PAGES,
  recorderErrorMessage,
} from '../FmeaOccurrenceRecorder.helpers'
import {
  OCCURRENCE_SCALE_SAMPLE,
  RATIONALE_DRAFT_SAMPLE,
  failureModeAwaitingOccurrence,
} from './fmeaCellFixtures'

describe('initialDraft', () => {
  it('seeds the rationale from the cited facts and leaves the value empty', () => {
    const draft = initialDraft(RATIONALE_DRAFT_SAMPLE)

    expect(draft.justification).toContain('nothing can stand in for it')
    expect(draft.value).toBe('')
  })

  it('offers no member of the scale as a starting value', () => {
    const draft = initialDraft(RATIONALE_DRAFT_SAMPLE)

    expect(OCCURRENCE_SCALE_SAMPLE).not.toContain(draft.value)
  })

  it('asks nobody who they are: the server records who made the judgement', () => {
    expect(Object.keys(initialDraft(RATIONALE_DRAFT_SAMPLE))).toEqual(['value', 'justification'])
  })
})

describe('citedFacts', () => {
  it('splits the drafted rationale into the facts it was built from', () => {
    expect(citedFacts('- one thing\n- another thing')).toEqual(['one thing', 'another thing'])
  })

  it('is empty when the model knew nothing to cite', () => {
    expect(citedFacts('')).toEqual([])
  })
})

describe('isSubmittable', () => {
  const complete = { value: 'occasional', justification: 'because of the above' }

  it('accepts a judgement with a value and a rationale', () => {
    expect(isSubmittable(complete)).toBe(true)
  })

  it('refuses a value with no stated reason', () => {
    expect(isSubmittable({ ...complete, justification: '   ' })).toBe(false)
  })

  it('refuses a rationale with no value chosen', () => {
    expect(isSubmittable({ ...complete, value: '' })).toBe(false)
  })
})

describe('factorRequestBody', () => {
  it('files the judgement against the basis digest of the failure mode it was opened from', () => {
    const body = factorRequestBody(failureModeAwaitingOccurrence(), {
      value: 'occasional', justification: 'stated',
    })

    // No `node_id`: the failure mode is the address the judgement is posted to.
    expect(body).toEqual({
      factor: 'occurrence',
      value: 'occasional',
      justification: 'stated',
      basis_digest: 'occ-1',
    })
  })

  it('never sends an empty digest for a failure mode that has one', () => {
    expect(factorRequestBody(failureModeAwaitingOccurrence(), {
      value: 'rare', justification: 'stated',
    }).basis_digest).not.toBe('')
  })
})

describe('recorderErrorMessage', () => {
  it('names a locked store as a state to act on, not a failure', () => {
    expect(recorderErrorMessage(423, null)).toContain('locked')
  })

  it("prefers the backend's own field messages over a restatement", () => {
    const message = recorderErrorMessage(422, {
      errors: [{ message: 'a basis digest is required' }, { message: 'a rationale is required' }],
    })

    expect(message).toBe('a basis digest is required; a rationale is required')
  })

  it('still says something when the response carried no detail', () => {
    expect(recorderErrorMessage(500, null)).toBe('The judgement was not recorded.')
  })
})

describe('RATIONALE_PAGES', () => {
  const factorAnswer = (rationale_draft: string, next_cursor: string | null) => ({
    failure_mode_id: 'FMD@1',
    occurrence_evidence: { key: 'APP@hub|', element_id: 'APP@hub', concern_class: '', rationale_draft, total: 5, next_cursor },
  })

  function served(byCursor: Record<string, unknown>) {
    const asked: string[] = []
    const fetchPage = (input: string): Promise<Response> => {
      asked.push(input)
      const cursor = new URL(input, 'http://x').searchParams.get('cursor') ?? ''
      return Promise.resolve(new Response(JSON.stringify(byCursor[cursor]), { status: 200 }))
    }
    return { asked, fetchPage }
  }

  it('reads a hub\'s whole rationale by following the cursor of its evidence', async () => {
    const { asked, fetchPage } = served({
      '': factorAnswer('- one\n- two', 'a'),
      a: factorAnswer('- three\n- four', 'b'),
      b: factorAnswer('- five', null),
    })

    const walked = await walkPagesBy('/api/assurance/nodes/FMD%401/factors', RATIONALE_PAGES, fetchPage)

    expect(walked.ok && walked.items.join('\n')).toBe('- one\n- two\n- three\n- four\n- five')
    expect(asked).toEqual([
      `/api/assurance/nodes/FMD%401/factors?limit=${LARGEST_PAGE}`,
      `/api/assurance/nodes/FMD%401/factors?limit=${LARGEST_PAGE}&cursor=a`,
      `/api/assurance/nodes/FMD%401/factors?limit=${LARGEST_PAGE}&cursor=b`,
    ])
  })

  it('reads nothing, in one request, where the failure mode has no element', async () => {
    const { asked, fetchPage } = served({ '': { failure_mode_id: 'FMD@1', occurrence_evidence: null } })

    const walked = await walkPagesBy('/api/assurance/nodes/FMD%401/factors', RATIONALE_PAGES, fetchPage)

    expect(walked.ok && walked.items).toEqual([])
    expect(asked).toHaveLength(1)
  })
})
