<script setup lang="ts">
/**
 * One question before an act that cannot simply be taken back: what it is, what it ends, and two
 * buttons. *Cancel* has the focus, so Enter does nothing harmful; Escape and a click outside cancel;
 * the focus goes back to whatever opened the dialog.
 *
 * The caller says what is asked in the slot and names the act; it decides what happens on `confirm`.
 */
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import ActionButton from './ActionButton.vue'

const props = withDefaults(defineProps<{
  title: string
  confirmLabel: string
  /** The act removes or ends something: the confirming button reads as a warning. */
  destructive?: boolean
  /** The act cannot be made now; the confirming button is disabled. */
  blocked?: boolean
  /** The act is under way: the confirming button is disabled and says it is working (`ActionButton`). */
  busy?: boolean
}>(), { destructive: false, blocked: false, busy: false })

const emit = defineEmits<{ confirm: [], cancel: [] }>()

const cancelButton = ref<InstanceType<typeof ActionButton> | null>(null)
const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null

const onKey = (event: KeyboardEvent): void => {
  if (event.key === 'Escape') emit('cancel')
}

onMounted(async () => {
  document.addEventListener('keydown', onKey)
  await nextTick()
  ;(cancelButton.value?.$el as HTMLButtonElement | undefined)?.focus()
})
onBeforeUnmount(() => {
  document.removeEventListener('keydown', onKey)
  opener?.focus()
})
</script>

<template>
  <div
    class="dialog-backdrop"
    @click.self="emit('cancel')"
  >
    <div
      class="dialog"
      role="dialog"
      aria-modal="true"
      :aria-label="props.title"
    >
      <h2>{{ props.title }}</h2>
      <slot />
      <div class="actions dialog__actions">
        <ActionButton
          ref="cancelButton"
          @click="emit('cancel')"
        >
          Cancel
        </ActionButton>
        <ActionButton
          :variant="props.destructive ? 'danger' : 'primary'"
          :disabled="props.blocked"
          :busy="props.busy"
          @click="emit('confirm')"
        >
          {{ props.confirmLabel }}
        </ActionButton>
      </div>
    </div>
  </div>
</template>

<style scoped src="../styles/accessPages.css"></style>
<style scoped>
.dialog__actions { justify-content: flex-end; }
</style>
