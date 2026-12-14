import { describe, expect, it } from 'vitest'
import { reviewStanding } from '../useMayReview'

/**
 * Reviews are offered by role and by what the deployment can carry out, never by admin mode. Old behaviour: the
 * entry was hidden unless the backend ran with `--admin-mode`, whatever role the person held.
 */

const MISSING = { capability: 'enterprise-remote', remedy: 'Add the enterprise remote as origin.', message: 'No origin.' }

describe('reviewStanding', () => {
  it('offers Reviews to a role holder on a deployment that can carry a review out', () => {
    expect(reviewStanding(true, { known: true, missing: null })).toEqual({ kind: 'open' })
  })

  it('says what the deployment lacks to a role holder, rather than hiding the entry', () => {
    expect(reviewStanding(true, { known: true, missing: MISSING })).toEqual({ kind: 'unavailable', missing: MISSING })
  })

  it('offers nothing without the role, or before the deployment has said what it can do', () => {
    expect(reviewStanding(false, { known: true, missing: null })).toEqual({ kind: 'none' })
    expect(reviewStanding(true, { known: false, missing: null })).toEqual({ kind: 'none' })
  })
})
