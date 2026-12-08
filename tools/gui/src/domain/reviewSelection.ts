import type { ChangeChoice, ChangeKey, ReviewedChange } from './schemas/reviews'

/**
 * Selecting changes of a review to accept: what a choice includes, what an unchoice clears, and whether the
 * selection is consistent — answered on the page from the needs the review read delivers, instantly.
 *
 * Checking a change also checks everything it needs that is still open, marked as included and why;
 * unchecking one also clears whatever was included only for it, and everything that needs it. The server
 * repeats the closure at accept and refuses anything inconsistent, so this only keeps the page honest while
 * the reviewer selects.
 */

/** A change's key as one string, for sets and maps on the page only; never sent anywhere. */
export const keyOf = (key: ChangeKey): string => `${key.kind}\u0000${key.artifact_id}`

export interface ReviewSelection {
  /** What the reviewer chose themselves. */
  readonly chosen: ReadonlySet<string>
  /** What is selected because a chosen change needs it. */
  readonly included: ReadonlySet<string>
}

export const EMPTY_SELECTION: ReviewSelection = { chosen: new Set(), included: new Set() }

const byKey = (changes: readonly ReviewedChange[]) => new Map(changes.map((change) => [keyOf(change), change]))

/** Whether a change can be chosen: open, and not blocked by a change that cannot be accepted. */
export const isSelectable = (change: ReviewedChange): boolean =>
  change.standing === 'open' && change.blocked_by === null

/** What `keys` need that is still open, transitively: the closure the server repeats at accept. */
export const closureOf = (changes: readonly ReviewedChange[], keys: Iterable<string>): Set<string> => {
  const index = byKey(changes)
  const found = new Set<string>()
  const frontier = [...keys]
  while (frontier.length > 0) {
    const key = frontier.pop()!
    const change = index.get(key)
    if (found.has(key) || change === undefined) continue
    found.add(key)
    frontier.push(...change.needs.map(keyOf).filter((need) => index.get(need)?.standing === 'open'))
  }
  return found
}

const recomputed = (changes: readonly ReviewedChange[], chosen: ReadonlySet<string>): ReviewSelection => {
  const closure = closureOf(changes, chosen)
  return { chosen, included: new Set([...closure].filter((key) => !chosen.has(key))) }
}

/** The selection with `key` chosen, and what it needs included; the change and those moving with it. */
export const choose = (
  changes: readonly ReviewedChange[], selection: ReviewSelection, change: ReviewedChange,
): ReviewSelection => {
  if (!isSelectable(change)) return selection
  const together = [keyOf(change), ...change.moves_with.map(keyOf)]
  return recomputed(changes, new Set([...selection.chosen, ...together]))
}

/**
 * The selection with `key` no longer selected: unchosen, and with everything that needs it unchosen too,
 * since none of those can be accepted without it. Answers what else was cleared, for the line that says so.
 */
export const unchoose = (
  changes: readonly ReviewedChange[], selection: ReviewSelection, change: ReviewedChange,
): { readonly selection: ReviewSelection; readonly alsoCleared: readonly ReviewedChange[] } => {
  const index = byKey(changes)
  const dropped = new Set([keyOf(change), ...change.moves_with.map(keyOf)])
  const stillNeeding = (key: string) => [...closureOf(changes, [key])].some((need) => dropped.has(need))
  const next = recomputed(changes, new Set([...selection.chosen].filter((key) => !stillNeeding(key))))
  const before = new Set([...selection.chosen, ...selection.included])
  const after = new Set([...next.chosen, ...next.included])
  const alsoCleared = [...before].filter((key) => !after.has(key) && key !== keyOf(change))
    .map((key) => index.get(key)!).filter(Boolean)
  return { selection: next, alsoCleared }
}

/** Every change that can be accepted, chosen; what they need is among them. */
export const selectAll = (changes: readonly ReviewedChange[]): ReviewSelection =>
  recomputed(changes, new Set(changes.filter(isSelectable).map(keyOf)))

/** Whether the header's select-all box reads checked, mixed, or clear. */
export const selectAllState = (
  changes: readonly ReviewedChange[], selection: ReviewSelection,
): 'checked' | 'mixed' | 'clear' => {
  const selectable = changes.filter(isSelectable).length
  const selected = selection.chosen.size + selection.included.size
  return selected === 0 ? 'clear' : selected >= selectable ? 'checked' : 'mixed'
}

/** Why `change` is included: the chosen changes that need it, by name. */
export const includedBecause = (
  changes: readonly ReviewedChange[], selection: ReviewSelection, change: ReviewedChange,
): readonly string[] => {
  const key = keyOf(change)
  return changes.filter((one) => selection.chosen.has(keyOf(one)) && closureOf(changes, [keyOf(one)]).has(key))
    .map((one) => one.name)
}

/** The selection as an accept request names it, each change as the reviewer read it. */
export const choicesOf = (changes: readonly ReviewedChange[], keys: Iterable<string>): readonly ChangeChoice[] => {
  const wanted = new Set(keys)
  return changes.filter((change) => wanted.has(keyOf(change)))
    .map(({ kind, artifact_id, digest }) => ({ kind, artifact_id, digest }))
}

/** Everything still left to decide: what a rejection of the remainder covers. */
export const remainderOf = (changes: readonly ReviewedChange[]): readonly ChangeChoice[] =>
  choicesOf(changes, changes.filter((change) => change.standing === 'open' || change.standing === 'moved_upstream')
    .map(keyOf))

/** The groups the list shows changes in, in order. */
export const GROUPS = [
  { id: 'open', label: 'Open', holds: (change: ReviewedChange) => isSelectable(change) },
  {
    id: 'blocked', label: 'Cannot be accepted',
    holds: (change: ReviewedChange) =>
      change.standing === 'moved_upstream' || (change.standing === 'open' && change.blocked_by !== null),
  },
  {
    id: 'accepted', label: 'Accepted',
    holds: (change: ReviewedChange) => change.standing === 'accepted' || change.standing === 'upstream',
  },
  { id: 'rejected', label: 'Rejected', holds: (change: ReviewedChange) => change.standing === 'rejected' },
] as const

/** Why a change cannot be accepted, in a reviewer's words. */
export const blockedReason = (change: ReviewedChange): string | null =>
  change.standing === 'moved_upstream' ? 'main changed it after it was proposed' : change.blocked_by
