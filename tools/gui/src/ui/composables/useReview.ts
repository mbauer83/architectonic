import { computed, ref } from 'vue'
import { Effect } from 'effect'
import type { AcceptOutcome, Review, ReviewedChange } from '../../domain/schemas/reviews'
import type { ReviewRepository } from '../../ports/ReviewRepository'
import {
  EMPTY_SELECTION, choicesOf, choose, keyOf, remainderOf, selectAll, unchoose, type ReviewSelection,
} from '../../domain/reviewSelection'
import { changesCount, refusalOf } from '../views/ReviewView.helpers'

/** How long an unchoice that also cleared other changes offers to be undone. */
const UNDO_FOR_MS = 10_000

/**
 * One review on its page: the read, the reviewer's selection over it, and the two decisions.
 *
 * The selection survives a reload where its changes are unchanged (same digest), so a reviewer who reloads
 * after the proposer pushed more keeps what they had chosen.
 */
export function useReview(repo: ReviewRepository, reviewId: () => string) {
  const review = ref<Review | null>(null)
  const loading = ref(true)
  const error = ref<string | null>(null)
  const selection = ref<ReviewSelection>(EMPTY_SELECTION)
  const focused = ref<string | null>(null)
  const opened = ref(new Set<string>())
  const cleared = ref<{ names: readonly string[]; undo: ReviewSelection } | null>(null)
  const status = ref('')
  let undoTimer: ReturnType<typeof setTimeout> | undefined

  const changes = computed<readonly ReviewedChange[]>(() => review.value?.changes ?? [])
  const selectedKeys = computed(() => new Set([...selection.value.chosen, ...selection.value.included]))
  const focusedChange = computed(() => changes.value.find((change) => keyOf(change) === focused.value) ?? null)

  const keepWhatIsUnchanged = (read: Review): void => {
    const digests = new Map(read.changes.map((change) => [keyOf(change), change.digest]))
    const before = new Map(changes.value.map((change) => [keyOf(change), change.digest]))
    const kept = [...selection.value.chosen].filter((key) => digests.get(key) === before.get(key))
    review.value = read
    selection.value = kept.reduce<ReviewSelection>((so, key) => {
      const change = read.changes.find((one) => keyOf(one) === key)
      return change ? choose(read.changes, so, change) : so
    }, EMPTY_SELECTION)
  }

  const load = async (): Promise<void> => {
    loading.value = true
    error.value = null
    try {
      keepWhatIsUnchanged(await Effect.runPromise(repo.readReview(reviewId())))
      focused.value ??= changes.value[0] ? keyOf(changes.value[0]) : null
    } catch (failure: unknown) {
      error.value = refusalOf(failure).message
    } finally {
      loading.value = false
    }
  }

  const focus = (change: ReviewedChange): void => {
    focused.value = keyOf(change)
    opened.value = new Set([...opened.value, keyOf(change)])
  }

  const toggle = (change: ReviewedChange): void => {
    if (!selectedKeys.value.has(keyOf(change))) {
      selection.value = choose(changes.value, selection.value, change)
      return
    }
    const before = selection.value
    const { selection: next, alsoCleared } = unchoose(changes.value, selection.value, change)
    selection.value = next
    offerUndo(alsoCleared.map((one) => one.name), before)
  }

  const offerUndo = (names: readonly string[], undo: ReviewSelection): void => {
    clearTimeout(undoTimer)
    cleared.value = names.length > 0 ? { names, undo } : null
    if (names.length > 0) undoTimer = setTimeout(() => { cleared.value = null }, UNDO_FOR_MS)
  }

  const undo = (): void => {
    if (cleared.value) selection.value = cleared.value.undo
    cleared.value = null
  }

  const toggleAll = (): void => {
    const before = selection.value
    const all = selectAll(changes.value)
    const everything = all.chosen.size + all.included.size
    const isAll = selectedKeys.value.size >= everything && everything > 0
    selection.value = isAll ? EMPTY_SELECTION : all
    if (isAll) offerUndo(['every selected change'], before)
  }

  /** Accept the selection; `dropping` names relations an entity in it owns, rejected in the same act. */
  const accept = async (note: string, dryRun: boolean, dropping: readonly string[] = []): Promise<AcceptOutcome> => {
    const outcome = await Effect.runPromise(repo.acceptChanges(
      reviewId(), choicesOf(changes.value, selectedKeys.value),
      { note, dryRun, dropRelations: choicesOf(changes.value, dropping) },
    ))
    if (!dryRun) {
      selection.value = EMPTY_SELECTION
      await load()
      const commit = (outcome.commit ?? '').slice(0, 7)
      const dropped = outcome.dropped.length > 0 ? ` ${changesCount(outcome.dropped.length)} dropped and rejected.` : ''
      status.value = `${changesCount(outcome.accepted.length)} accepted into main (${commit}).${dropped}`
      const firstOpen = changes.value.find((one) => one.standing === 'open')
      if (firstOpen) focused.value = keyOf(firstOpen)
    }
    return outcome
  }

  /** A review decided to the end is read again like any other: its branch is gone, its decisions are kept. */
  const reject = async (reason: string): Promise<void> => {
    const outcome = await Effect.runPromise(repo.rejectChanges(reviewId(), remainderOf(changes.value), reason))
    selection.value = EMPTY_SELECTION
    await load()
    status.value = `${changesCount(outcome.rejected.length)} rejected.`
  }

  /** Choose each of `keys` too, with what it needs: accepting a relation along with the entity owning it. */
  const chooseToo = (keys: readonly string[]): void => {
    selection.value = changes.value.filter((one) => keys.includes(keyOf(one)))
      .reduce((so, change) => choose(changes.value, so, change), selection.value)
  }

  /** Leave out of the selection every selected change `keys` need: the owner and the relation's other end are
   *  left for the rejection together. */
  const leaveWith = (keys: readonly string[]): void => {
    const needed = new Set(changes.value.filter((one) => keys.includes(keyOf(one)))
      .flatMap((one) => one.needs.map(keyOf)))
    selection.value = changes.value.filter((one) => needed.has(keyOf(one)) && selectedKeys.value.has(keyOf(one)))
      .reduce((so, change) => unchoose(changes.value, so, change).selection, selection.value)
  }

  return {
    review, loading, error, changes, selection, selectedKeys, focused, focusedChange, opened, cleared, status,
    load, focus, toggle, toggleAll, undo, accept, reject, chooseToo, leaveWith,
  }
}

export type ReviewPage = ReturnType<typeof useReview>
