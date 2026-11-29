<script setup lang="ts">
/**
 * Add accounts to one group: found by name or address, chosen, previewed — what they gain through the
 * group — and then added as one batch.
 */
import { computed, ref } from 'vue'
import type { AccountName } from '../../../domain/schemas/access'
import type { Group } from '../../../domain/schemas/accessAdministration'
import type { NameOf } from '../../../domain/identityChangeRecords'
import type { IdentityChange } from '../../../adapters/http/adminAccessClient'
import { dayToSeconds } from '../../../domain/posixTime'
import ConfirmDialog from '../ConfirmDialog.vue'
import PreviewedChangeDialog from './PreviewedChangeDialog.vue'

const props = defineProps<{ group: Group, accounts: readonly AccountName[], nameOf: NameOf }>()
const emit = defineEmits<{ done: [made: number], cancel: [] }>()

const q = ref('')
const chosen = ref<string[]>([])
const until = ref('')
const previewing = ref(false)
const members = computed(() => new Set(props.group.members.map((member) => member.account_id)))
const found = computed(() => {
  const typed = q.value.trim().toLowerCase()
  return props.accounts
    .filter((account) => !members.value.has(account.id))
    .filter((account) => typed === '' || `${account.display_name ?? ''} ${account.login}`.toLowerCase().includes(typed))
    .slice(0, 30)
})
const changes = computed<IdentityChange[]>(() => chosen.value.map((accountId) => ({
  kind: 'add_member', group_id: props.group.id, account_id: accountId,
  expires_at: until.value === '' ? null : dayToSeconds(until.value),
})))
</script>

<template>
  <ConfirmDialog
    v-if="!previewing"
    :title="`Add members to ${group.name}`"
    confirm-label="Preview"
    :blocked="chosen.length === 0"
    @cancel="emit('cancel')"
    @confirm="previewing = true"
  >
    <input
      v-model="q"
      class="input"
      type="search"
      placeholder="Name or e-mail"
      aria-label="Find an account"
    >
    <div class="members-pick">
      <label
        v-for="account in found"
        :key="account.id"
        class="check"
      >
        <input
          v-model="chosen"
          type="checkbox"
          :value="account.id"
        >
        {{ account.display_name ?? account.login }} <span class="muted">{{ account.login }}</span>
      </label>
      <p
        v-if="found.length === 0"
        class="muted"
      >
        No account matches.
      </p>
    </div>
    <label class="field">
      <span>Until (optional)</span>
      <input
        v-model="until"
        type="date"
      >
    </label>
  </ConfirmDialog>
  <PreviewedChangeDialog
    v-else
    :title="`Add ${chosen.length} to ${group.name}`"
    confirm-label="Add"
    :changes="changes"
    :name-of="nameOf"
    @cancel="previewing = false"
    @done="emit('done', $event)"
  />
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.members-pick { display: flex; flex-direction: column; gap: 4px; max-height: 220px; overflow-y: auto; }
</style>
