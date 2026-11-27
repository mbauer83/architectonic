/** A failure mode as the matrix sends it, shared by the recorder's tests.
 *
 * A sample of the scale rather than an import of it: the vocabulary is served with the matrix, and a
 * test asserting that nothing pre-fills a value must not depend on the client knowing the members.
 */
import type { FailureModeView } from '../../views/AssuranceFmeaView.helpers'

export const OCCURRENCE_SCALE_SAMPLE = ['rare', 'unlikely', 'occasional', 'likely', 'frequent']

/** What the matrix's evidence table states for the failure mode's element: one fact per line. */
export const RATIONALE_DRAFT_SAMPLE =
  '- nothing can stand in for it — 3 dependent(s) rely on it alone\n'
  + '- APP@1 accesses DOB@2, classified Confidential'

export function failureModeAwaitingOccurrence(overrides: Partial<FailureModeView> = {}): FailureModeView {
  return {
    node_id: 'FMD@1',
    state: 'recorded',
    action_priority: 'indeterminate',
    occurrence_is_requested: true,
    next_action_key: 'record-occurrence',
    // Both fields, empty: the route sends a dismissal on every failure mode, not only a dismissed one.
    dismissal: { by: '', reason: '' },
    evidence_key: 'APP@1|',
    factors: {
      severity: { value: 'major', basis: 'derived', basis_digest: 'sev-1', assessment: null, superseded: null },
      occurrence: { value: null, basis: 'absent', basis_digest: 'occ-1', assessment: null, superseded: null },
      detectability: { value: 'low', basis: 'derived', basis_digest: 'det-1', assessment: null, superseded: null },
    },
    ...overrides,
  }
}
