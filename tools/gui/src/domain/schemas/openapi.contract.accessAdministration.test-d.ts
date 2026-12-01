import { describe, expectTypeOf, it } from 'vitest'
import type { Immutable, SchemaType } from './contractOracle'
import type { components } from './openapi.generated'
import type {
  AccountChangedSchema,
  AccountGrantsSchema,
  AccountListSchema,
  AllTokensSchema,
  AnyClientGrantListSchema,
  AssignmentPageSchema,
  ChangesMadeSchema,
  DecisionPageSchema,
  DeploymentAccessSchema,
  GroupPageSchema,
  GroupSchema,
  IdentityChangePreviewSchema,
  IdentityChangeRecordPageSchema,
  PasswordLinkIssuedSchema,
  PasswordLinkValiditySchema,
  AssuranceTransportSchema,
  PolicyActivationPageSchema,
  PolicyActivationTextSchema,
  PolicyPreviewSchema,
  PolicySetSchema,
  ReadCountPageSchema,
  RolePageSchema,
} from './accessAdministration'
import type {
  EngagementCheckSchema, EngagementDetachPreviewSchema, EngagementPageSchema, SpacePageSchema, UpgradeDecisionSchema,
  UpgradeReviewSchema,
} from './engagements'

/**
 * Type-level contract assertions for the administration surface.
 *
 * A preview is the one thing an administrator reads before widening access: a total or a digest read
 * under another name would show "nothing changes" for a change that widens.
 */

type Schemas = components['schemas']

describe('the administration surface', () => {
  it('decodes the account list and a changed account with its preview', () => {
    expectTypeOf<SchemaType<typeof AccountListSchema>>().toEqualTypeOf<Immutable<Schemas['AccountListResponse']>>()
    expectTypeOf<SchemaType<typeof AccountChangedSchema>>()
      .toEqualTypeOf<Immutable<Schemas['AccountChangedResponse']>>()
  })

  it('decodes what an account reaches anything through', () => {
    expectTypeOf<SchemaType<typeof AccountGrantsSchema>>().toEqualTypeOf<Immutable<Schemas['AccountGrantsResponse']>>()
  })

  it('decodes a batch made or previewed', () => {
    expectTypeOf<SchemaType<typeof ChangesMadeSchema>>().toEqualTypeOf<Immutable<Schemas['ChangesMadeResponse']>>()
    expectTypeOf<SchemaType<typeof IdentityChangePreviewSchema>>()
      .toEqualTypeOf<Immutable<Schemas['IdentityChangePreviewResponse']>>()
  })

  it('decodes a password link as issued', () => {
    expectTypeOf<SchemaType<typeof PasswordLinkIssuedSchema>>()
      .toEqualTypeOf<Immutable<Schemas['PasswordLinkIssuedResponse']>>()
  })

  it('decodes groups, roles and assignments', () => {
    expectTypeOf<SchemaType<typeof GroupSchema>>().toEqualTypeOf<Immutable<Schemas['GroupResponse']>>()
    expectTypeOf<SchemaType<typeof GroupPageSchema>>().toEqualTypeOf<Immutable<Schemas['GroupPageResponse']>>()
    expectTypeOf<SchemaType<typeof RolePageSchema>>().toEqualTypeOf<Immutable<Schemas['RolePageResponse']>>()
    expectTypeOf<SchemaType<typeof AssignmentPageSchema>>()
      .toEqualTypeOf<Immutable<Schemas['AssignmentPageResponse']>>()
  })

  it('decodes the history of administrative changes', () => {
    expectTypeOf<SchemaType<typeof IdentityChangeRecordPageSchema>>()
      .toEqualTypeOf<Immutable<Schemas['IdentityChangeRecordPageResponse']>>()
  })

  it("decodes the deployment's settings, every token and the policy set", () => {
    expectTypeOf<SchemaType<typeof DeploymentAccessSchema>>()
      .toEqualTypeOf<Immutable<Schemas['DeploymentAccessResponse']>>()
    expectTypeOf<SchemaType<typeof AllTokensSchema>>().toEqualTypeOf<Immutable<Schemas['AllTokensResponse']>>()
    expectTypeOf<SchemaType<typeof PolicySetSchema>>().toEqualTypeOf<Immutable<Schemas['PolicySetResponse']>>()
  })

  it('decodes a policy preview, the activations and one activation with its text', () => {
    expectTypeOf<SchemaType<typeof PolicyPreviewSchema>>().toEqualTypeOf<Immutable<Schemas['PolicyPreviewResponse']>>()
    expectTypeOf<SchemaType<typeof PolicyActivationPageSchema>>()
      .toEqualTypeOf<Immutable<Schemas['PolicyActivationPageResponse']>>()
    expectTypeOf<SchemaType<typeof PolicyActivationTextSchema>>()
      .toEqualTypeOf<Immutable<Schemas['PolicyActivationTextResponse']>>()
  })

  it('decodes the decision log and the read counts', () => {
    expectTypeOf<SchemaType<typeof DecisionPageSchema>>().toEqualTypeOf<Immutable<Schemas['DecisionPageResponse']>>()
    expectTypeOf<SchemaType<typeof ReadCountPageSchema>>().toEqualTypeOf<Immutable<Schemas['ReadCountPageResponse']>>()
  })

  it("decodes every account's connected apps", () => {
    expectTypeOf<SchemaType<typeof AnyClientGrantListSchema>>()
      .toEqualTypeOf<Immutable<Schemas['AnyClientGrantListResponse']>>()
  })

  it('decodes how long password links stay usable', () => {
    expectTypeOf<SchemaType<typeof PasswordLinkValiditySchema>>()
      .toEqualTypeOf<Immutable<Schemas['PasswordLinkValidityResponse']>>()
  })

  it('decodes how far the assurance store is read over plain HTTP', () => {
    expectTypeOf<SchemaType<typeof AssuranceTransportSchema>>()
      .toEqualTypeOf<Immutable<Schemas['AssuranceTransportResponse']>>()
  })

  it('decodes the engagements, a check, a detach preview, an upgrade review and its decision', () => {
    expectTypeOf<SchemaType<typeof EngagementPageSchema>>()
      .toEqualTypeOf<Immutable<Schemas['EngagementPageResponse']>>()
    expectTypeOf<SchemaType<typeof EngagementCheckSchema>>()
      .toEqualTypeOf<Immutable<Schemas['EngagementCheckResponse']>>()
    expectTypeOf<SchemaType<typeof EngagementDetachPreviewSchema>>()
      .toEqualTypeOf<Immutable<Schemas['EngagementDetachPreviewResponse']>>()
    expectTypeOf<SchemaType<typeof UpgradeReviewSchema>>().toEqualTypeOf<Immutable<Schemas['UpgradeReviewResponse']>>()
    expectTypeOf<SchemaType<typeof UpgradeDecisionSchema>>()
      .toEqualTypeOf<Immutable<Schemas['UpgradeDecisionResponse']>>()
  })

  it('decodes the spaces and what each holds', () => {
    expectTypeOf<SchemaType<typeof SpacePageSchema>>().toEqualTypeOf<Immutable<Schemas['SpacePageResponse']>>()
  })
})
