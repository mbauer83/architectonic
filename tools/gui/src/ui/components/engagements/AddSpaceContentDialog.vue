<script setup lang="ts">
/**
 * Adding content to a space: an engagement, then one of its content groups — or the whole engagement.
 * A group already in another space is refused, and nothing changes; the refusal says which space holds
 * it, from the server's `space_member_placed` details.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { AccessRefused } from '../../../adapters/http/accessClient'
import { contentGroupsOf, replaceSpaceMembers, type ContentGroup } from '../../../adapters/http/spacesClient'
import type { Space, SpaceMember } from '../../../domain/schemas/engagements'
import { kindName } from '../../../domain/accessGrid'
import { spaceMemberPlacedDetails, type SpaceMemberPlacedDetails } from '../../../domain/schemas/errors'
import ConfirmDialog from '../ConfirmDialog.vue'

const props = defineProps<{ space: Space, engagements: readonly string[] }>()
const emit = defineEmits<{ added: [], cancel: [] }>()

const engagement = ref(props.engagements[0] ?? '')
const groups = ref<readonly ContentGroup[]>([])
const chosen = ref('whole')
const failure = ref<string | null>(null)
const busy = ref(false)

const load = async (): Promise<void> => {
  groups.value = []
  chosen.value = 'whole'
  if (engagement.value === '') return
  try {
    groups.value = await contentGroupsOf(engagement.value)
  } catch (error) {
    failure.value = error instanceof AccessRefused ? error.message : 'The server could not be reached.'
  }
}
watch(engagement, load)
onMounted(load)

const member = computed<SpaceMember>(() => {
  const group = groups.value.find((candidate) => `${candidate.kind}:${candidate.group}` === chosen.value)
  return group === undefined
    ? { engagement: engagement.value, kind: null, group: null }
    : { engagement: engagement.value, kind: group.kind, group: group.group }
})

/** Each group the server says another space holds, and that space, in one sentence. */
const heldWords = (details: SpaceMemberPlacedDetails): string => details.held
  .map((held) => `${held.group} (${kindName(held.kind).toLowerCase()} of ${held.engagement}) is already in the space ${held.space}.`)
  .join(' ')

const add = async (): Promise<void> => {
  busy.value = true
  failure.value = null
  try {
    await replaceSpaceMembers(props.space.id, [...props.space.members, member.value])
    emit('added')
  } catch (error) {
    const placed = error instanceof AccessRefused && error.body !== null ? spaceMemberPlacedDetails(error.body) : null
    if (placed !== null) failure.value = heldWords(placed)
    else failure.value = error instanceof AccessRefused ? error.message : 'The server could not be reached.'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <ConfirmDialog
    :title="`Add content to ${space.name}`"
    confirm-label="Add"
    :blocked="engagement === ''"
    :busy="busy"
    @cancel="emit('cancel')"
    @confirm="add"
  >
    <label class="field">
      <span>Engagement</span>
      <select v-model="engagement">
        <option
          v-for="name in engagements"
          :key="name"
          :value="name"
        >
          {{ name }}
        </option>
      </select>
    </label>
    <div
      class="pick"
      data-testid="space-content-picker"
    >
      <label class="check"><input
        v-model="chosen"
        type="radio"
        value="whole"
      > The whole of {{ engagement }}</label>
      <label
        v-for="group in groups"
        :key="`${group.kind}:${group.group}`"
        class="check pick__group"
      ><input
        v-model="chosen"
        type="radio"
        :value="`${group.kind}:${group.group}`"
      > {{ group.name }} <span class="muted">· {{ kindName(group.kind) }}</span></label>
    </div>
    <p
      v-if="failure"
      class="field-error"
      role="alert"
      data-testid="space-refused"
    >
      {{ failure }}
    </p>
  </ConfirmDialog>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.pick { display: flex; flex-direction: column; gap: 4px; max-height: 260px; overflow-y: auto; }
.pick__group { padding-left: 18px; }
</style>
