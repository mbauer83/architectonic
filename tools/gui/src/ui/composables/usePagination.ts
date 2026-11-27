import { computed, ref } from 'vue'
import type { ComputedRef } from 'vue'

/**
 * Previous/next paging over a cursor-paged read.
 *
 * A page is continued by the `next_cursor` the page before answered, not by an offset, so going back
 * is returning to a cursor already seen: the cursors each visited page started from are kept as a
 * stack. `arrived` records the cursor the loaded page offers onward; there is a next page exactly
 * when it offers one.
 */
export function usePagination(total: ComputedRef<number>, pageSize: number) {
  const starts = ref<(string | undefined)[]>([undefined])
  const onward = ref<string | undefined>(undefined)
  const currentPage = computed(() => starts.value.length - 1)
  const pageCount = computed(() => Math.max(1, Math.ceil(total.value / pageSize)))
  const hasPrev = computed(() => currentPage.value > 0)
  const hasNext = computed(() => onward.value !== undefined)
  /** The cursor the current page starts from; undefined for the first. */
  const cursor = computed(() => starts.value[starts.value.length - 1])
  const goNext = () => { if (onward.value !== undefined) starts.value = [...starts.value, onward.value] }
  const goPrev = () => { if (hasPrev.value) starts.value = starts.value.slice(0, -1) }
  const reset = () => { starts.value = [undefined]; onward.value = undefined }
  const arrived = (nextCursor: string | null | undefined) => { onward.value = nextCursor ?? undefined }
  return { currentPage, pageCount, hasPrev, hasNext, goNext, goPrev, reset, cursor, arrived }
}
