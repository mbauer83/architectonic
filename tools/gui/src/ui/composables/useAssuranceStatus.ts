/**
 * The assurance store's status as this reader sees it: whether it is there and open, and whether the
 * reader is cleared to read it. Every signed-in reader may ask (it carries no content), so the GUI can
 * tell an uncleared reader to ask for clearance instead of opening pages that would only be refused.
 */
import { apiUrl } from '../../adapters/http/apiAddress'
import type { AssuranceStatus } from '../components/AssuranceStoreStatus.helpers'

/** The status, or null where it could not be read — no store module, not signed in, or no answer. */
export const readAssuranceStatus = async (): Promise<AssuranceStatus | null> => {
  try {
    const resp = await fetch(apiUrl('/api/assurance/status'))
    return resp.ok ? await resp.json() as AssuranceStatus : null
  } catch {
    return null
  }
}
