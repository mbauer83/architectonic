<script setup lang="ts">
/**
 * The advice about one element, as loud as its status says and no louder — and short until asked.
 *
 * `marker` (a draft): a small count that opens to the kinds. `listed` (an active element): the kinds
 * under a heading. Either way each kind of advice is one summary line with its count, a button that
 * opens to that kind's items and closes again, so a well-connected element's page does not open on a
 * wall of findings. An item about a derived relationship reads in words from the data the rule sent —
 * the relation, its other end, the chain it stands for — never from its prose message.
 *
 * An acknowledgement is per code, so it is made once per kind, from the opened kind: accepted with a
 * short reason, an advice is shown as "Accepted: …" in its place; withdrawing the acceptance lets it
 * speak again. The panel writes nothing itself: it emits the acknowledgement set to store, and the
 * page saves it through the ordinary entity edit.
 */

import { computed, ref } from 'vue'
import type { EntityAdvice } from '../../domain/schemas/entities'
import {
  type AcceptedAdviceEntry, acknowledging, adviceCountLabel, adviceGroups, adviceItemWords, hasAReason, withdrawing,
} from './entityAdvice'

const props = defineProps<{ advice: EntityAdvice; busy?: boolean }>()
const emit = defineEmits<{ acknowledge: [entries: AcceptedAdviceEntry[]] }>()

const groups = computed(() =>
  adviceGroups(props.advice).map((group) => ({ ...group, readings: group.items.map(adviceItemWords) })))
const label = computed(() => adviceCountLabel(props.advice.open.length))

const opened = ref<ReadonlySet<string>>(new Set())
const isOpen = (code: string) => opened.value.has(code)
const toggle = (code: string) => {
  const next = new Set(opened.value)
  if (!next.delete(code)) next.add(code)
  opened.value = next
}

const drafting = ref<string | null>(null)
const reason = ref('')
const startAccepting = (code: string) => {
  drafting.value = code
  reason.value = ''
}
const accept = (code: string) => {
  if (!hasAReason(reason.value)) return
  emit('acknowledge', acknowledging(props.advice.accepted, code, reason.value))
  drafting.value = null
}
const withdraw = (code: string) => emit('acknowledge', withdrawing(props.advice.accepted, code))
</script>

<template>
  <div
    v-if="advice.open.length || advice.accepted.length"
    class="advice"
    data-testid="entity-advice"
  >
    <component
      :is="advice.presentation === 'marker' ? 'details' : 'section'"
      v-if="advice.open.length"
      :class="advice.presentation === 'marker' ? 'advice-marker' : 'card advice-card'"
      :data-testid="advice.presentation === 'marker' ? 'advice-marker' : 'advice-list'"
      :aria-label="advice.presentation === 'marker' ? undefined : 'Advice'"
    >
      <summary
        v-if="advice.presentation === 'marker'"
        class="marker-summary"
      >
        <span class="marker-dot" />{{ label }}
      </summary>
      <span
        v-else
        class="section-title"
      >Advice</span>
      <ul class="advice-kinds">
        <li
          v-for="group in groups"
          :key="group.code"
          class="advice-kind"
          data-testid="advice-kind"
          :data-code="group.code"
        >
          <button
            type="button"
            class="kind-summary"
            :aria-expanded="isOpen(group.code)"
            :aria-controls="`advice-items-${group.code}`"
            :title="group.title"
            @click="toggle(group.code)"
          >
            <span
              class="kind-caret"
              aria-hidden="true"
            >{{ isOpen(group.code) ? '▾' : '▸' }}</span>
            {{ group.summary }}
          </button>
          <div
            v-if="isOpen(group.code)"
            :id="`advice-items-${group.code}`"
            class="kind-body"
          >
            <ul class="advice-items">
              <li
                v-for="(words, at) in group.readings"
                :key="`${group.code}-${at}`"
                class="advice-item"
                data-testid="advice-item"
              >
                <span class="advice-lead">{{ words.lead }}</span>
                <span
                  v-if="words.chain"
                  class="advice-chain"
                >— {{ words.chain }}</span>
              </li>
            </ul>
            <form
              v-if="drafting === group.code"
              class="accept-form"
              @submit.prevent="accept(group.code)"
            >
              <input
                v-model="reason"
                class="accept-reason"
                placeholder="Why the element is right as it stands"
                aria-label="Reason for accepting this advice"
              >
              <button
                type="submit"
                class="btn-link"
                :disabled="busy || !hasAReason(reason)"
              >
                Accept
              </button>
              <button
                type="button"
                class="btn-link"
                @click="drafting = null"
              >
                Cancel
              </button>
            </form>
            <button
              v-else
              type="button"
              class="btn-link accept-start"
              :disabled="busy"
              @click="startAccepting(group.code)"
            >
              Accept… <code class="advice-code">{{ group.code }}</code>
            </button>
          </div>
        </li>
      </ul>
    </component>
    <ul
      v-if="advice.accepted.length"
      class="accepted-items"
      data-testid="advice-accepted"
    >
      <li
        v-for="entry in advice.accepted"
        :key="entry.code"
        class="accepted-item"
        :title="entry.title"
      >
        Accepted: {{ entry.reason }} <code class="advice-code">{{ entry.code }}</code>
        <button
          type="button"
          class="btn-link"
          :disabled="busy"
          @click="withdraw(entry.code)"
        >
          Withdraw
        </button>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.advice { margin-bottom: 16px; font-size: 12px; color: var(--muted); }
.card { background: var(--surface); border-radius: 8px; border: 1px solid var(--border); }
.advice-card {
  padding: 8px 14px; margin-bottom: 8px; color: var(--text);
  display: flex; align-items: baseline; gap: 12px; flex-wrap: wrap;
}
.section-title { font-size: 12px; font-weight: 700; color: var(--text); }
.advice-marker { display: inline-block; margin-bottom: 8px; }
.marker-summary { cursor: pointer; display: inline-flex; align-items: center; gap: 6px; }
.marker-dot { width: 7px; height: 7px; border-radius: 50%; background: var(--muted); display: inline-block; }
.advice-kinds, .advice-items, .accepted-items {
  list-style: none; display: flex; flex-direction: column; gap: 4px; padding: 0; margin: 0;
}
.advice-card .advice-kinds { flex: 1 1 auto; }
.advice-marker .advice-kinds { margin-top: 6px; }
.kind-summary {
  background: none; border: none; padding: 0; cursor: pointer; font: inherit; color: var(--text);
  text-align: start; display: inline-flex; gap: 6px; align-items: baseline;
}
.kind-summary:focus-visible { outline: 2px solid var(--accent-strong); outline-offset: 2px; }
.kind-caret { color: var(--muted); }
.kind-body { margin: 6px 0 4px 16px; display: flex; flex-direction: column; gap: 6px; }
.advice-item { font-size: 12px; line-height: 1.5; }
.accepted-item { display: flex; align-items: baseline; gap: 6px; flex-wrap: wrap; font-size: 12px; }
.advice-lead { color: var(--text); font-weight: 600; margin-right: 6px; }
.advice-chain { color: var(--text-2, var(--muted)); }
.advice-code { font-size: 11px; color: var(--muted); }
.accept-form { display: inline-flex; gap: 6px; align-items: baseline; }
.accept-reason { font-size: 12px; min-width: 260px; }
.accept-start { align-self: flex-start; }
.btn-link { background: none; border: none; color: var(--accent-strong); cursor: pointer; font-size: 12px; padding: 0; }
.btn-link:disabled { color: var(--muted); cursor: default; }
</style>
