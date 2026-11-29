<script setup lang="ts" generic="Row extends ListedToken">
/**
 * The one table of personal access tokens: a user's own list and the deployment's list of every token
 * show the same rows, so a token reads the same wherever it is seen.
 *
 * A token used from a new address carries the flag, with *That was me* and *Revoke* for its owner. A
 * token that stopped working stays listed, greyed, with *Create a replacement*. Which of those a row
 * offers is the host's: it passes the handlers it supports, and a row offers only those.
 */
import { computed } from 'vue'
import DataTable from '../DataTable.vue'
import type { DataTableColumn } from '../DataTable.types'
import { tokenPlaces, tokenReach, tokenState, type TokenStanding } from '../../../domain/accessTokens'
import { shownDay, shownWhen } from '../../../domain/posixTime'

/** What the table reads of a token; the owner fields only on the deployment's list. */
export interface ListedToken extends TokenStanding, Record<string, unknown> {
  readonly id: string
  readonly name: string
  readonly created_at: number
  readonly last_used_at: number | null
  readonly last_address: string | null
  readonly used_from_a_new_address: boolean
  readonly addresses: readonly { readonly address: string, readonly first_seen_at: number, readonly flagged: boolean }[]
  readonly owner_login?: string | null
}

const props = defineProps<{
  tokens: readonly Row[]
  now: number
  /** Name each token's owner: the deployment's list. */
  showOwner?: boolean
  /** Rows chosen for an act on several; a host without one offers no choosing. */
  chosen?: ReadonlySet<string>
  onRevoke?: (token: Row) => void
  onSeen?: (token: Row) => void
  onReplace?: (token: Row) => void
}>()
const emit = defineEmits<{ choose: [id: string, chosen: boolean] }>()

const columns = computed<DataTableColumn[]>(() => [
  ...(props.chosen ? [{ key: 'choose', label: '', minWidth: '28px' }] : []),
  { key: 'name', label: 'Name' },
  ...(props.showOwner ? [{ key: 'owner_login', label: 'Owner' }] : []),
  { key: 'reach', label: 'Reaches · may' },
  { key: 'expires_at', label: 'Expires' },
  { key: 'last_used_at', label: 'Last used' },
  { key: 'last_address', label: 'From' },
  { key: 'actions', label: '' },
])

const ended = (token: Row): boolean => tokenState(token, props.now) !== 'active'
const expiry = (token: Row): string => {
  const state = tokenState(token, props.now)
  if (state === 'revoked') return `revoked ${shownDay(token.revoked_at)}`
  return state === 'expired' ? `expired ${shownDay(token.expires_at)}` : shownDay(token.expires_at)
}
const flagged = (token: Row) => token.addresses.filter((address) => address.flagged)
</script>

<template>
  <div class="card token-table">
    <DataTable
      :columns="columns"
      :rows="tokens"
      row-key="id"
      :row-class="(row: Row) => (ended(row) ? 'token-table__ended' : undefined)"
      empty-message="No tokens."
    >
      <template #choose="{ row }">
        <input
          type="checkbox"
          :aria-label="`Choose ${row.name}`"
          :checked="chosen?.has(row.id)"
          :disabled="ended(row)"
          @change="emit('choose', row.id, ($event.target as HTMLInputElement).checked)"
        >
      </template>
      <template #name="{ row }">
        {{ row.name }}
        <span class="token-table__sub">made {{ shownDay(row.created_at) }}</span>
      </template>
      <template #owner_login="{ row }">
        {{ row.owner_login ?? 'Removed account' }}
      </template>
      <template #reach="{ row }">
        {{ tokenPlaces(row) }} · {{ tokenReach(row) }}
      </template>
      <template #expires_at="{ row }">
        {{ expiry(row) }}
      </template>
      <template #last_used_at="{ row }">
        {{ shownWhen(row.last_used_at) }}
      </template>
      <template #last_address="{ row }">
        <code>{{ row.last_address ?? '—' }}</code>
        <span
          v-if="row.used_from_a_new_address && !ended(row)"
          class="token-table__flag"
          data-testid="new-address-flag"
        >new address</span>
        <span
          v-for="address in (ended(row) ? [] : flagged(row))"
          :key="address.address"
          class="token-table__sub"
        >
          {{ address.address }}, {{ shownWhen(address.first_seen_at) }}
          <template v-if="onSeen">
            · <button
              type="button"
              class="btn btn--link"
              @click="onSeen(row)"
            >That was me</button>
          </template>
        </span>
      </template>
      <template #actions="{ row }">
        <button
          v-if="!ended(row) && onRevoke"
          type="button"
          class="btn btn--small"
          @click="onRevoke(row)"
        >
          Revoke
        </button>
        <button
          v-else-if="ended(row) && onReplace"
          type="button"
          class="btn btn--small"
          @click="onReplace(row)"
        >
          Create a replacement
        </button>
      </template>
    </DataTable>
  </div>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.token-table { padding: 0; overflow: hidden; }
.token-table__sub { display: block; font-size: 12px; color: var(--muted); }
.token-table__flag {
  margin-left: 6px; padding: 0 6px; border-radius: 4px; font-size: 12px; font-weight: 600;
  background: var(--warn-soft); color: var(--warn-text); border: 1px solid var(--warn-border);
}
:deep(.token-table__ended) td { color: var(--faint); }
</style>
