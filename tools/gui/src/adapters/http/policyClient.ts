import {
  PolicyActivationSchema, PolicyActivationTextSchema, PolicyPreviewSchema, PolicySetSchema,
} from '../../domain/schemas/accessAdministration'
import type {
  PolicyActivation, PolicyActivationText, PolicyPreview, PolicySet,
} from '../../domain/schemas/accessAdministration'
import { encodeIdentitySegment } from '../../domain/identitySegments'
import { decoded, everyItem, request } from './accessClient'
import { buildUrl } from './httpTransport'

/**
 * The deployment's policy text over HTTP: what is in force, what a new text would change, activating
 * it, and the activations before it. System administrators only.
 *
 * Activation names the digest of the preview it follows; the server refuses it (409) when what the
 * text would change has moved since, so nothing is activated that was not previewed.
 */

const policies = (path = ''): string => buildUrl(`/access/policy-set${path}`, undefined, true)

export const readPolicySet = async (): Promise<PolicySet> =>
  decoded(await request(policies(), 'GET'), PolicySetSchema)

export const previewPolicySet = async (text: string): Promise<PolicyPreview> =>
  decoded(await request(policies('/preview'), 'POST', { policies: text }), PolicyPreviewSchema)

export const activatePolicySet = async (text: string, previewDigest: string): Promise<PolicySet> =>
  decoded(await request(policies(), 'PUT', { policies: text, expected_digest: previewDigest }), PolicySetSchema)

export const listPolicyActivations = (): Promise<readonly PolicyActivation[]> =>
  everyItem(policies('/activations'), PolicyActivationSchema)

export const readPolicyActivation = async (id: string): Promise<PolicyActivationText> =>
  decoded(await request(policies(`/activations/${encodeIdentitySegment(id)}`), 'GET'), PolicyActivationTextSchema)
