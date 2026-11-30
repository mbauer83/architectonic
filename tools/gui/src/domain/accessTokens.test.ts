import { describe, expect, it } from 'vitest'
import { activeTokenCount, ENDED_TOKEN_SHOWN_SECONDS, stillListed, tokenReach, tokenState } from './accessTokens'

const NOW = 1_000_000_000
const token = (expires_at: number, revoked_at: number | null = null, write = false) => ({
  expires_at, revoked_at, scope: { engagements: [], write, assurance: false, destructive: false },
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
})
