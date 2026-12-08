<script setup lang="ts">
/**
 * The reviews waiting on the deployment that holds authority over the enterprise repository: each change set
 * an engagement proposed, oldest first — the queue is worked from the front. A review leaves the list once
 * everything in it is decided.
 */
import { inject, onMounted, ref } from 'vue'
import { Effect } from 'effect'
import { reviewRepositoryKey } from '../keys'
import type { OpenReviewSummary } from '../../domain/schemas/reviews'
import { countsLine, kindsLine, originLine, refusalOf } from './ReviewView.helpers'

const repo = inject(reviewRepositoryKey)!
const reviews = ref<readonly OpenReviewSummary[]>([])
const loading = ref(true)
const error = ref<string | null>(null)
const fetchedAt = ref('')

const load = async (): Promise<void> => {
  loading.value = true
  error.value = null
  try {
    reviews.value = (await Effect.runPromise(repo.listReviews())).items
    fetchedAt.value = new Date().toTimeString().slice(0, 5)
  } catch (failure: unknown) {
    error.value = refusalOf(failure).message
  } finally {
    loading.value = false
  }
}

onMounted(() => { void load() })
</script>

<template>
  <div class="reviews-page">
    <header class="reviews-page__head">
      <h1>Reviews</h1>
      <span
        v-if="fetchedAt"
        class="reviews-page__fetched"
      >Fetched {{ fetchedAt }}</span>
      <button
        type="button"
        class="btn"
        :disabled="loading"
        @click="load"
      >
        Fetch now
      </button>
    </header>
    <p>Changes engagements have proposed to the enterprise repository.</p>
    <p
      v-if="error"
      role="alert"
      class="reviews-page__error"
    >
      {{ error }}
    </p>
    <p v-else-if="loading">
      Loading…
    </p>
    <p v-else-if="reviews.length === 0">
      Nothing is waiting for review.
    </p>
    <ul
      v-else
      class="reviews-page__list"
    >
      <li
        v-for="review in reviews"
        :key="review.review_id"
        class="reviews-page__row"
        data-testid="review-row"
      >
        <strong>{{ originLine(review) }}</strong>
        <span>{{ kindsLine(review) }}</span>
        <span>{{ countsLine(review) }}</span>
        <RouterLink :to="`/reviews/${encodeURIComponent(review.review_id)}`">
          Review →
        </RouterLink>
      </li>
    </ul>
    <p class="reviews-page__kept">
      Fully decided reviews leave this list. Their decisions stay on the decision record.
    </p>
  </div>
</template>

<style scoped src="../styles/accessPages.css"></style>
<style scoped>
.reviews-page { display: grid; gap: 0.75rem; padding: 1rem 1.25rem; }
.reviews-page__head { display: flex; gap: 0.75rem; align-items: baseline; }
.reviews-page__head h1 { margin: 0; }
.reviews-page__fetched, .reviews-page__kept { color: var(--muted); font-size: 0.85rem; }
.reviews-page__list { list-style: none; margin: 0; padding: 0; display: grid; gap: 0.5rem; }
.reviews-page__row {
  display: grid; gap: 0.2rem; padding: 0.75rem 0.9rem; border: 1px solid var(--border); border-radius: 6px;
}
.reviews-page__error { color: var(--warn-text); }
</style>
