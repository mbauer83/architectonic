<script setup lang="ts">
/**
 * A deletion that takes other things with it, counted first (CC-B10, sketch 00·6 `00-06-cascade`): what goes and
 * why, listed; what stays; Cancel and one red button named after the count. Cancel holds the focus when more than
 * one thing goes, so `Enter` on arrival deletes nothing then; `Esc` cancels.
 */
import { nextTick, onMounted, ref } from 'vue'
import type { Confirmation } from '../../domain/canvasMenu'

const props = defineProps<{ confirmation: Confirmation }>()
const emit = defineEmits<{ confirm: []; cancel: [] }>()
const cancel = ref<HTMLButtonElement | null>(null)
const action = ref<HTMLButtonElement | null>(null)

onMounted(async () => {
  await nextTick()
  ;(props.confirmation.items.length > 1 ? cancel.value : action.value)?.focus()
})
const key = (event: KeyboardEvent) => {
  if (event.key !== 'Escape') return
  event.stopPropagation()
  emit('cancel')
}
</script>

<template>
  <div
    class="counted"
    role="alertdialog"
    :aria-label="confirmation.title"
    data-testid="canvas-counted-deletion"
    @keydown="key"
  >
    <h3>{{ confirmation.title }}</h3>
    <p>{{ confirmation.lead }}</p>
    <ul>
      <li
        v-for="item in confirmation.items"
        :key="item"
      >
        {{ item }}
      </li>
    </ul>
    <p
      v-if="confirmation.remains"
      class="counted__remains"
    >
      {{ confirmation.remains }}
    </p>
    <div class="counted__row">
      <button
        ref="cancel"
        type="button"
        @click="emit('cancel')"
      >
        Cancel
      </button>
      <button
        ref="action"
        type="button"
        class="danger"
        data-testid="counted-deletion-confirm"
        @click="emit('confirm')"
      >
        {{ confirmation.action }}
      </button>
    </div>
  </div>
</template>

<style scoped>
.counted { width: 420px; max-width: calc(100vw - 32px); padding: 14px 16px; border: 1px solid var(--border);
  border-radius: 10px; background: var(--surface); box-shadow: 0 12px 32px rgba(0, 0, 0, .2); font-size: 13px; }
.counted h3 { margin: 0 0 8px; font-size: 15px; }
.counted p { margin: 0 0 6px; }
.counted ul { margin: 0 0 8px; padding-left: 18px; max-height: 180px; overflow-y: auto; }
.counted__remains { color: var(--text-muted); }
.counted__row { display: flex; gap: 8px; justify-content: flex-end; margin-top: 10px; }
.counted__row button { padding: 5px 12px; border: 1px solid var(--border); border-radius: 6px; background: none;
  color: inherit; font: inherit; cursor: pointer; }
.counted__row button.danger { background: var(--danger, #b91c1c); border-color: var(--danger, #b91c1c); color: #fff; }
</style>
