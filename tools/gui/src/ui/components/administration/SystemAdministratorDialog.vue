<script setup lang="ts">
/**
 * Giving or taking the system administrator role, previewed: the account change is asked with
 * `?preview=true`, what it would change is shown with what the role means, and it is made only on
 * confirmation. Taking it from the last active system administrator is refused by the server, and the
 * refusal is shown here.
 */
import { computed, onMounted, ref } from 'vue'
import { refusalMessage } from '../../../adapters/http/accessClient'
import { updateAccount } from '../../../adapters/http/adminAccessClient'
import type { Account, IdentityChangePreview } from '../../../domain/schemas/accessAdministration'
import type { NameOf } from '../../../domain/identityChangeRecords'
import ConfirmDialog from '../ConfirmDialog.vue'
import ChangePreview from './ChangePreview.vue'

const props = defineProps<{
  account: Account
  /** The role is given, or taken away. */
  change: 'give' | 'take'
  /** The account is the caller's own. */
  own: boolean
  nameOf: NameOf
}>()
const emit = defineEmits<{ done: [], cancel: [] }>()

const preview = ref<IdentityChangePreview | null>(null)
const refusal = ref<string | null>(null)
const busy = ref(false)
const giving = computed(() => props.change === 'give')
const name = computed(() => props.account.display_name ?? props.account.login ?? props.account.id)
const confirmLabel = computed(() => {
  if (giving.value) return 'Make system administrator'
  return props.own ? 'Remove my system administrator role' : 'Remove system administrator role'
})
const title = computed(() => {
  if (giving.value) return `Make ${name.value} a system administrator?`
  return props.own ? 'Remove your system administrator role?' : `Remove ${name.value}'s system administrator role?`
})

onMounted(async () => {
  try {
    preview.value = await updateAccount(props.account.id, { system_administrator: giving.value }, true)
      ?? { digest: '', gained: [], gained_total: 0, lost: [], lost_total: 0 }
  } catch (error) {
    refusal.value = refusalMessage(error)
  }
})
const confirm = async (): Promise<void> => {
  busy.value = true
  try {
    await updateAccount(props.account.id, { system_administrator: giving.value })
    emit('done')
  } catch (error) {
    refusal.value = refusalMessage(error)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <ConfirmDialog
    :title="title"
    :confirm-label="confirmLabel"
    :destructive="!giving"
    :blocked="refusal !== null || preview === null"
    :busy="busy"
    @cancel="emit('cancel')"
    @confirm="confirm"
  >
    <p v-if="giving">
      They reach everything in every engagement and administer the deployment: accounts, policies, the log.
    </p>
    <p v-else>
      {{ own ? 'You' : 'They' }} keep only the roles given in engagements.
    </p>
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
      :preview="preview"
      :name-of="nameOf"
    />
  </ConfirmDialog>
</template>

<style scoped>
.refusal { color: var(--danger-strong); font-size: 13px; margin: 0; }
</style>
