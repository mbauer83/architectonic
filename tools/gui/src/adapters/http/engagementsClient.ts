import {
  EngagementCheckSchema, EngagementDetachPreviewSchema, EngagementSchema, UpgradeDecisionSchema, UpgradeReviewSchema,
} from '../../domain/schemas/engagements'
import type {
  Engagement, EngagementCheck, EngagementDetachPreview, UpgradeDecisionMade, UpgradeReview,
} from '../../domain/schemas/engagements'
import type { components } from '../../domain/schemas/openapi.generated'
import { encodeIdentitySegment } from '../../domain/identitySegments'
import { decoded, everyItem, request } from './accessClient'
import { buildUrl } from './httpTransport'

/**
 * The deployment's engagements over HTTP (`/admin/api/engagements`): list them; look at a repository and
 * then attach exactly what was looked at; review and accept or reject an upgrade; detach one after a
 * preview and its name typed. System administrators only.
 */

/** An engagement offered for attaching: a name, and a git repository or a folder under the engagements directory. */
export type EngagementOffer = Omit<components['schemas']['EngagementOffer'], 'expected_digest'>

const engagements = (path = '', query?: Parameters<typeof buildUrl>[1]): string =>
  buildUrl(`/engagements${path}`, query, true)
const named = (name: string, rest = ''): string => `/${encodeIdentitySegment(name)}${rest}`

export const listEngagements = (): Promise<readonly Engagement[]> => everyItem(engagements(), EngagementSchema)

/** Look at the repository and say what was found; attach nothing. */
export const checkEngagement = async (offer: EngagementOffer): Promise<EngagementCheck> =>
  decoded(await request(engagements('', { check: true }), 'POST', offer), EngagementCheckSchema)

/** Attach what the check with `digest` looked at; refused (409) when the repository moved since. */
export const attachEngagement = async (offer: EngagementOffer, digest: string): Promise<Engagement> =>
  decoded(await request(engagements(), 'POST', { ...offer, expected_digest: digest }), EngagementSchema)

export const previewDetach = async (name: string): Promise<EngagementDetachPreview> =>
  decoded(await request(engagements(named(name), { preview: true }), 'DELETE'), EngagementDetachPreviewSchema)

/** Detach, naming the engagement again as it was typed. */
export const detachEngagement = async (name: string, typed: string): Promise<void> => {
  await request(engagements(named(name), { confirm: typed }), 'DELETE')
}

export const reviewUpgrade = async (name: string): Promise<UpgradeReview> =>
  decoded(await request(engagements(named(name, '/upgrade')), 'GET'), UpgradeReviewSchema)

/** Accept or reject the reviewed upgrade, by the review's digest. */
export const decideUpgrade = async (
  name: string, decision: 'accept' | 'reject', digest: string,
): Promise<UpgradeDecisionMade> =>
  decoded(
    await request(engagements(named(name, '/upgrade')), 'POST', { decision, expected_digest: digest }),
    UpgradeDecisionSchema,
  )
