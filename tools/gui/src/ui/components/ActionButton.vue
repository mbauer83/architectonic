<script setup lang="ts">
import { computed, useAttrs } from 'vue'
import { useCan } from '../composables/usePermissions'

/**
 * The application's button for an act, and how it says the act is under way: the one face (`.btn` and its
 * variants, from `buttons.css`) and the one busy state. While `busy`, the button is disabled, marked
 * `aria-busy`, and shows a turning ring and what is happening (`busyLabel`, "Working…" unless the caller names
 * the act) in place of its label, so a slow act never looks like a click that did nothing.
 *
 * A button that writes names its `operation`, and is offered as the permission answer allows it (`useCan`):
 * refused, it is disabled and its title is the reason — as `PermittedButton` offers a write button with a face of
 * its own.
 *
 * Everything else — test id, title, type, click — is the caller's, passed through.
 */
defineOptions({ inheritAttrs: false })
const props = withDefaults(defineProps<{
  /** How the act reads: the default face, the one main act of a place, or one that removes or ends something. */
  variant?: 'default' | 'primary' | 'danger'
  /** A smaller face, for a button inside a line of text. */
  small?: boolean
  /** The act is under way: the button is disabled and says so. */
  busy?: boolean
  /** What the button says while the act is under way. */
  busyLabel?: string
  disabled?: boolean
  /** The named operation the button does (`operation_catalog`), where it writes. */
  operation?: string
}>(), { variant: 'default', small: false, busy: false, busyLabel: 'Working…', disabled: false, operation: undefined })

const attrs = useAttrs()
// Asked only where the button names an operation: a button that writes nothing has no permission to ask after.
const may = props.operation === undefined ? null : useCan(() => props.operation ?? '')
const refusal = computed(() => {
  const answer = may?.value
  return answer !== undefined && !answer.allowed ? answer.reason : undefined
})
const title = computed(() => refusal.value ?? (typeof attrs.title === 'string' ? attrs.title : undefined))

const face = computed(() => ({
  'btn--primary': props.variant === 'primary',
  'btn--danger': props.variant === 'danger',
  'btn--small': props.small,
}))
</script>

<template>
  <button
    type="button"
    v-bind="attrs"
    class="btn"
    :class="face"
    :disabled="props.disabled || props.busy || refusal !== undefined"
    :aria-busy="props.busy || undefined"
    :title="title"
  >
    <template v-if="props.busy">
      <span
        class="btn__spinner"
        aria-hidden="true"
      /><span aria-live="polite">{{ props.busyLabel }}</span>
    </template>
    <slot v-else />
  </button>
</template>

<style scoped>
.btn { display: inline-flex; align-items: center; gap: 6px; }
.btn[aria-busy='true'] { cursor: progress; }
/* Disabled because it is working, not because it may not be pressed: the words stay legible. */
.btn[aria-busy='true']:disabled { opacity: .85; }
.btn__spinner {
  width: 11px; height: 11px; border-radius: 50%; border: 2px solid currentColor; border-top-color: transparent;
  animation: btn-turn 0.8s linear infinite; flex: none;
}
@keyframes btn-turn { to { transform: rotate(360deg); } }
/* Under reduced motion the words say it; the ring stays still. */
@media (prefers-reduced-motion: reduce) { .btn__spinner { animation: none; } }
</style>
