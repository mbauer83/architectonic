<script setup lang="ts">
import type { ToastAction } from '../keys'

interface Toast {
  id: number
  message: string
  type: 'info' | 'warn' | 'error'
  action?: ToastAction
}

defineProps<{
  toasts: Toast[]
}>()
const emit = defineEmits<{ close: [id: number] }>()

/** A toast's action runs once and closes it. */
const act = (toast: Toast) => {
  toast.action?.run()
  emit('close', toast.id)
}
</script>

<template>
  <div class="toast-stack">
    <div
      v-for="toast in toasts"
      :key="toast.id"
      class="toast"
      :class="`toast--${toast.type}`"
      role="status"
    >
      {{ toast.message }}
      <button
        v-if="toast.action"
        type="button"
        class="toast-action"
        @click="act(toast)"
      >
        {{ toast.action.label }}
      </button>
      <span
        v-if="toast.action"
        class="sr-only"
      > {{ toast.action.label }} available.</span>
    </div>
  </div>
</template>

<style scoped>
/* What a screen reader hears beside the action: "Field status deleted. Undo available." (CC-B9). */
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }

.toast-stack {
  position: fixed;
  bottom: 24px;
  right: 24px;
  z-index: 1000;
  display: flex;
  flex-direction: column;
  gap: 12px;
  pointer-events: none;
}

.toast {
  padding: 12px 16px;
  border-radius: 6px;
  font-size: 13px;
  line-height: 1.5;
  max-width: 360px;
  pointer-events: auto;
  animation: slideIn 0.3s ease-out;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
}

.toast--info {
  background: var(--soft);
  color: var(--text-2);
  border-left: 3px solid var(--accent);
}

.toast--warn {
  background: var(--warn-soft);
  color: var(--warn-text);
  border-left: 3px solid var(--warn);
}

.toast--error {
  background: var(--danger-soft);
  color: var(--danger-strong);
  border-left: 3px solid var(--danger);
}

.toast-action {
  margin-left: 10px;
  border: 1px solid currentColor;
  background: transparent;
  color: inherit;
  border-radius: 4px;
  padding: 1px 8px;
  font: inherit;
  font-weight: 600;
  cursor: pointer;
}

/* A reader who asked for less motion still sees the toast arrive, without the travel. */
@media (prefers-reduced-motion: reduce) {
  .toast { animation: none; }
}
@keyframes slideIn {
  from {
    transform: translateX(400px);
    opacity: 0;
  }
  to {
    transform: translateX(0);
    opacity: 1;
  }
}
</style>
