import { Schema } from 'effect'
import {
  AccessStateSchema,
  ClientConfigurationSchema,
  MintedTokenSchema,
  OAuthAnswerSchema,
  OAuthAuthorizationSchema,
  PasswordLinkSchema,
  PasswordResetRequestedSchema,
  TokenListSchema,
} from '../../domain/schemas/access'
import type {
  AccessState, ClientSnippet, MintedToken, OAuthAuthorization, PasswordLink, PasswordResetDelivery, Token,
} from '../../domain/schemas/access'
import { ErrorEnvelopeSchema } from '../../domain/schemas/errors'
import { encodeIdentitySegment } from '../../domain/identitySegments'
import { buildUrl, fetchWithTimeout } from './httpTransport'

/**
 * The access surface over HTTP: the session, the caller's state and the caller's tokens.
 *
 * A refusal is thrown as `AccessRefused` with the server's own message and code, so a page can show the
 * message and branch on the code. A login failure carries one message whatever the cause.
 */

export class AccessRefused extends Error {
  constructor(readonly status: number, readonly code: string, message: string, readonly field: string | null) {
    super(message)
  }
}

export interface TokenRequest {
  readonly name: string
  readonly write: boolean
  readonly assurance: boolean
  readonly destructive: boolean
  readonly lifetime_days: number | null
}

const refusal = async (response: Response): Promise<AccessRefused> => {
  const body: unknown = await response.json().catch(() => null)
  const decoded = Schema.decodeUnknownOption(ErrorEnvelopeSchema)(body)
  if (decoded._tag === 'None') return new AccessRefused(response.status, 'internal_error', response.statusText, null)
  const { code, message, details } = decoded.value.detail
  const field = details && 'field_errors' in details ? (details.field_errors[0]?.field ?? null) : null
  return new AccessRefused(response.status, code, message, field)
}

/** `path` is below the API prefix, which `buildUrl` owns. */
const send = async (
  path: string, method: string, body?: unknown, headers: Readonly<Record<string, string>> = {},
): Promise<Response> => {
  const response = await fetchWithTimeout(buildUrl(path), {
    method,
    headers: body === undefined ? headers : { 'Content-Type': 'application/json', ...headers },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!response.ok) throw await refusal(response)
  return response
}

const decoded = async <A, I>(response: Response, schema: Schema.Schema<A, I>): Promise<A> =>
  Schema.decodeUnknownPromise(schema)(await response.json())

export const readAccessState = async (): Promise<AccessState> =>
  decoded(await send('/access/me', 'GET'), AccessStateSchema)

export const logIn = async (login: string, password: string): Promise<AccessState> =>
  decoded(await send('/access/session', 'POST', { login, password }), AccessStateSchema)

export const logOut = async (): Promise<void> => {
  await send('/access/session', 'DELETE')
}

/** Replace the caller's own password. Every session of the account ends, this one included. */
export const replaceOwnPassword = async (current: string, replacement: string): Promise<void> => {
  await send('/access/password', 'PUT', { current, new: replacement })
}

/**
 * Ask that the account called `login` be sent a link to reset its password. The answer is the same
 * whatever was typed; it says only whether this deployment sends such links at all.
 */
export const requestPasswordReset = async (login: string): Promise<PasswordResetDelivery> =>
  (await decoded(await send('/access/password-resets', 'POST', { login }), PasswordResetRequestedSchema)).delivery

/** The header a password link's secret is named in: a header, so it is in no address anything logs. */
export const PASSWORD_LINK_HEADER = 'X-Password-Link'

/** Whose password the link sets. Refused with 404 for a link that is unknown, used or expired. */
export const readPasswordLink = async (secret: string): Promise<PasswordLink> =>
  decoded(await send('/access/password-link', 'GET', undefined, { [PASSWORD_LINK_HEADER]: secret }), PasswordLinkSchema)

export const setPasswordByLink = async (secret: string, password: string): Promise<void> => {
  await send('/access/password-link', 'PUT', { link: secret, password })
}

/** Every token of the caller: the list is a page, so every page is read, following its cursor. */
export const listTokens = async (): Promise<readonly Token[]> => {
  const tokens: Token[] = []
  let cursor: string | null = null
  do {
    const query: string = cursor === null ? '?limit=200' : `?limit=200&cursor=${encodeURIComponent(cursor)}`
    const page = await decoded(await send(`/access/tokens${query}`, 'GET'), TokenListSchema)
    tokens.push(...page.items)
    cursor = page.next_cursor
  } while (cursor !== null)
  return tokens
}

export const createToken = async (request: TokenRequest): Promise<MintedToken> =>
  decoded(await send('/access/tokens', 'POST', request), MintedTokenSchema)

export const revokeToken = async (id: string): Promise<void> => {
  await send(`/access/tokens/${encodeIdentitySegment(id)}`, 'DELETE')
}

export const markTokenAddressesSeen = async (id: string): Promise<void> => {
  await send(`/access/tokens/${encodeIdentitySegment(id)}/addresses-seen`, 'PUT')
}

export const readClientConfiguration = async (id: string): Promise<readonly ClientSnippet[]> =>
  (await decoded(
    await send(`/access/tokens/${encodeIdentitySegment(id)}/client-configuration`, 'GET'),
    ClientConfigurationSchema,
  )).snippets

const oauthAuthorization = (requestId: string): string =>
  `/access/oauth/authorizations/${encodeIdentitySegment(requestId)}`

export const readOAuthAuthorization = async (requestId: string): Promise<OAuthAuthorization> =>
  decoded(await send(oauthAuthorization(requestId), 'GET'), OAuthAuthorizationSchema)

/** The user's answer to a client's request; resolves to where the browser goes with it. */
export const answerOAuthAuthorization = async (requestId: string, approved: boolean): Promise<string> =>
  (await decoded(await send(oauthAuthorization(requestId), 'PUT', { approved }), OAuthAnswerSchema)).redirect_to
