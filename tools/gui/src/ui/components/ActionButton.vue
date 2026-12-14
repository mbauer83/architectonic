<script setup lang="ts">
import { computed } from 'vue'

/**
 * The application's button for an act, and how it says the act is under way: the one face (`.btn` and its
 * variants, from the shared stylesheet) and the one busy state. While `busy`, the button is disabled, marked
 * `aria-busy`, and shows a turning ring and what is happening (`busyLabel`, "Working…" unless the caller names
 * the act) in place of its label, so a slow act never looks like a click that did nothing.
 *
 * Everything else — test id, title, click — is the caller's, passed through.
 */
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
}>(), { variant: 'default', small: false, busy: false, busyLabel: 'Working…', disabled: false })

const face = computed(() => ({
  'btn--primary': props.variant === 'primary',
  'btn--danger': props.variant === 'danger',
  'btn--small': props.small,
}))
</script>

<template>
  <button
    type="button"
    class="btn"
    :class="face"
    :disabled="props.disabled || props.busy"
    :aria-busy="props.busy || undefined"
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

<style scoped src="../styles/accessPages.css"></style>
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
