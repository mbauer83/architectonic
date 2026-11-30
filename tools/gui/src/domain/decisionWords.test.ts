import { describe, expect, it } from 'vitest'
import { decisionSentence, resourceWords } from './decisionWords'

const decision = (over: Record<string, unknown>) => ({
  at: 0, principal_id: 'usr_1', principal_login: 'ada@example.org', token_id: null, token_name: null,
  operation_id: 'entities_update_entity', action: 'write', resource: 'Repository::"ENG"', outcome: 'allow' as const,
  reason: null, determining: [], ...over,
})

describe('a decision in words', () => {
  it('names who, the verdict, the operation and the place', () => {
    expect(decisionSentence(decision({}))).toBe('ada@example.org was allowed to update entity on ENG.')
    expect(decisionSentence(decision({ outcome: 'deny', token_name: 'laptop', principal_login: null })))
      .toBe('A removed account with the token laptop was refused update entity on ENG.')
  })

  it('says what an activation changed', () => {
    expect(decisionSentence(decision({
      operation_id: 'access_replace_policy_set', resource: 'Deployment::"deployment"',
      determining: ['mask-diff:abc', 'gained:3', 'lost:1'],
    }))).toBe('ada@example.org was allowed to replace policy set on the deployment (3 gained, 1 lost).')
  })

  it('reads a resource it does not know as it is', () => {
    expect(resourceWords('something odd')).toBe('something odd')
  })
})
