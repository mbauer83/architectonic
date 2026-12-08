import { computed, inject, ref, type ComputedRef } from 'vue'
import { adminModeKey } from '../keys'
import { useAccess } from './useAccess'

/** The deployment role that alone reviews what engagements propose to the enterprise repository. */
export const ENTERPRISE_MAINTAINER = 'enterprise-maintainer'

/**
 * Whether to offer the Reviews page: on the deployment that holds authority over the enterprise repository
 * (admin mode), to a holder of the enterprise maintainer role, given or through a group — or to the one user
 * of an installation without accounts, who holds every role. The server decides every request again.
 */
export const useMayReview = (): ComputedRef<boolean> => {
  const adminMode = inject(adminModeKey, ref(false))
  const { state } = useAccess()
  return computed(() => {
    const access = state.value
    if (!adminMode.value || access === null) return false
    if (access.mode === 'none') return true
    const grants = [...(access.grants?.direct ?? []), ...(access.grants?.through_groups ?? [])]
    return grants.some((grant) => grant.role === ENTERPRISE_MAINTAINER)
  })
}
