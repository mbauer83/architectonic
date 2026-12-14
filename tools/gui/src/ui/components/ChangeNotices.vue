<script setup lang="ts">
/**
 * What this engagement is told of the rejections of its proposed work: one notice per rejection, at the top
 * of the change list, until the engagement dismisses it (for everyone here) or it expires. The rejected
 * changes keep the reason in their own records after the notice goes. A dismissed or expired notice whose
 * promotions can still be taken back stays listed, marked as no longer shown, until they are: dismissing is
 * housekeeping and does not end taking back. Whether anything is left to take back is the server's answer
 * (`take_back_left`); a notice whose promotions were all taken back says so and offers nothing.
 */
import { inject, onMounted, ref } from 'vue'
import { Effect } from 'effect'
import { reviewRepositoryKey } from '../keys'
import type { ChangeNotice } from '../../domain/schemas/reviews'
import { useChangeAttention } from '../composables/useChangeAttention'
import NoticeTakeBack from './NoticeTakeBack.vue'
import ActionButton from './ActionButton.vue'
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
    await load()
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

/** Whether the notice is still to be dismissed: shown, and not dismissed by a take-back meanwhile. */
const dismissable = (notice: ChangeNotice): boolean => notice.shown && !gone.value.has(notice.notice_id)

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
      <span
        v-if="!notice.shown"
        class="change-notice__hidden"
      >· dismissed or expired</span>
      <ActionButton
        v-if="dismissable(notice)"
        class="change-notice__dismiss"
        small
        :busy="dismissing === notice.notice_id"
        @click="dismiss(notice)"
      >
        Dismiss
      </ActionButton>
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
      v-if="named(notice, 'promotion') && (notice.take_back_left || gone.has(notice.notice_id))"
      :notice-id="notice.notice_id"
      @taken-back="takenBack(notice, $event)"
    />
    <p
      v-if="named(notice, 'promotion') && !notice.take_back_left && !gone.has(notice.notice_id)"
      class="change-notice__line"
      data-testid="change-notice-nothing-to-take-back"
    >
      Nothing on this notice is left to take back: its promotions were taken back into this engagement, or the
      engagement holds them again by a later promotion.
    </p>
    <p
      v-if="dismissable(notice) && notice.take_back_left"
      class="change-notice__expiry"
      data-testid="change-notice-take-back-stays"
    >
      Dismissing or expiry hides this notice; its promotions can still be taken back here until they are.
    </p>
    <p
      v-if="!notice.shown && notice.take_back_left && !gone.has(notice.notice_id)"
      class="change-notice__expiry"
    >
      This notice is no longer shown; its promotions can still be taken back.
    </p>
    <p
      v-if="dismissable(notice)"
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
.change-notice__hidden { color: var(--muted); }
</style>
