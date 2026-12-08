import { describe, expect, it } from 'vitest'
import { decisionSentence, operationWords, resourceWords } from './decisionWords'

const decision = (over: Record<string, unknown>) => ({
  entry_id: '1', at: 0, principal_id: 'usr_1', principal_login: 'ada@example.org', token_id: null, token_name: null,
  operation_id: 'entities_update_entity', action: 'write', resource: 'Repository::"ENG"', outcome: 'allow' as const,
  reason: null, determining: [], ...over,
})

describe('a decision in words', () => {
  it('names who, the verdict, the operation and the place', () => {
    expect(decisionSentence(decision({}))).toBe('ada@example.org was allowed: Edit an entity (partial update), on ENG.')
    expect(decisionSentence(decision({ outcome: 'deny', token_name: 'laptop', principal_login: null })))
      .toBe('A removed account with the token laptop was refused: Edit an entity (partial update), on ENG.')
  })

  it('says what an activation changed', () => {
    expect(decisionSentence(decision({
      operation_id: 'access_replace_policy_set', resource: 'Deployment::"deployment"',
      determining: ['mask-diff:abc', 'gained:3', 'lost:1'],
    }))).toMatch(/^ada@example\.org was allowed: .+, in every engagement \(3 gained, 1 lost\)\.$/)
    expect(resourceWords('Deployment::"deployment"')).toBe('every engagement')
  })

  it('reads a resource it does not know as it is, and an operation without a summary as its id in words', () => {
    expect(resourceWords('something odd')).toBe('something odd')
    expect(operationWords('mcp_tool_without_route')).toBe('tool without route')
  })
})
