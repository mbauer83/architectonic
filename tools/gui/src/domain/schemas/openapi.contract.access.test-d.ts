import { describe, expectTypeOf, it } from 'vitest'
import type { Immutable, SchemaType } from './contractOracle'
import type { components } from './openapi.generated'
import type {
  AccessExplanationSchema,
  AccountNameSchema,
  ClientGrantListSchema,
  SessionListSchema,
  AccessStateSchema,
  ClientConfigurationSchema,
  MintedTokenSchema,
  OAuthAnswerSchema,
  OAuthAuthorizationSchema,
  PasswordLinkSchema,
  PasswordResetRequestedSchema,
  TokenListSchema,
} from './access'

/**
 * Type-level contract assertions for the access surface.
 *
 * The login page decides what to warn about from `mode` and `transport`, and the token page shows a
 * credential exactly once: a field read under another name would hide the warning or lose the token.
 */

describe('the access surface', () => {
  it('decodes the access state, with its principal and notices', () => {
    expectTypeOf<SchemaType<typeof AccessStateSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['AccessStateResponse']>
    >()
  })

  it("decodes the caller's tokens, with scope and addresses", () => {
    expectTypeOf<SchemaType<typeof TokenListSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['TokenListResponse']>
    >()
  })

  it('decodes a new token with its text', () => {
    expectTypeOf<SchemaType<typeof MintedTokenSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['MintedTokenResponse']>
    >()
  })

  it('decodes the client configuration', () => {
    expectTypeOf<SchemaType<typeof ClientConfigurationSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['ClientConfigurationResponse']>
    >()
  })

  it("decodes an MCP client's request as the consent view shows it", () => {
    expectTypeOf<SchemaType<typeof OAuthAuthorizationSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['OAuthAuthorizationResponse']>
    >()
  })

  it('decodes whose password a link sets', () => {
    expectTypeOf<SchemaType<typeof PasswordLinkSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['PasswordLinkResponse']>
    >()
  })

  it('decodes how a requested reset is delivered', () => {
    expectTypeOf<SchemaType<typeof PasswordResetRequestedSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['PasswordResetRequestedResponse']>
    >()
  })

  it('decodes where the browser goes with the answer', () => {
    expectTypeOf<SchemaType<typeof OAuthAnswerSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['OAuthAnswerResponse']>
    >()
  })

  it("decodes the caller's sessions, this one marked", () => {
    expectTypeOf<SchemaType<typeof SessionListSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['SessionListResponse']>
    >()
  })

  it("decodes the caller's connected apps", () => {
    expectTypeOf<SchemaType<typeof ClientGrantListSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['ClientGrantListResponse']>
    >()
  })

  it('decodes an account as an administrator names it', () => {
    expectTypeOf<SchemaType<typeof AccountNameSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['AccountNameResponse']>
    >()
  })

  it('decodes why an account may or may not act at a place', () => {
    expectTypeOf<SchemaType<typeof AccessExplanationSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['AccessExplanationResponse']>
    >()
  })
})
