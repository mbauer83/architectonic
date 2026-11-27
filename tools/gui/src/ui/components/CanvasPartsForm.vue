<script setup lang="ts">
/**
 * Choosing which parts something covers ("Note over…" from a stem, SQ-25): the parts as checkboxes, those it should
 * cover checked to begin with; *Keep* (`Enter`) once one is checked, `Esc` or *Cancel* closes. Names no type: the
 * choice is the registered canvas's (`domain/canvasMenu.ts`).
 */
import { nextTick, onMounted, ref } from 'vue'
import type { PartsChoice } from '../../domain/canvasMenu'
import CanvasPartChecks from './CanvasPartChecks.vue'

const props = defineProps<{ choice: PartsChoice }>()
const emit = defineEmits<{ keep: [parts: readonly string[]]; close: [] }>()

const checked = ref<readonly string[]>(props.choice.parts.filter((one) => one.checked).map((one) => one.id))
const form = ref<HTMLFormElement | null>(null)
onMounted(async () => {
  await nextTick()
  form.value?.querySelector<HTMLButtonElement>('button[type="submit"]')?.focus()
})
/** The checked parts, in the order the form lists them. */
const keep = () => {
  const parts = props.choice.parts.map((one) => one.id).filter((id) => checked.value.includes(id))
  if (parts.length) emit('keep', parts)
}
</script>

<template>
  <form
    ref="form"
    class="cp-form"
    data-testid="canvas-parts-choice"
    @submit.prevent="keep"
    @keydown.esc.stop="emit('close')"
  >
    <h3 class="cp-title">
      {{ choice.title }}
    </h3>
    <CanvasPartChecks
      v-model="checked"
      :legend="choice.partsLabel"
      :parts="choice.parts"
    />
    <div class="cp-row-end">
      <button
        type="button"
        class="cp-btn"
        @click="emit('close')"
      >
        Cancel
      </button>
      <button
        type="submit"
        class="cp-btn cp-btn--primary"
        :disabled="checked.length === 0"
      >
        Keep <kbd>↵</kbd>
      </button>
    </div>
  </form>
</template>
