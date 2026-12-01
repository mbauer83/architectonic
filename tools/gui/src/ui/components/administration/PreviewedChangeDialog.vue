<script setup lang="ts">
/**
 * One administrative act, previewed before it is made: the batch of `changes` is asked with
 * `?preview=true`, its effect shown, and made as one transaction only on confirmation. A refusal —
 * the last active system administrator, a group of a place the caller does not administer — is shown in
 * the dialog and nothing is made.
 */
import { onMounted, ref } from 'vue'
import { refusalMessage } from '../../../adapters/http/accessClient'
import { makeChanges, type IdentityChange } from '../../../adapters/http/adminAccessClient'
import type { ChangesMade, IdentityChangePreview } from '../../../domain/schemas/accessAdministration'
import type { NameOf } from '../../../domain/identityChangeRecords'
import ConfirmDialog from '../ConfirmDialog.vue'
import ChangePreview from './ChangePreview.vue'

const props = withDefaults(defineProps<{
  title: string
  confirmLabel: string
  changes: readonly IdentityChange[]
  nameOf: (id: string, created: ChangesMade['created']) => string
  destructive?: boolean
}>(), { destructive: false })
/** `done` carries the count and the whole answer: its batch, and the id of each account it made by its ref. */
const emit = defineEmits<{ done: [made: number, answer: ChangesMade], cancel: [] }>()

const NOTHING: IdentityChangePreview = { digest: '', gained: [], gained_total: 0, lost: [], lost_total: 0 }
const preview = ref<ChangesMade | null>(null)
const refusal = ref<string | null>(null)
const busy = ref(false)
const nameInPreview: NameOf = (id) => props.nameOf(id, preview.value?.created ?? {})

const refused = (error: unknown): string =>
  refusalMessage(error)

onMounted(async () => {
  try {
    preview.value = await makeChanges(props.changes, true)
  } catch (error) {
    refusal.value = refused(error)
  }
})

const confirm = async (): Promise<void> => {
  busy.value = true
  try {
    const answer = await makeChanges(props.changes)
    emit('done', answer.made, answer)
  } catch (error) {
    refusal.value = refused(error)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <ConfirmDialog
    :title="title"
    :confirm-label="confirmLabel"
    :destructive="destructive"
    :blocked="refusal !== null || preview === null"
    :busy="busy"
    @cancel="emit('cancel')"
    @confirm="confirm"
  >
    <slot />
    <p
      v-if="refusal"
      class="refusal"
      role="alert"
      data-testid="change-refused"
    >
      {{ refusal }}
    </p>
    <ChangePreview
      v-else-if="preview"
      :preview="preview.would_change ?? NOTHING"
      :name-of="nameInPreview"
    />
    <p v-else>
      Previewing…
    </p>
  </ConfirmDialog>
</template>

<style scoped>
.refusal { color: var(--danger-strong); font-size: 13px; margin: 0; }
</style>
