/**
 * The entity page's advice, as pure values: what an acknowledgement edit sends, and how a count reads.
 *
 * How prominently advice is shown is not decided here — the server sends `presentation` from the
 * element's status, so the policy has one statement. What is decided here is only what the page's own
 * actions write: an acknowledgement replaces the stored set, so the set sent is the stored one with
 * the new entry put in, or the withdrawn one taken out.
 */

import { connectionTypeLabel } from '../../domain/connectionTypeLabel'
import { entityTypeLabel } from '../../domain/entityTypeLabel'
import type {
  AcceptedAdviceReading, AdviceFinding, AdviceKindReading, AdviceRouteStep, DerivedRelationshipReading, EntityAdvice,
} from '../../domain/schemas/entities'

export interface AcceptedAdviceEntry {
  readonly code: string
  readonly reason: string
}

const stored = (accepted: readonly AcceptedAdviceReading[]): AcceptedAdviceEntry[] =>
  accepted.map(({ code, reason }) => ({ code, reason }))

/** The stored acknowledgements with *code* accepted for *reason* — replacing an earlier one for it. */
export const acknowledging = (
  accepted: readonly AcceptedAdviceReading[],
  code: string,
  reason: string,
): AcceptedAdviceEntry[] => [
  ...stored(accepted).filter((entry) => entry.code !== code),
  { code, reason: reason.trim() },
]

/** The stored acknowledgements without the one for *code*: the advice speaks again. */
export const withdrawing = (accepted: readonly AcceptedAdviceReading[], code: string): AcceptedAdviceEntry[] =>
  stored(accepted).filter((entry) => entry.code !== code)

/** The marker's text: a count, never the findings themselves. */
export const adviceCountLabel = (count: number): string => (count === 1 ? '1 advice' : `${count} advice`)

/** Whether there is a reason to send. How long one may be is the server's rule, and its refusal says so. */
export const hasAReason = (reason: string): boolean => reason.trim().length > 0

/** One kind of open advice with its findings: the summary line, and what opening it shows. */
export interface AdviceGroup extends AdviceKindReading {
  readonly items: readonly AdviceFinding[]
}

/** The open advice one group per kind, in the order the server's `kinds` gives — an element's, or a promotion's. */
export const adviceGroups = (advice: Pick<EntityAdvice, 'kinds' | 'open'>): AdviceGroup[] =>
  advice.kinds.map((kind) => ({ ...kind, items: advice.open.filter((finding) => finding.code === kind.code) }))

/** An advice item in words: what it is about, and — for a derived relationship — the chain it stands for. */
export interface AdviceItemWords {
  /** "serving → CLI Interface", or the rule's own message where the finding carries no relationship. */
  readonly lead: string
  /** "stands for aggregation → application interface, assignment → …", or "" for a message. */
  readonly chain: string
}

const stepWords = (step: AdviceRouteStep, reached: string): string =>
  step.forward
    ? `${connectionTypeLabel(step.connection_type)} → ${reached}`
    : `${connectionTypeLabel(step.connection_type)} ← ${reached}`

/** A route as steps in words, its last step reaching the other end by name. */
const routeWords = (route: readonly AdviceRouteStep[], otherEnd: string): string =>
  route.map((step, at) => stepWords(step, at === route.length - 1 ? otherEnd : entityTypeLabel(step.reaches)))
    .join(', ')

const chainWords = (relationship: DerivedRelationshipReading): string => {
  const [first, ...rest] = relationship.routes
  if (!first) return 'a derived relationship the ontology lets a model store; its rules name no chain for it'
  const route = routeWords(first, relationship.other_end.name)
  if (relationship.held) return `repeats what the model holds: ${route}`
  const more = rest.length === 1 ? ' (or 1 other chain)' : rest.length > 1 ? ` (or ${rest.length} other chains)` : ''
  return `stands for ${route}${more}`
}

/** How one advice reads: in words from its structured data where it has some, else its message. */
export const adviceItemWords = (finding: AdviceFinding): AdviceItemWords => {
  const relationship = finding.details.relationship
  return relationship
    ? {
        lead: `${connectionTypeLabel(relationship.connection_type)} → ${relationship.other_end.name}`,
        chain: chainWords(relationship),
      }
    : { lead: finding.message, chain: '' }
}
