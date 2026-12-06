import {
  AssuranceArchRefRegisteredSchema, AssuranceVerificationReferencesSchema,
  type AssuranceArchRefRegistered, type AssuranceArchitectureReferences,
} from '../../domain/schemas/assurance-arch-refs'
import { decoded, request } from './accessClient'
import { buildUrl } from './httpTransport'

/**
 * References from assurance nodes into the architecture model, over HTTP. A refusal — the store locked,
 * the node not the caller's to write — is thrown as `AccessRefused` with the server's own message.
 */

export interface ArchRefRegistration {
  readonly assurance_node_id: string
  readonly arch_artifact_id: string
  readonly ref_type: string
}

/** Register a reference; the answer is the reference as stored. */
export const registerArchRef = async (reference: ArchRefRegistration): Promise<AssuranceArchRefRegistered> =>
  decoded(await request(buildUrl('/assurance/arch-refs'), 'POST', reference), AssuranceArchRefRegisteredSchema)

/**
 * The references of the nodes the reader may see that dangle or name a proxy, from the verification. Every
 * page carries the whole report, so one finding is asked for. Null when no architecture model is loaded.
 */
export const readArchitectureReferences = async (): Promise<AssuranceArchitectureReferences | null> => {
  const page = await decoded(
    await request(buildUrl('/assurance/verify', { limit: 1 }), 'GET'), AssuranceVerificationReferencesSchema,
  )
  return page.architecture_references
}
