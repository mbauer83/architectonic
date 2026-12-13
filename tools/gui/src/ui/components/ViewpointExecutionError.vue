<script setup lang="ts">
/**
 * A distinct, actionable error state for a failed viewpoint execution — never a phantom
 * empty result. Renders the published error envelope when the failure carried one, falling
 * back to the flat message for anything else (a network error, an unrecognized code).
 */
import { computed } from 'vue'
import type { ErrorBody } from '../../domain/schemas/errors'
import { executionErrorDisplay } from '../lib/viewpointExecutionErrorText'

/** `narrowing`: how this page's own controls narrow the execution, when they are not the query's criteria. */
const props = defineProps<{ typedError: ErrorBody | null; fallbackMessage: string; narrowing?: string }>()
const emit = defineEmits<{ retry: [] }>()

const display = computed(() => (props.typedError ? executionErrorDisplay(props.typedError, props.narrowing) : null))
</script>

<template>
  <div class="exec-error">
    <p class="exec-error-title">
      {{ display?.title ?? 'Execution failed' }}
    </p>
    <p class="exec-error-detail">
      {{ display?.detail ?? fallbackMessage }}
    </p>
    <button
      type="button"
      class="retry-btn"
      @click="emit('retry')"
    >
      ↻ Retry
    </button>
  </div>
</template>

<style scoped>
.exec-error {
  color: var(--danger-strong); background: var(--danger-soft); padding: 10px 14px; border-radius: 8px; margin: 8px 0; }
.exec-error-title { font-weight: 700; margin: 0 0 4px; font-size: 13px; }
.exec-error-detail { margin: 0 0 8px; font-size: 12.5px; }
.retry-btn { appearance: none; border: 1px solid var(--danger-strong); border-radius: 6px; background: var(--surface); color: var(--danger-strong); font-size: 12px; padding: 3px 10px; cursor: pointer; }
.retry-btn:hover { background: var(--danger-soft); }
</style>
