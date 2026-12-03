import { describe, expect, it } from 'vitest'
import {
  activeTokenCount, ENDED_TOKEN_SHOWN_SECONDS, readableSpaces, stillListed, tokenPlaces, tokenReach, tokenState,
} from './accessTokens'

const NOW = 1_000_000_000
const scope = (engagements: readonly string[] = [], spaces: readonly string[] = [], write = false) => (
  { engagements, spaces, write, assurance: false, destructive: false }
)
const token = (expires_at: number, revoked_at: number | null = null, write = false) => ({
  expires_at, revoked_at, scope: scope([], [], write),
})

describe('a token', () => {
  it('works until it expires or is revoked', () => {
    expect(tokenState(token(NOW + 1), NOW)).toBe('active')
    expect(tokenState(token(NOW), NOW)).toBe('expired')
    expect(tokenState(token(NOW + 1, NOW - 5), NOW)).toBe('revoked')
    expect(activeTokenCount([token(NOW + 1), token(NOW - 1), token(NOW + 1, NOW)], NOW)).toBe(1)
  })

  it('stays listed for fourteen days after it stopped working, and no longer', () => {
    expect(stillListed(token(NOW - ENDED_TOKEN_SHOWN_SECONDS + 1), NOW)).toBe(true)
    expect(stillListed(token(NOW - ENDED_TOKEN_SHOWN_SECONDS), NOW)).toBe(false)
    expect(stillListed(token(NOW + 10 * ENDED_TOKEN_SHOWN_SECONDS, NOW - ENDED_TOKEN_SHOWN_SECONDS), NOW)).toBe(false)
  })

  it('says what it may do in one phrase', () => {
    expect(tokenReach(token(NOW, null, true))).toBe('read and write')
  })

  it('says where it reaches, and the spaces it is narrowed to', () => {
    expect(tokenPlaces({ scope: scope() })).toBe('every engagement')
    expect(tokenPlaces({ scope: scope(['ENG-A']) })).toBe('ENG-A')
    expect(tokenPlaces({ scope: scope(['ENG-A'], ['front']) })).toBe('ENG-A (space front only)')
    expect(tokenPlaces({ scope: scope(['ENG-A'], ['front', 'back']) })).toBe('ENG-A (spaces back, front only)')
  })
})

describe('the spaces a token can be narrowed to', () => {
  const cell = (repository: string, space: string | null, read: boolean) => ({ repository, space, read })

  it('are the spaces of its engagements its holder reads, each once, by name', () => {
    const cells = [
      cell('ENG-A', null, true), cell('ENG-A', 'front', true), cell('ENG-A', 'front', true),
      cell('ENG-A', 'back', true), cell('ENG-A', 'closed', false), cell('ENG-B', 'theirs', true),
      cell('enterprise', null, true),
    ]

    expect(readableSpaces(cells, ['ENG-A'])).toEqual(['back', 'front'])
    expect(readableSpaces(cells, [])).toEqual([])
  })
})
