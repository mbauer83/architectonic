import { Schema } from 'effect'
import {
  AccessExplanationSchema,
  AccessStateSchema,
  ClientConfigurationSchema,
  ClientGrantSchema,
  MintedTokenSchema,
  OAuthAnswerSchema,
  OAuthAuthorizationSchema,
  PasswordLinkSchema,
  PasswordResetRequestedSchema,
  SessionSchema,
  TokenSchema,
} from '../../domain/schemas/access'
import type {
  AccessExplanation, AccessState, ClientGrant, ClientSnippet, MintedToken, OAuthAuthorization, PasswordLink,
  PasswordResetDelivery, Session, Token,
} from '../../domain/schemas/access'
import { ErrorEnvelopeSchema, type ErrorBody } from '../../domain/schemas/errors'
import { encodeIdentitySegment } from '../../domain/identitySegments'
import { buildUrl, fetchWithTimeout } from './httpTransport'
import { walkEveryPage } from './pageWalk'

/**
 * The access surface over HTTP: the session, the caller's state and the caller's tokens.
 *
 * A refusal is thrown as `AccessRefused` with the server's own message and code, so a page can show the
 * message and branch on the code. A login failure carries one message whatever the cause.
 */

export class AccessRefused extends Error {
  constructor(
    readonly status: number, readonly code: string, message: string, readonly field: string | null,
    /** The refusal as the server answered it, for a page that reads its details (`domain/schemas/errors`). */
    readonly body: ErrorBody | null = null,
  ) {
    super(message)
  }
}

/** What a page says when a request of the access surface fails: the server's words, or that it could not be reached. */
export const refusalMessage = (error: unknown): string =>
  error instanceof AccessRefused ? error.message : 'The server could not be reached.'

export interface TokenRequest {
  readonly name: string
  /** The engagements it reaches; null reaches every engagement its owner reaches. */
  readonly engagements: readonly string[] | null
  /** The spaces it is narrowed to; empty reaches every space of its engagements. */
  readonly spaces: readonly string[]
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
  return new AccessRefused(response.status, code, message, field, decoded.value.detail)
}

/** A request to `address`, made by `buildUrl`; a refusal is thrown as `AccessRefused`. */
export const request = async (
  address: string, method: string, body?: unknown, headers: Readonly<Record<string, string>> = {},
): Promise<Response> => {
  const response = await fetchWithTimeout(address, {
    method,
    headers: body === undefined ? headers : { 'Content-Type': 'application/json', ...headers },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!response.ok) throw await refusal(response)
  return response
}

/** `path` is below the API prefix, which `buildUrl` owns. */
const send = (
  path: string, method: string, body?: unknown, headers: Readonly<Record<string, string>> = {},
): Promise<Response> => request(buildUrl(path), method, body, headers)

export const decoded = async <A, I>(response: Response, schema: Schema.Schema<A, I>): Promise<A> =>
  Schema.decodeUnknownPromise(schema)(await response.json())

/**
 * Every item of the paged collection at `address`, decoded as `item`. A page the server refuses stops
 * the walk and is thrown as the server's refusal, so a list that cannot be read never reads as empty.
 */
export const everyItem = async <A, I>(address: string, item: Schema.Schema<A, I>): Promise<readonly A[]> => {
  const walked = await walkEveryPage<unknown>(address, async (page) => {
    const response = await fetchWithTimeout(page)
    if (!response.ok) throw await refusal(response)
    return response
  })
  if (!walked.ok) throw new AccessRefused(walked.status, 'internal_error', 'The list could not be read.', null)
  return Schema.decodeUnknownPromise(Schema.Array(item))(walked.items)
}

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

/** Every token of the caller. */
export const listTokens = (): Promise<readonly Token[]> => everyItem(buildUrl('/access/tokens'), TokenSchema)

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

/** Change the caller's own name; the answer is the access state as it now reads. */
export const renameSelf = async (displayName: string | null): Promise<AccessState> =>
  decoded(await send('/access/me', 'PATCH', { display_name: displayName }), AccessStateSchema)

export const listSessions = (): Promise<readonly Session[]> => everyItem(buildUrl('/access/sessions'), SessionSchema)

export const endSession = async (id: string): Promise<void> => {
  await send(`/access/sessions/${encodeIdentitySegment(id)}`, 'DELETE')
}

/** End every session of the caller but this one. Tokens keep working. */
export const endOtherSessions = async (): Promise<void> => {
  await send('/access/sessions', 'DELETE')
}

export const listClientGrants = (): Promise<readonly ClientGrant[]> =>
  everyItem(buildUrl('/access/oauth/grants'), ClientGrantSchema)

/** Disconnect an app: what the caller allowed it ends now. */
export const endClientGrant = async (id: string): Promise<void> => {
  await send(`/access/oauth/grants/${encodeIdentitySegment(id)}`, 'DELETE')
}

/** Where `explainAccess` asks about: a kind of artifact in a space or in the engagement as a whole. */
export interface AccessQuestion {
  readonly kind?: string
  readonly space?: string | null
  readonly action?: 'read' | 'write'
  /** Another account, by id; the caller when omitted. */
  readonly subject?: string
}

/** What an account may do at a place here, the roles and policies that decided it, and who administers it. */
export const explainAccess = async (question: AccessQuestion): Promise<AccessExplanation> =>
  decoded(await request(buildUrl('/access/explanation', {
    kind: question.kind, space: question.space ?? undefined, action: question.action, subject: question.subject,
  }), 'GET'), AccessExplanationSchema)
