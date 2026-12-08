import { inject, ref, watch, type Ref } from 'vue'
import { Effect } from 'effect'
import { reviewRepositoryKey } from '../keys'
import type { ReviewRepository } from '../../ports/ReviewRepository'
import { useAccess } from './useAccess'
import { useMayReview } from './useMayReview'

/**
 * What in the change workflow waits for someone here: reviews with anything left to decide, for those who
 * may review, and rejections of this engagement's work it has not dismissed. One state for the application:
 * the header counts it, and the pages where a decision or a dismissal changes it ask for it to be read again.
 *
 * A count that cannot be read is no count: the header says nothing, and the pages themselves report failures.
 */
const openReviews = ref(0)
const rejections = ref(0)

/** The two counts as last read. */
export const changeAttention = { openReviews, rejections } as const

const counted = (asked: Effect.Effect<number, unknown>): Promise<number> => Effect.runPromise(asked).catch(() => 0)

/** Read both counts through `repo`; reviews only where the caller may review. */
export const readChangeAttention = async (repo: ReviewRepository, mayReview: boolean): Promise<void> => {
  const [reviews, notices] = await Promise.all([
    mayReview ? counted(repo.countOpenReviews()) : Promise.resolve(0),
    counted(repo.countChangeNotices()),
  ])
  openReviews.value = reviews
  rejections.value = notices
}

export interface ChangeAttention {
  readonly openReviews: Readonly<Ref<number>>
  readonly rejections: Readonly<Ref<number>>
  readonly refresh: () => Promise<void>
}

/** The counts, and a way to read them again. `watching` reads them once the caller is known, and again when
 * what the caller may do changes: for the one component that shows them everywhere, the header. */
export const useChangeAttention = (options: { readonly watching: boolean } = { watching: false }): ChangeAttention => {
  const repo = inject(reviewRepositoryKey)
  const mayReview = useMayReview()
  const { state } = useAccess()
  const refresh = async (): Promise<void> => {
    if (repo !== undefined && state.value !== null) await readChangeAttention(repo, mayReview.value)
  }
  if (options.watching) watch([() => state.value !== null, mayReview], () => { void refresh() }, { immediate: true })
  return { ...changeAttention, refresh }
}

/** "2 open", "1 rejection": how the header says each count; empty where there is nothing to say. */
export const attentionWords = (
  reviews: number, notices: number,
): { readonly reviews: string; readonly notices: string } => ({
  reviews: reviews > 0 ? `${reviews} open` : '',
  notices: notices > 0 ? `${notices} ${notices === 1 ? 'rejection' : 'rejections'}` : '',
})
