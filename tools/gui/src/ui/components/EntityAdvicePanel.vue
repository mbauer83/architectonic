<script setup lang="ts">
/**
 * The advice about one element, as loud as its status says and no louder — and short until asked.
 *
 * `marker` (a draft): a small count that opens to the kinds. `listed` (an active element): the kinds
 * under a heading. Either way the kinds are listed by `AdviceKindList`, one summary line each that opens
 * to that kind's items in words, as a promotion's dry run lists them too.
 *
 * An acknowledgement is per code, so it is made once per kind, from the opened kind: accepted with a
 * short reason, an advice is shown as "Accepted: …" in its place; withdrawing the acceptance lets it
 * speak again. The panel writes nothing itself: it emits the acknowledgement set to store, and the
 * page saves it through the ordinary entity edit.
 */

import { computed, ref } from 'vue'
import type { EntityAdvice } from '../../domain/schemas/entities'
import AdviceKindList from './AdviceKindList.vue'
import { type AcceptedAdviceEntry, acknowledging, adviceCountLabel, hasAReason, withdrawing } from './entityAdvice'

const props = defineProps<{ advice: EntityAdvice; busy?: boolean }>()
const emit = defineEmits<{ acknowledge: [entries: AcceptedAdviceEntry[]] }>()

const label = computed(() => adviceCountLabel(props.advice.open.length))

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
      <AdviceKindList
        :kinds="advice.kinds"
        :open="advice.open"
      >
        <template #kind="{ code }">
          <form
            v-if="drafting === code"
            class="accept-form"
            @submit.prevent="accept(code)"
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
            @click="startAccepting(code)"
          >
            Accept… <code class="advice-code">{{ code }}</code>
          </button>
        </template>
      </AdviceKindList>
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
.accepted-items {
  list-style: none; display: flex; flex-direction: column; gap: 4px; padding: 0; margin: 0;
}
.advice-card .advice-kinds { flex: 1 1 auto; }
.advice-marker .advice-kinds { margin-top: 6px; }
.accepted-item { display: flex; align-items: baseline; gap: 6px; flex-wrap: wrap; font-size: 12px; }
.advice-code { font-size: 11px; color: var(--muted); }
.accept-form { display: inline-flex; gap: 6px; align-items: baseline; }
.accept-reason { font-size: 12px; min-width: 260px; }
.accept-start { align-self: flex-start; }
.btn-link { background: none; border: none; color: var(--accent-strong); cursor: pointer; font-size: 12px; padding: 0; }
.btn-link:disabled { color: var(--muted); cursor: default; }
</style>
