<script setup lang="ts">
/**
 * One review: the changes an engagement proposed, to accept in consistent parts and to reject what is left.
 *
 * Two panes: the list of changes with their checkboxes, and the change in focus. Checking a change checks
 * what it needs, marked as included and why; unchecking clears what needed it, and says so with Undo. The
 * bar under the panes counts the selection and opens the two decisions, each confirmed in a dialog.
 */
import { computed, inject, nextTick, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { reviewRepositoryKey } from '../keys'
import { useReview } from '../composables/useReview'
import { useChangeAttention } from '../composables/useChangeAttention'
import ReviewChangeList from '../components/ReviewChangeList.vue'
import ReviewChangeDetail from '../components/ReviewChangeDetail.vue'
import AcceptChangesDialog from '../components/AcceptChangesDialog.vue'
import RejectChangesDialog from '../components/RejectChangesDialog.vue'
import { changesCount, countsLine, decisionLine, originLine } from './ReviewView.helpers'
import { remainderOf } from '../../domain/reviewSelection'

const route = useRoute()
const page = useReview(inject(reviewRepositoryKey)!, () => String(route.params['reviewId']))
const { review, loading, error, changes, selection, selectedKeys, focused, focusedChange, opened, cleared } = page
const { status } = page
const selectedLine = computed(() => {
  const { chosen, included } = selection.value
  return `${selectedKeys.value.size} selected (${chosen.size} chosen, ${included.size} needed by them)`
})
const attention = useChangeAttention()
const accepting = ref(false)
const rejecting = ref(false)
/** A decision was made: the dialog goes, and the header counts the reviews again. */
const decidedNow = (): void => {
  accepting.value = false
  rejecting.value = false
  void attention.refresh()
}
/** Change the selection and check it again: the dialog is opened anew over what is now selected. */
const reopenAfter = async (change: () => void): Promise<void> => {
  change()
  accepting.value = false
  await nextTick()
  accepting.value = selectedKeys.value.size > 0
}
const detail = ref<InstanceType<typeof ReviewChangeDetail> | null>(null)
const remainder = computed(() => remainderOf(changes.value))
const decided = computed(() => review.value !== null && remainder.value.length === 0)

const enterDetail = async (): Promise<void> => {
  await nextTick()
  ;(detail.value?.$el as HTMLElement | undefined)?.focus()
}
const leaveDetail = (): void => {
  document.querySelector<HTMLElement>('[data-testid="review-change"][tabindex="0"]')?.focus()
}

onMounted(() => { void page.load() })
</script>

<template>
  <div class="review-page">
    <RouterLink
      to="/reviews"
      class="review-page__back"
    >
      ← Reviews
    </RouterLink>
    <p
      v-if="error"
      role="alert"
      class="review-page__error"
    >
      {{ error }}
    </p>
    <p v-else-if="loading && review === null">
      Loading…
    </p>
    <template v-if="review">
      <header class="review-page__head">
        <h1>{{ originLine(review) }}</h1>
        <span class="review-page__branch">{{ review.branch }}</span>
        <p
          class="review-page__counts"
          data-testid="review-counts"
        >
          {{ countsLine(review) }}
        </p>
        <ul
          v-if="review.decisions.length > 0"
          class="review-page__history"
          data-testid="review-history"
        >
          <li
            v-for="decision in review.decisions"
            :key="decision.decision_id"
          >
            {{ decisionLine(decision) }}
          </li>
        </ul>
      </header>
      <p
        class="review-page__status"
        role="status"
        data-testid="review-status"
        aria-live="polite"
      >
        {{ status }}<template v-if="decided">
          Every change in this set has been decided.
        </template>
      </p>
      <div class="review-page__panes">
        <ReviewChangeList
          :changes="changes"
          :selection="selection"
          :focused="focused"
          :opened="opened"
          @toggle="page.toggle"
          @focus="page.focus"
          @enter="enterDetail"
          @toggle-all="page.toggleAll"
        />
        <ReviewChangeDetail
          v-if="focusedChange"
          ref="detail"
          :review="review"
          :change="focusedChange"
          @focus="page.focus"
          @leave="leaveDetail"
        />
      </div>
      <div
        v-if="!decided"
        class="review-page__bar"
      >
        <span>{{ selectedLine }}</span>
        <span
          v-if="cleared"
          class="review-page__cleared"
        >
          Also cleared: {{ cleared.names.join(', ') }}.
          <button
            type="button"
            class="btn"
            @click="page.undo"
          >Undo</button>
        </span>
        <button
          type="button"
          class="btn btn--primary"
          :disabled="selectedKeys.size === 0"
          data-testid="review-accept"
          @click="accepting = true"
        >
          Accept {{ changesCount(selectedKeys.size) }}…
        </button>
        <button
          type="button"
          class="btn btn--danger"
          data-testid="review-reject"
          @click="rejecting = true"
        >
          Reject the {{ remainder.length }} open…
        </button>
      </div>
    </template>
    <AcceptChangesDialog
      v-if="accepting && review"
      :review="review"
      :opened="opened"
      :included-keys="selection.included"
      :accept="page.accept"
      @done="decidedNow"
      @cancel="accepting = false"
      @reload="accepting = false; page.load()"
      @accept-too="(keys) => reopenAfter(() => page.chooseToo(keys))"
      @leave-both="(keys) => { page.leaveWith(keys); accepting = false }"
    />
    <RejectChangesDialog
      v-if="rejecting && review"
      :review="review"
      :reject="page.reject"
      @done="decidedNow"
      @cancel="rejecting = false"
    />
  </div>
</template>

<style scoped src="../styles/accessPages.css"></style>
<style scoped>
.review-page { display: grid; gap: 0.75rem; padding: 1rem 1.25rem; }
.review-page__head h1 { margin: 0; font-size: 1.2rem; }
.review-page__branch { color: var(--muted); font-size: 0.75rem; }
.review-page__counts, .review-page__status { margin: 0; }
.review-page__history { margin: 0; padding-left: 1.2rem; color: var(--text-2); font-size: 0.85rem; }
.review-page__panes { display: grid; grid-template-columns: minmax(18rem, 2fr) 3fr; gap: 1rem; align-items: start; }
.review-page__bar {
  position: sticky; bottom: 0; display: flex; gap: 0.75rem; align-items: center; flex-wrap: wrap;
  padding: 0.6rem 0; background: var(--surface, var(--bg)); border-top: 1px solid var(--border);
}
.review-page__cleared { color: var(--text-2); font-size: 0.85rem; }
.review-page__error { color: var(--warn-text); }
</style>
