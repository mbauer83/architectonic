import {
  AssuranceVerificationReferencesSchema, type AssuranceArchitectureReferences,
} from '../../domain/schemas/assurance-arch-refs'
import { decoded, request } from './accessClient'
import { buildUrl } from './httpTransport'

/**
 * References from assurance nodes into the architecture model, over HTTP. A refusal — the store locked — is
 * thrown as `AccessRefused` with the server's own message.
 */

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
