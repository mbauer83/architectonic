<script setup lang="ts">
/**
 * Detaching an engagement: first what ends with it — its spaces' parts, the groups that belong to it, the
 * roles given on it, the tokens that reach it — and then its name, typed, before anything is done.
 */
import { computed, onMounted, ref } from 'vue'
import { AccessRefused } from '../../../adapters/http/accessClient'
import { detachEngagement, previewDetach } from '../../../adapters/http/engagementsClient'
import type { EngagementDetachPreview } from '../../../domain/schemas/engagements'
import type { NameOf } from '../../../domain/identityChangeRecords'
import ConfirmDialog from '../ConfirmDialog.vue'
import GrantLine from '../GrantLine.vue'

const props = defineProps<{ name: string, nameOf: NameOf }>()
const emit = defineEmits<{ detached: [], cancel: [] }>()

const preview = ref<EngagementDetachPreview | null>(null)
const typed = ref('')
const failure = ref<string | null>(null)
const busy = ref(false)
const matches = computed(() => typed.value === props.name)
const said = (error: unknown): string => (error instanceof AccessRefused ? error.message : 'The server could not be reached.')

onMounted(async () => {
  try {
    preview.value = await previewDetach(props.name)
  } catch (error) {
    failure.value = said(error)
  }
})
const detach = async (): Promise<void> => {
  busy.value = true
  try {
    await detachEngagement(props.name, typed.value)
    emit('detached')
  } catch (error) {
    failure.value = said(error)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <ConfirmDialog
    :title="`Detach ${name}?`"
    confirm-label="Detach"
    destructive
    :blocked="preview === null || !matches"
    :busy="busy"
    @cancel="emit('cancel')"
    @confirm="detach"
  >
    <p
      v-if="failure"
      class="field-error"
      role="alert"
    >
      {{ failure }}
    </p>
    <div
      v-if="preview"
      class="detach"
      data-testid="detach-preview"
    >
      <p>It is no longer served here. Its repository is left as it is. What ends with it:</p>
      <ul>
        <li>{{ preview.spaces.length === 0 ? 'No space holds its content.' : `Its content in ${preview.spaces.join(', ')}.` }}</li>
        <li>
          {{ preview.groups.length === 0 ? 'No group belongs to it.' : `The groups ${preview.groups.map(nameOf).join(', ')}.` }}
        </li>
        <li>{{ preview.roles.length }} {{ preview.roles.length === 1 ? 'role' : 'roles' }} given on it:</li>
        <li
          v-for="grant in preview.roles"
          :key="`${grant.subject_kind}|${grant.subject_id}|${grant.role}|${grant.space}`"
          class="detach__role"
        >
          {{ nameOf(grant.subject_id) }}: <GrantLine :grant="grant" />
        </li>
        <li>{{ preview.tokens }} {{ preview.tokens === 1 ? 'token reaches' : 'tokens reach' }} it.</li>
      </ul>
      <label class="field">
        <span>Type {{ name }} to detach it</span>
        <input
          v-model="typed"
          autocomplete="off"
          :aria-label="`Type ${name} to detach it`"
        >
      </label>
    </div>
  </ConfirmDialog>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.detach { display: flex; flex-direction: column; gap: 8px; font-size: 13px; }
.detach ul { margin: 0; padding-left: 18px; }
.detach__role { list-style: none; margin-left: -18px; padding-left: 18px; color: var(--text-2); }
</style>
