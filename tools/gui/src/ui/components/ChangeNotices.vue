<script setup lang="ts">
/**
 * What this engagement is told of the rejections of its proposed work: one notice per rejection, at the top
 * of the change list, until the engagement dismisses it (for everyone here) or it expires. The rejected
 * changes keep the reason in their own records after the notice goes.
 */
import { inject, onMounted, ref } from 'vue'
import { Effect } from 'effect'
import { reviewRepositoryKey } from '../keys'
import type { ChangeNotice } from '../../domain/schemas/reviews'
import { useChangeAttention } from '../composables/useChangeAttention'
import NoticeTakeBack from './NoticeTakeBack.vue'
import { counted } from '../../domain/countedNoun'

const repo = inject(reviewRepositoryKey)!
const attention = useChangeAttention()
const notices = ref<readonly ChangeNotice[]>([])
const dismissing = ref<string | null>(null)
/** Notices a take-back dismissed: shown with what the act did until the list is read again. */
const gone = ref<ReadonlySet<string>>(new Set())

const load = async (): Promise<void> => {
  notices.value = await Effect.runPromise(repo.listChangeNotices()).then((page) => page.items, () => [])
}
const dismiss = async (notice: ChangeNotice): Promise<void> => {
  dismissing.value = notice.notice_id
  try {
    await Effect.runPromise(repo.clearChangeNotice(notice.notice_id))
    notices.value = notices.value.filter((one) => one.notice_id !== notice.notice_id)
    void attention.refresh()
  } finally {
    dismissing.value = null
  }
}
const takenBack = (notice: ChangeNotice, noticeDismissed: boolean): void => {
  if (noticeDismissed) gone.value = new Set([...gone.value, notice.notice_id])
  void attention.refresh()
}
const named = (notice: ChangeNotice, as: 'change' | 'promotion') =>
  notice.changes.filter((one) => one.rejected_as === as).map((one) => one.name).join(', ')

/** How many changes a notice names, as its heading says it. */
const rejected = (count: number): string => `${counted(count, 'change')} ${count === 1 ? 'was' : 'were'} rejected`

onMounted(() => { void load() })
</script>

<template>
  <section
    v-for="notice in notices"
    :key="notice.notice_id"
    class="change-notice"
    role="region"
    :aria-label="rejected(notice.changes.length)"
    data-testid="change-notice"
  >
    <p class="change-notice__head">
      <strong>{{ rejected(notice.changes.length) }}</strong>
      · {{ notice.decided_by }} · {{ notice.decided_at.slice(0, 16).replace('T', ' ') }}
      <button
        v-if="!gone.has(notice.notice_id)"
        type="button"
        class="change-notice__dismiss"
        :disabled="dismissing === notice.notice_id"
        @click="dismiss(notice)"
      >
        Dismiss
      </button>
    </p>
    <blockquote class="change-notice__reason">
      {{ notice.reason }}
    </blockquote>
    <p
      v-if="named(notice, 'change')"
      class="change-notice__line"
    >
      Changes: {{ named(notice, 'change') }}
    </p>
    <p
      v-if="named(notice, 'promotion')"
      class="change-notice__line"
    >
      Promotions: {{ named(notice, 'promotion') }}
    </p>
    <NoticeTakeBack
      v-if="named(notice, 'promotion')"
      :notice-id="notice.notice_id"
      @taken-back="takenBack(notice, $event)"
    />
    <p
      v-if="!gone.has(notice.notice_id)"
      class="change-notice__expiry"
    >
      This notice goes on {{ notice.expires_at.slice(0, 10) }}.
    </p>
  </section>
</template>

<style scoped>
.change-notice {
  border: 1px solid var(--warn-border, var(--border-strong)); background: var(--warn-bg, var(--soft));
  border-radius: 6px; padding: 0.6rem 0.9rem; margin-bottom: 0.75rem; display: grid; gap: 0.2rem;
}
.change-notice__head, .change-notice__line, .change-notice__expiry { margin: 0; font-size: 0.9rem; }
.change-notice__reason { margin: 0; font-style: italic; }
.change-notice__expiry { color: var(--muted); font-size: 0.8rem; }
.change-notice__dismiss { margin-left: 0.5rem; }
</style>
