import { computed, inject, ref, type ComputedRef } from 'vue'
import { reviewCapabilityKey, type ReviewCapability } from '../keys'
import type { MissingReviewCapability } from '../../domain/schemas/server'
import { useAccess } from './useAccess'

/** The deployment role that alone reviews what engagements propose to the enterprise repository. */
export const ENTERPRISE_MAINTAINER = 'enterprise-maintainer'

/**
 * Whether the person holds the enterprise maintainer role, given or through a group — or is the one user of an
 * installation without accounts, who holds every role. Authorization only: whether this deployment can carry a
 * review out is `useReviewStanding`'s. The server decides every request again.
 */
export const useHoldsReviewRole = (): ComputedRef<boolean> => {
  const { state } = useAccess()
  return computed(() => {
    const access = state.value
    if (access === null) return false
    if (access.mode === 'none') return true
    const grants = [...(access.grants?.direct ?? []), ...(access.grants?.through_groups ?? [])]
    return grants.some((grant) => grant.role === ENTERPRISE_MAINTAINER)
  })
}

/** Where the person stands toward the Reviews page: not offered, offered, or held back by what the deployment
 *  lacks — which is said, with its remedy, rather than hidden. */
export type ReviewStanding =
  | { readonly kind: 'none' }
  | { readonly kind: 'open' }
  | { readonly kind: 'unavailable'; readonly missing: MissingReviewCapability }

/** Read from the role and the deployment's review capability (`/admin/api/server-info`), never from admin mode. */
export const reviewStanding = (holdsRole: boolean, capability: ReviewCapability): ReviewStanding => {
  if (!holdsRole || !capability.known) return { kind: 'none' }
  return capability.missing === null ? { kind: 'open' } : { kind: 'unavailable', missing: capability.missing }
}

export const useReviewStanding = (): ComputedRef<ReviewStanding> => {
  const capability = inject(reviewCapabilityKey, ref<ReviewCapability>({ known: false, missing: null }))
  const holdsRole = useHoldsReviewRole()
  return computed(() => reviewStanding(holdsRole.value, capability.value))
}

/** Whether to offer the Reviews page: to a holder of the role, on a deployment that can carry a review out. */
export const useMayReview = (): ComputedRef<boolean> => {
  const standing = useReviewStanding()
  return computed(() => standing.value.kind === 'open')
}
