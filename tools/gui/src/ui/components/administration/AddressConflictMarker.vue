<script setup lang="ts">
import { computed } from 'vue'
import type { Account } from '../../../domain/schemas/accessAdministration'
import { shownWhen } from '../../../domain/posixTime'

const props = defineProps<{ conflict: NonNullable<Account['address_conflict']> }>()
const details = computed(() => {
  const { kept, provider, since } = props.conflict
  return `Kept address: ${kept ?? 'none'}. Provider address: ${provider}. Since ${shownWhen(since)} UTC.`
})
</script>

<template>
  <span class="address-conflict">
    <span
      class="chip"
      :title="details"
    >provider address conflict</span>
    <span>Mail to this account is held until the conflict clears.</span>
  </span>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.address-conflict { display: flex; flex-direction: column; align-items: flex-start; gap: 3px; margin: 4px 0; }
.address-conflict .chip { background: var(--warn-soft); color: var(--warn-text); border-color: var(--warn-border); }
.address-conflict > :last-child { color: var(--muted); font-size: 12px; }
</style>
