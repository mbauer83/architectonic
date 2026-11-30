/**
 * What a personal access token's record means to the person reading it: whether it still works, what
 * it may do, and how long a token that stopped working stays listed.
 */

/** The parts of a token record these rules read; the self list and the deployment's list both carry them. */
export interface TokenStanding {
  readonly expires_at: number
  readonly revoked_at: number | null
  readonly scope: {
    readonly engagements: readonly string[]
    readonly write: boolean
    readonly assurance: boolean
    readonly destructive: boolean
  }
}

/** How long an expired or revoked token stays listed, greyed; after that only the decision log has it. */
export const ENDED_TOKEN_SHOWN_SECONDS = 14 * 24 * 60 * 60

export type TokenState = 'active' | 'expired' | 'revoked'

export const tokenState = (token: TokenStanding, now: number): TokenState => {
  if (token.revoked_at !== null) return 'revoked'
  return token.expires_at <= now ? 'expired' : 'active'
}

/** When the token stopped working, or null while it works. */
const endedAt = (token: TokenStanding, now: number): number | null =>
  token.revoked_at ?? (token.expires_at <= now ? token.expires_at : null)

/** Whether the token is still listed: working, or ended within the last fourteen days. */
export const stillListed = (token: TokenStanding, now: number): boolean => {
  const ended = endedAt(token, now)
  return ended === null || now - ended < ENDED_TOKEN_SHOWN_SECONDS
}

export const activeTokenCount = (tokens: readonly TokenStanding[], now: number): number =>
  tokens.filter((token) => tokenState(token, now) === 'active').length

/** What the token may do, in one phrase: "read and write, assurance". */
export const tokenReach = (token: Pick<TokenStanding, 'scope'>): string =>
  [
    token.scope.write ? 'read and write' : 'read',
    token.scope.assurance ? 'assurance' : null,
    token.scope.destructive ? 'irreversible deletes' : null,
  ].filter((part): part is string => part !== null).join(', ')

/** Where the token reaches: its engagements, or every engagement the owner reaches. */
export const tokenPlaces = (token: Pick<TokenStanding, 'scope'>): string =>
  token.scope.engagements.length === 0 ? 'every engagement' : token.scope.engagements.join(', ')
