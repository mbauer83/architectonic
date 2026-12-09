<script setup lang="ts">
/**
 * The change in focus: per field what `main` says now (struck through) beside what the branch would make it
 * say, in the proposer's own comparison; what it needs and what needs it, each a link that moves focus; and,
 * where it was decided, by whom and when. Escape returns focus to the list.
 */
import { computed, ref } from 'vue'
import type { ChangeKey, Review, ReviewedChange } from '../../domain/schemas/reviews'
import { keyOf } from '../../domain/reviewSelection'
import { STANDING_WORDS, decisionOf, kindLabel } from '../views/ReviewView.helpers'

const props = defineProps<{ review: Review, change: ReviewedChange }>()
const emit = defineEmits<{ focus: [ReviewedChange], leave: [] }>()

const LONG = 280
const expanded = ref(new Set<string>())
const isLong = (field: { readonly before: string | null }): boolean => (field.before?.length ?? 0) > LONG
/** What stands for a proposed value with no single line to show. */
const noLine = computed(() => props.change.status === 'removed' ? 'removed' : 'not shown here')
const named = (keys: readonly ChangeKey[]) => keys
  .map((key) => props.review.changes.find((one) => keyOf(one) === keyOf(key)))
  .filter((one): one is ReviewedChange => one !== undefined)
const needs = computed(() => named(props.change.needs))
const neededBy = computed(() => named(props.change.needed_by))
const decision = computed(() => decisionOf(props.review, props.change))
/** How the change was decided, as one sentence: who, when, the commit of an acceptance, the reason of a rejection. */
const decidedLine = computed(() => {
  const made = decision.value
  if (!made) return ''
  const verdict = made.verdict === 'accept' ? 'Accepted' : 'Rejected'
  const who = `${verdict} by ${made.decided_by} on ${made.decided_at.slice(0, 10)}`
  return `${who}${made.commit ? ` (${made.commit.slice(0, 7)})` : ''}${made.reason ? `: “${made.reason}”` : ''}`
})
const toggle = (field: string) => {
  const next = new Set(expanded.value)
  if (!next.delete(field)) next.add(field)
  expanded.value = next
}
</script>

<template>
  <section
    class="review-detail"
    tabindex="-1"
    aria-label="The change in focus"
    data-testid="review-detail"
    @keydown.escape="emit('leave')"
  >
    <header class="review-detail__head">
      <h2>{{ change.name }}</h2>
      <span class="review-detail__kind">{{ kindLabel(change) }} · {{ STANDING_WORDS[change.standing] }}</span>
    </header>
    <p
      v-if="decidedLine"
      class="review-detail__decided"
    >
      {{ decidedLine }}
    </p>
    <dl
      v-if="change.fields.length > 0"
      class="review-detail__fields"
    >
      <template
        v-for="field in change.fields"
        :key="field.field"
      >
        <dt>{{ field.field }}</dt>
        <dd>
          <span
            v-if="change.status !== 'added'"
            class="review-detail__before"
            :class="{ 'review-detail__before--clamped': isLong(field) && !expanded.has(field.field) }"
          >{{ field.before ?? 'not shown here' }}</span>
          <span class="review-detail__after">{{ field.after ?? noLine }}</span>
          <button
            v-if="isLong(field)"
            type="button"
            class="review-detail__expand"
            @click="toggle(field.field)"
          >
            {{ expanded.has(field.field) ? 'Show less' : 'Show the whole current value' }}
          </button>
        </dd>
      </template>
    </dl>
    <p
      v-else-if="change.standing === 'open' || change.standing === 'moved_upstream'"
      class="review-detail__note"
    >
      {{ change.kind === 'relation' ? 'A relation, as its source’s relations file states it.'
        : change.kind === 'file' ? 'A repository file no reader names as an artifact: every other change needs it.'
          : 'Changed as a whole; no single field to show.' }}
    </p>
    <dl class="review-detail__links">
      <dt>Needs</dt>
      <dd>
        <template v-if="needs.length === 0">
          nothing outside main
        </template>
        <button
          v-for="one in needs"
          :key="keyOf(one)"
          type="button"
          class="review-detail__link"
          @click="emit('focus', one)"
        >
          {{ one.name }} ({{ one.kind }})
        </button>
      </dd>
      <dt>Needed by</dt>
      <dd>
        <template v-if="neededBy.length === 0">
          nothing in this review
        </template>
        <button
          v-for="one in neededBy"
          :key="keyOf(one)"
          type="button"
          class="review-detail__link"
          @click="emit('focus', one)"
        >
          {{ one.name }} ({{ one.kind }})
        </button>
      </dd>
    </dl>
  </section>
</template>

<style scoped>
.review-detail { display: grid; gap: 0.6rem; align-content: start; }
.review-detail__head { display: flex; gap: 0.75rem; align-items: baseline; flex-wrap: wrap; }
.review-detail__head h2 { margin: 0; font-size: 1.1rem; }
.review-detail__kind, .review-detail__note { color: var(--muted); font-size: 0.85rem; }
.review-detail__decided { margin: 0; font-size: 0.9rem; }
.review-detail__fields, .review-detail__links {
  display: grid; grid-template-columns: auto 1fr; gap: 0.25rem 0.75rem; margin: 0; font-size: 0.88rem;
}
.review-detail__fields dt, .review-detail__links dt { font-weight: 600; color: var(--muted); }
.review-detail__fields dd, .review-detail__links dd { margin: 0; display: flex; flex-wrap: wrap; gap: 0.4rem; }
.review-detail__before { color: var(--muted); text-decoration: line-through; }
.review-detail__before--clamped {
  display: -webkit-box; -webkit-line-clamp: 3; line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden;
}
.review-detail__link, .review-detail__expand {
  background: none; border: 0; padding: 0; color: var(--accent); cursor: pointer; font: inherit;
  text-decoration: underline;
}
</style>
