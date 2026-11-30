<script setup lang="ts">
/**
 * The decision log: who was allowed or refused what, newest first, as sentences, narrowed by outcome,
 * person and days. An entry opens to its raw fields and *Check access for this*. *Reads* counts how often
 * each person read each place per day. Personal data: system administrators only.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { AccessRefused } from '../../../adapters/http/accessClient'
import { decisionPage, readCountPage, type DecisionFilter } from '../../../adapters/http/decisionLogClient'
import type { Decision, ReadCount } from '../../../domain/schemas/accessAdministration'
import { decisionSentence, resourceWords } from '../../../domain/decisionWords'
import { dayToSeconds, shownDay, shownWhen } from '../../../domain/posixTime'
import { useAdministrationNames } from '../../composables/useAdministrationNames'
import { ADMINISTRATION_ADDRESSES } from '../../router/accountAddresses'

const router = useRouter()
const names = useAdministrationNames()
const tab = ref<'decisions' | 'reads'>('decisions')
const decisions = ref<Decision[]>([])
const reads = ref<ReadCount[]>([])
const next = ref<string | null>(null)
const total = ref(0)
const opened = ref<number | null>(null)
const failure = ref<string | null>(null)
const outcome = ref<'' | 'allow' | 'deny'>('')
const person = ref('')
const from = ref('')
const days = ref(7)

const filter = computed<DecisionFilter>(() => ({
  outcome: outcome.value || undefined, principal: person.value || undefined,
  from: from.value === '' ? undefined : (dayToSeconds(from.value) ?? undefined),
}))
const said = (error: unknown): string => (error instanceof AccessRefused ? error.message : 'The server could not be reached.')

const load = async (more = false): Promise<void> => {
  failure.value = null
  try {
    if (tab.value === 'decisions') {
      const page = await decisionPage(filter.value, more ? next.value : null)
      decisions.value = more ? [...decisions.value, ...page.items] : [...page.items]
      next.value = page.next
      total.value = page.total
    } else {
      const page = await readCountPage(days.value, person.value || undefined, more ? next.value : null)
      reads.value = more ? [...reads.value, ...page.items] : [...page.items]
      next.value = page.next
      total.value = page.total
    }
  } catch (error) {
    failure.value = said(error)
  }
}
watch([tab, outcome, person, from, days], () => { opened.value = null; void load() })

const checkAccess = (decision: Decision): void => {
  void router.push({ path: ADMINISTRATION_ADDRESSES.checkAccess, query: { subject: decision.principal_id } })
}
onMounted(async () => { await Promise.all([names.load(), load()]) })
</script>

<template>
  <div class="log">
    <h1 class="page-title">
      Decision log
    </h1>
    <div
      class="actions log__tabs"
      role="tablist"
    >
      <button
        type="button"
        role="tab"
        class="btn btn--small"
        :aria-selected="tab === 'decisions'"
        @click="tab = 'decisions'"
      >
        Decisions
      </button>
      <button
        type="button"
        role="tab"
        class="btn btn--small"
        :aria-selected="tab === 'reads'"
        @click="tab = 'reads'"
      >
        Reads
      </button>
    </div>
    <div class="actions log__filters">
      <select
        v-model="person"
        class="input"
        aria-label="Person"
      >
        <option value="">
          Everyone
        </option>
        <option
          v-for="account in names.accounts.value"
          :key="account.id"
          :value="account.id"
        >
          {{ account.display_name ?? account.login }}
        </option>
      </select>
      <template v-if="tab === 'decisions'">
        <select
          v-model="outcome"
          class="input"
          aria-label="Outcome"
        >
          <option value="">
            Allowed and refused
          </option>
          <option value="allow">
            Allowed
          </option>
          <option value="deny">
            Refused
          </option>
        </select>
        <label class="check">From <input
          v-model="from"
          class="input"
          type="date"
          aria-label="From"
        ></label>
      </template>
      <select
        v-else
        v-model.number="days"
        class="input"
        aria-label="Days"
      >
        <option :value="7">
          Last 7 days
        </option>
        <option :value="30">
          Last 30 days
        </option>
        <option :value="90">
          Last 90 days
        </option>
      </select>
    </div>
    <p
      v-if="failure"
      class="notice notice--danger"
      role="alert"
    >
      {{ failure }}
    </p>
    <ul
      v-if="tab === 'decisions'"
      class="card log__list"
      data-testid="decisions"
    >
      <li v-if="decisions.length === 0">
        Nothing in the log for this.
      </li>
      <li
        v-for="(decision, index) in decisions"
        :key="`${decision.at}-${index}`"
        :class="{ 'log__deny': decision.outcome === 'deny' }"
      >
        <button
          type="button"
          class="log__entry"
          :aria-expanded="opened === index"
          @click="opened = opened === index ? null : index"
        >
          {{ decisionSentence(decision) }} <span class="muted">· {{ shownWhen(decision.at) }}</span>
        </button>
        <div
          v-if="opened === index"
          class="log__open"
        >
          <dl class="facts">
            <template
              v-for="(value, field) in decision"
              :key="field"
            >
              <dt>{{ field }}</dt>
              <dd><code>{{ Array.isArray(value) ? value.join(', ') : value ?? '—' }}</code></dd>
            </template>
          </dl>
          <button
            type="button"
            class="btn btn--small"
            @click="checkAccess(decision)"
          >
            Check access for this
          </button>
        </div>
      </li>
    </ul>
    <table
      v-else
      class="card log__reads"
      data-testid="reads"
    >
      <thead>
        <tr><th>Day</th><th>Person</th><th>Place</th><th>Reads</th></tr>
      </thead>
      <tbody>
        <tr v-if="reads.length === 0">
          <td colspan="4">
            No reads counted for this.
          </td>
        </tr>
        <tr
          v-for="(count, index) in reads"
          :key="index"
        >
          <td>{{ shownDay(count.day) }}</td>
          <td>{{ names.nameOf(count.principal_id) }}</td>
          <td>{{ resourceWords(count.resource) }}</td>
          <td>{{ count.count }}</td>
        </tr>
      </tbody>
    </table>
    <div class="actions log__more">
      <span class="muted">{{ tab === 'decisions' ? decisions.length : reads.length }} of {{ total }}</span>
      <button
        v-if="next"
        type="button"
        class="btn btn--small"
        @click="load(true)"
      >
        Older
      </button>
    </div>
  </div>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.log { max-width: 1000px; display: flex; flex-direction: column; gap: 10px; }
.log__tabs .btn[aria-selected="true"] { background: var(--accent-soft); border-color: var(--accent); color: var(--accent); }
.log__list { list-style: none; margin: 0; padding: 0; }
.log__list li { border-bottom: 1px solid var(--hair); font-size: 13px; }
.log__list li:last-child { border-bottom: 0; }
.log__list > li:not(:has(button)) { padding: 10px 16px; }
.log__entry {
  display: block; width: 100%; padding: 9px 16px; text-align: left; font: inherit; color: var(--text);
  background: none; border: 0; cursor: pointer;
}
.log__entry:hover { background: var(--hover); }
.log__deny .log__entry { box-shadow: inset 3px 0 0 var(--danger); }
.log__open { padding: 4px 16px 12px; display: flex; flex-direction: column; gap: 8px; align-items: flex-start; }
.log__reads { width: 100%; border-collapse: collapse; font-size: 13px; padding: 0; }
.log__reads th, .log__reads td { text-align: left; padding: 8px 14px; border-bottom: 1px solid var(--hair); }
.log__reads th { font-size: 11px; text-transform: uppercase; letter-spacing: .05em; color: var(--muted); background: var(--hover); }
.log__more { justify-content: space-between; font-size: 13px; }
</style>
