<script setup lang="ts">
/**
 * Deployment › Engagements: each engagement served, with its address, where it comes from, its format,
 * its spaces and administrators. *Add engagement* checks a repository before attaching it; one attached
 * read-only, in an older format, offers *Review upgrade*; one attached here can be detached. One waiting
 * for its upgrade is not served until it is accepted: it offers only *Review upgrade*, and its review only
 * *Accept*.
 */
import { computed, inject, onMounted, ref } from 'vue'
import { refusalMessage } from '../../../adapters/http/accessClient'
import { decideUpgrade, listEngagements, reviewUpgrade } from '../../../adapters/http/engagementsClient'
import type { Engagement } from '../../../domain/schemas/engagements'
import { shownDay } from '../../../domain/posixTime'
import { useAdministrationNames } from '../../composables/useAdministrationNames'
import { toastKey } from '../../keys'
import AttachEngagementDialog from '../../components/engagements/AttachEngagementDialog.vue'
import UpgradeReviewDialog from '../../components/engagements/UpgradeReviewDialog.vue'
import DetachEngagementDialog from '../../components/engagements/DetachEngagementDialog.vue'
import AwaitingMergeBanner from '../../components/engagements/AwaitingMergeBanner.vue'
import EngagementDetail from '../../components/engagements/EngagementDetail.vue'

const toast = inject(toastKey, () => undefined)
const names = useAdministrationNames()
const engagements = ref<readonly Engagement[]>([])
const failure = ref<string | null>(null)
const selected = ref<string | null>(null)
const opened = computed(() => engagements.value.find((engagement) => engagement.name === selected.value))
const checking = ref(false)
type Act =
  | { kind: 'attach' }
  | { kind: 'detach', name: string }
  | { kind: 'upgrade', name: string, rejectable: boolean }
  | null
const act = ref<Act>(null)

const load = async (): Promise<void> => {
  failure.value = null
  try {
    engagements.value = await listEngagements()
  } catch (error) {
    failure.value = refusalMessage(error)
  }
}
const done = async (message: string): Promise<void> => {
  act.value = null
  toast(message)
  await load()
}
const checkAgain = async (name: string): Promise<void> => {
  if (checking.value) return
  checking.value = true
  failure.value = null
  try {
    const review = await reviewUpgrade(name)
    const made = await decideUpgrade(name, 'accept', review.digest)
    if (!made.read_only) {
      engagements.value = engagements.value.map((row) =>
        row.name === name ? { ...row, awaiting_merge: null, read_only: false } : row)
    }
    await load()
    toast(made.read_only ? `${name} is still waiting for its upgrade to be merged.` : `${name} is open for writing.`)
  } catch (error) {
    failure.value = refusalMessage(error)
  } finally {
    checking.value = false
  }
}
const administrators = (engagement: Engagement): string =>
  engagement.administrators.filter((who) => !who.system_administrator)
    .map((who) => who.display_name ?? who.login).join(', ')
  || 'system administrators only'
const originOf = (engagement: Engagement): string => {
  if (engagement.origin === 'start') return 'served from the start'
  const by = engagement.attached_by ? ` by ${names.nameOf(engagement.attached_by)}` : ''
  return `attached ${shownDay(engagement.attached_at)}${by}`
}

onMounted(async () => { await Promise.all([names.load(), load()]) })
</script>

