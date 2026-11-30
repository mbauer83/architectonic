<script setup lang="ts">
/**
 * Choose who gets roles: an account or a group, found by name. Each group shows the place it belongs to;
 * one of another place is offered with one line saying who can give it a role here — the server gives it
 * only to someone who administers both places.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { listAccountNames, listGroups } from '../../../adapters/http/adminAccessClient'
import type { AccountName } from '../../../domain/schemas/access'
import type { Group } from '../../../domain/schemas/accessAdministration'
import { createDebouncer } from '../../lib/debounce'
import ConfirmDialog from '../ConfirmDialog.vue'

const props = defineProps<{ here: string }>()
const emit = defineEmits<{ chosen: [subject: { kind: 'account' | 'group', id: string }], cancel: [] }>()

const q = ref('')
const accounts = ref<readonly AccountName[]>([])
const groups = ref<readonly Group[]>([])
const picked = ref('')
const later = createDebouncer(250)

const find = async (): Promise<void> => {
  const typed = q.value.trim() || undefined
  const [names, found] = await Promise.allSettled([listAccountNames(typed), listGroups(typed)])
  accounts.value = names.status === 'fulfilled' ? names.value.slice(0, 20) : []
  groups.value = found.status === 'fulfilled' ? found.value.slice(0, 20) : []
}
watch(q, () => later(() => { void find() }))
onMounted(find)

const placeOf = (group: Group): string => (group.scope === 'deployment' ? 'the deployment' : group.engagement ?? '')
const elsewhere = (group: Group): boolean => group.scope === 'engagement' && group.engagement !== props.here
const subject = computed(() => {
  const [kind, id] = picked.value.split(':', 2)
  return kind === 'group' || kind === 'account' ? { kind, id: id ?? '' } as const : null
})
const choose = (): void => {
  if (subject.value !== null) emit('chosen', { ...subject.value })
}
</script>

<template>
  <ConfirmDialog
    title="Give roles to"
    confirm-label="Next"
    :blocked="subject === null"
    @cancel="emit('cancel')"
    @confirm="choose"
  >
    <input
      v-model="q"
      class="input"
      type="search"
      placeholder="Person or group"
      aria-label="Find a person or group"
    >
    <div
      class="pick"
      data-testid="subject-picker"
    >
      <label
        v-for="group in groups"
        :key="group.id"
        class="check pick__row"
      >
        <input
          v-model="picked"
          type="radio"
          :value="`group:${group.id}`"
        >
        <span>
          <strong>{{ group.name }}</strong>
          <span class="muted">group of {{ placeOf(group) }} · {{ group.members.length }}</span>
          <span
            v-if="elsewhere(group)"
            class="pick__note"
          >Only someone who administers both {{ placeOf(group) }} and {{ here }} can give it a role here.</span>
        </span>
      </label>
      <label
        v-for="account in accounts"
        :key="account.id"
        class="check pick__row"
      >
        <input
          v-model="picked"
          type="radio"
          :value="`account:${account.id}`"
        >
        <span>{{ account.display_name ?? account.login }} <span class="muted">{{ account.login }}</span></span>
      </label>
    </div>
  </ConfirmDialog>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.pick { display: flex; flex-direction: column; gap: 4px; max-height: 260px; overflow-y: auto; }
.pick__row { align-items: flex-start; }
.pick__note { display: block; font-size: 12px; color: var(--warn-text); }
</style>
