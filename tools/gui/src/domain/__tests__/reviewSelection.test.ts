import { describe, expect, it } from 'vitest'
import type { ReviewedChange } from '../schemas/reviews'
import {
  EMPTY_SELECTION, choicesOf, choose, closureOf, includedBecause, keyOf, remainderOf, selectAll, selectAllState,
  unchoose,
} from '../reviewSelection'

const change = (
  artifact_id: string, kind: ReviewedChange['kind'], over: Partial<ReviewedChange> = {},
): ReviewedChange => ({
  kind, artifact_id, name: artifact_id, status: 'added', standing: 'open', digest: `d-${artifact_id}`, fields: [],
  needs: [], needed_by: [], moves_with: [], blocked_by: null, ...over,
})

const gateway = change('Payment Gateway', 'entity')
const relation = change('Gateway → Ledger', 'relation', { needs: [{ kind: 'entity', artifact_id: 'Payment Gateway' }] })
const flow = change('Card flow', 'diagram', { needs: [{ kind: 'relation', artifact_id: 'Gateway → Ledger' }] })
const ledger = change('Ledger', 'entity', { standing: 'moved_upstream' })
const blocked = change('Refund flow', 'diagram', { blocked_by: 'needs Ledger, which cannot be accepted' })
const changes = [gateway, relation, flow, ledger, blocked]

describe('selecting changes of a review', () => {
  it('includes what a chosen change needs, and says why', () => {
    const selection = choose(changes, EMPTY_SELECTION, relation)

    expect([...selection.chosen]).toEqual([keyOf(relation)])
    expect([...selection.included]).toEqual([keyOf(gateway)])
    expect(includedBecause(changes, selection, gateway)).toEqual(['Gateway → Ledger'])
  })

  it('does not include what points at a chosen change', () => {
    expect(choose(changes, EMPTY_SELECTION, gateway).included.size).toBe(0)
  })

  it('clears what needs an unchosen change, and names it', () => {
    const selected = choose(changes, choose(changes, EMPTY_SELECTION, flow), gateway)

    const { selection, alsoCleared } = unchoose(changes, selected, gateway)

    expect(selection.chosen.size + selection.included.size).toBe(0)
    expect(alsoCleared.map((one) => one.name).sort()).toEqual(['Card flow', 'Gateway → Ledger'])
  })

  it('refuses to choose a change that cannot be accepted', () => {
    expect(choose(changes, EMPTY_SELECTION, ledger)).toBe(EMPTY_SELECTION)
    expect(choose(changes, EMPTY_SELECTION, blocked)).toBe(EMPTY_SELECTION)
  })

  it('selects every change that can be accepted, and reads the header box', () => {
    const all = selectAll(changes)

    expect(new Set([...all.chosen, ...all.included])).toEqual(new Set([gateway, relation, flow].map(keyOf)))
    expect(selectAllState(changes, all)).toBe('checked')
    expect(selectAllState(changes, choose(changes, EMPTY_SELECTION, gateway))).toBe('mixed')
    expect(selectAllState(changes, EMPTY_SELECTION)).toBe('clear')
  })

  it('names what an accept and a rejection send, with the digests read', () => {
    expect(choicesOf(changes, closureOf(changes, [keyOf(flow)])).map((one) => one.digest).sort())
      .toEqual(['d-Card flow', 'd-Gateway → Ledger', 'd-Payment Gateway'])
    expect(remainderOf(changes).map((one) => one.artifact_id)).toContain('Ledger')
  })
})