<template>
  <div class="engagements">
    <div class="actions engagements__head">
      <h1 class="page-title">
        Engagements
      </h1>
      <button
        type="button"
        class="btn btn--primary"
        :disabled="checking"
        @click="act = { kind: 'attach' }"
      >
        Add engagement
      </button>
    </div>
    <p
      v-if="failure"
      class="notice notice--danger"
      role="alert"
    >
      {{ failure }}
    </p>
    <div
      class="engagements__body"
      :class="{ 'engagements__body--open': opened }"
    >
      <ul
        class="card engagements__list"
        data-testid="engagements"
      >
        <li
          v-for="engagement in engagements"
          :key="engagement.name"
        >
          <div class="engagements__main">
            <button
              type="button"
              class="btn btn--link"
              :aria-expanded="opened?.name === engagement.name"
              @click="selected = opened?.name === engagement.name ? null : engagement.name"
            >
              <strong>{{ engagement.name }}</strong>
            </button>
            <span
              v-if="engagement.pending_upgrade"
              class="chip chip--quiet"
              data-testid="pending-upgrade"
            >waiting for its upgrade; not served</span>
            <template v-else>
              <a :href="engagement.address">{{ engagement.address }}</a>
              <span
                v-if="engagement.read_only && !engagement.awaiting_merge"
                class="chip chip--quiet"
              >read only</span>
            </template>
            <span class="engagements__facts muted">
              {{ originOf(engagement) }}
              <template v-if="engagement.source"> · from {{ engagement.source }}</template>
              · format {{ engagement.format_contract ?? 'unrecorded' }}
              · {{ engagement.spaces.length === 0 ? 'no spaces' : `spaces ${engagement.spaces.join(', ')}` }}
              · administered by {{ administrators(engagement) }}
            </span>
            <AwaitingMergeBanner
              v-if="engagement.awaiting_merge"
              :awaiting="engagement.awaiting_merge"
              :busy="checking"
              @check="checkAgain(engagement.name)"
            />
          </div>
          <div class="actions">
            <button
              v-if="!engagement.awaiting_merge
                && (engagement.pending_upgrade || (engagement.read_only && engagement.origin === 'attached'))"
              type="button"
              class="btn btn--small"
              :disabled="checking"
              @click="act = { kind: 'upgrade', name: engagement.name, rejectable: !engagement.pending_upgrade }"
            >
              Review upgrade
            </button>
            <button
              v-if="engagement.origin === 'attached' && !engagement.pending_upgrade"
              type="button"
              class="btn btn--small btn--danger"
              :disabled="checking"
              @click="act = { kind: 'detach', name: engagement.name }"
            >
              Detach…
            </button>
          </div>
        </li>
      </ul>
      <EngagementDetail
        v-if="opened"
        :engagement="opened"
        :administrators="administrators(opened)"
        :busy="checking"
        @check="checkAgain(opened.name)"
        @close="selected = null"
      />
    </div>
    <AttachEngagementDialog
      v-if="act?.kind === 'attach'"
      @cancel="act = null"
      @attached="(name) => done(`${name} is attached.`)"
    />
    <UpgradeReviewDialog
      v-if="act?.kind === 'upgrade'"
      :name="act.name"
      :rejectable="act.rejectable"
      @cancel="act = null"
      @decided="done"
    />
    <DetachEngagementDialog
      v-if="act?.kind === 'detach'"
      :name="act.name"
      :name-of="names.nameOf"
      @cancel="act = null"
      @detached="done(`${act?.kind === 'detach' ? act.name : 'The engagement'} is detached.`)"
    />
  </div>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.engagements { display: flex; flex-direction: column; gap: 10px; max-width: 1000px; }
.engagements__head { justify-content: space-between; }
.engagements__body--open {
  display: grid; grid-template-columns: minmax(0, 1fr) minmax(260px, 300px); gap: 16px; align-items: start;
}
.engagements__list { list-style: none; margin: 0; padding: 0; }
.engagements__list li {
  display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 12px 16px;
  border-bottom: 1px solid var(--hair); font-size: 13px;
}
.engagements__list li:last-child { border-bottom: 0; }
.engagements__main { display: flex; flex-wrap: wrap; gap: 4px 10px; align-items: baseline; }
.engagements__facts { flex-basis: 100%; font-size: 12px; }
@media (max-width: 1100px) { .engagements__body--open { grid-template-columns: 1fr; } }
</style>
