import { describe, expect, it } from 'vitest'
import { LARGEST_PAGE, walkPagesBy } from '../../../adapters/http/pageWalk'
import type { FmeaEvidenceRow } from '../../../domain/schemas/assurance-fmea'
import {
  evidencePages,
  factorRequestBody,
  initialDraft,
  instanceLines,
  isSubmittable,
  recorderErrorMessage,
} from '../FmeaOccurrenceRecorder.helpers'
import { OCCURRENCE_SCALE_SAMPLE } from './fmeaCellFixtures'

const ROWS: FmeaEvidenceRow[] = [
  { kind: 'dependents', statement: '37 typed dependent(s) rely on APP@hub, weighted 112', count: 37, digest: 'd-1' },
  { kind: 'common-cause', statement: 'APP@hub shares a cause with its stand-ins in 212 case(s)', count: 212, digest: 'c-1' },
]

describe('initialDraft', () => {
  it('leaves the value, the rationale and every tick empty', () => {
    expect(initialDraft()).toEqual({ value: '', justification: '', ticked: [] })
  })

  it('offers no member of the scale as a starting value', () => {
    expect(OCCURRENCE_SCALE_SAMPLE).not.toContain(initialDraft().value)
  })

  it('asks nobody who they are: the server records who made the judgement', () => {
    expect(Object.keys(initialDraft())).toEqual(['value', 'justification', 'ticked'])
  })
})

describe('instanceLines', () => {
  it('splits the instances into lines without their markers', () => {
    expect(instanceLines('- one thing\n- another thing')).toEqual(['one thing', 'another thing'])
  })

  it('is empty when the model knew nothing', () => {
    expect(instanceLines('')).toEqual([])
  })
})

describe('isSubmittable', () => {
  const complete = { value: 'occasional', justification: 'because of the above', ticked: [] }

  it('accepts a judgement with a value and a rationale, resting on no ticked fact', () => {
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
  it('cites each ticked row with the digest it was read with, and no other', () => {
    const body = factorRequestBody(ROWS, { value: 'occasional', justification: 'stated', ticked: ['dependents'] })

    // No `node_id`: the failure mode is the address the judgement is posted to.
    expect(body).toEqual({
      factor: 'occurrence', value: 'occasional', justification: 'stated', cited_facts: { dependents: 'd-1' },
    })
  })

  it('cites nothing where nothing was ticked, and sends no digest', () => {
    const body = factorRequestBody(ROWS, { value: 'rare', justification: 'operating experience', ticked: [] })

    expect(body.cited_facts).toEqual({})
    expect(body).not.toHaveProperty('basis_digest')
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

describe('evidencePages', () => {
  const factorAnswer = (fact_lines: string, next_cursor: string | null) => ({
    failure_mode_id: 'FMD@1',
    occurrence_evidence: {
      key: 'APP@hub|', element_id: 'APP@hub', concern_class: '', fact_lines, rows: ROWS, total: 5, next_cursor,
    },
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

  it("reads a hub's instances by following the cursor of its evidence, and its rows on the way", async () => {
    const { asked, fetchPage } = served({
      '': factorAnswer('- one\n- two', 'a'),
      a: factorAnswer('- three\n- four', 'b'),
      b: factorAnswer('- five', null),
    })
    let rows: readonly FmeaEvidenceRow[] = []

    const walked = await walkPagesBy(
      '/api/assurance/nodes/FMD%401/factors', evidencePages((stated) => { rows = stated }), fetchPage,
    )

    expect(walked.ok && walked.items).toEqual(['one', 'two', 'three', 'four', 'five'])
    expect(rows).toEqual(ROWS)
    expect(asked).toEqual([
      `/api/assurance/nodes/FMD%401/factors?limit=${LARGEST_PAGE}`,
      `/api/assurance/nodes/FMD%401/factors?limit=${LARGEST_PAGE}&cursor=a`,
      `/api/assurance/nodes/FMD%401/factors?limit=${LARGEST_PAGE}&cursor=b`,
    ])
  })

  it('reads nothing, in one request, where the failure mode has no element', async () => {
    const { asked, fetchPage } = served({ '': { failure_mode_id: 'FMD@1', occurrence_evidence: null } })

    const walked = await walkPagesBy('/api/assurance/nodes/FMD%401/factors', evidencePages(() => {}), fetchPage)

    expect(walked.ok && walked.items).toEqual([])
    expect(asked).toHaveLength(1)
  })
})
