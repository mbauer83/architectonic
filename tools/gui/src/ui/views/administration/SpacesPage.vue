<script setup lang="ts">
/**
 * Deployment › Spaces: content of the deployment's engagements that roles are given on as one place —
 * each space with what it holds, by engagement. System administrators make them and choose what they
 * hold; a content group is in one space at most.
 */
import { computed, inject, onMounted, ref } from 'vue'
import { AccessRefused } from '../../../adapters/http/accessClient'
import { listEngagements } from '../../../adapters/http/engagementsClient'
import { createSpace, deleteSpace, listSpaces, replaceSpaceMembers } from '../../../adapters/http/spacesClient'
import type { Space, SpaceMember } from '../../../domain/schemas/engagements'
import { kindName } from '../../../domain/accessGrid'
import { toastKey } from '../../keys'
import ConfirmDialog from '../../components/ConfirmDialog.vue'
import AddSpaceContentDialog from '../../components/engagements/AddSpaceContentDialog.vue'

const toast = inject(toastKey, () => undefined)
const spaces = ref<readonly Space[]>([])
const engagements = ref<readonly string[]>([])
const failure = ref<string | null>(null)
const openId = ref<string | null>(null)
type Act = 'new' | 'add' | 'delete' | null
const act = ref<Act>(null)
const newName = ref('')
const newDescription = ref('')
const newFailure = ref<string | null>(null)

const opened = computed(() => spaces.value.find((space) => space.id === openId.value) ?? null)
const memberWords = (member: SpaceMember): string =>
  (member.group === null ? `all of ${member.engagement}` : `${member.group} · ${kindName(member.kind ?? '')} · ${member.engagement}`)
const said = (error: unknown): string => (error instanceof AccessRefused ? error.message : 'The server could not be reached.')

const load = async (): Promise<void> => {
  try {
    spaces.value = await listSpaces()
  } catch (error) {
    failure.value = said(error)
  }
}
const attempt = async (work: () => Promise<void>): Promise<void> => {
  failure.value = null
  try {
    await work()
  } catch (error) {
    failure.value = said(error)
  }
  await load()
}
/** A refused name stays in the dialog, on its field; only a space made closes it. */
const make = async (): Promise<void> => {
  newFailure.value = null
  try {
    const made = await createSpace(newName.value.trim(), newDescription.value.trim())
    act.value = null
    newName.value = ''
    newDescription.value = ''
    openId.value = made.id
    await load()
  } catch (error) {
    newFailure.value = said(error)
  }
}
const removeMember = (space: Space, index: number) => attempt(async () => {
  await replaceSpaceMembers(space.id, space.members.filter((_, at) => at !== index))
})
const remove = (space: Space) => attempt(async () => {
  act.value = null
  await deleteSpace(space.id)
  openId.value = null
  toast(`${space.name} is deleted.`)
})

onMounted(async () => {
  await load()
  engagements.value = (await listEngagements().catch(() => [])).map((engagement) => engagement.name)
})
</script>

<template>
  <div class="spaces">
    <div class="actions spaces__head">
      <h1 class="page-title">
        Spaces
      </h1>
      <button
        type="button"
        class="btn btn--primary"
        @click="act = 'new'"
      >
        New space
      </button>
    </div>
    <p
      v-if="failure"
      class="notice notice--danger"
      role="alert"
    >
      {{ failure }}
    </p>
    <div class="spaces__body">
      <ul
        class="card spaces__list"
        data-testid="spaces"
      >
        <li v-if="spaces.length === 0">
          No spaces yet.
        </li>
        <li
          v-for="space in spaces"
          :key="space.id"
        >
          <button
            type="button"
            class="spaces__row"
            :class="{ 'spaces__row--open': space.id === openId }"
            @click="openId = space.id"
          >
            <strong>{{ space.name }}</strong>
            <span class="muted">{{ space.members.length === 0 ? 'holds nothing yet'
              : space.members.map(memberWords).join('; ') }}</span>
          </button>
        </li>
      </ul>
      <aside
        v-if="opened"
        class="card spaces__detail"
        data-testid="space-detail"
      >
        <h2>{{ opened.name }}</h2>
        <p class="muted">
          {{ opened.description || 'No description.' }} · {{ opened.roles_assigned }} roles given on it
        </p>
        <p
          v-for="(member, index) in opened.members"
          :key="index"
          class="spaces__member"
        >
          {{ memberWords(member) }}
          <button
            type="button"
            class="btn btn--small"
            @click="removeMember(opened, index)"
          >
            Remove
          </button>
        </p>
        <div class="actions">
          <button
            type="button"
            class="btn btn--small"
            @click="act = 'add'"
          >
            + Add content
          </button>
          <button
            type="button"
            class="btn btn--small btn--danger"
            @click="act = 'delete'"
          >
            Delete space…
          </button>
        </div>
      </aside>
    </div>
    <ConfirmDialog
      v-if="act === 'new'"
      title="New space"
      confirm-label="Make space"
      :blocked="newName.trim() === ''"
      @cancel="act = null"
      @confirm="make"
    >
      <label class="field">
        <span>Name</span>
        <input
          v-model="newName"
          :aria-invalid="newFailure !== null"
        >
        <span class="field-hint">Lower-case letters, digits, dots, dashes and underscores.</span>
        <span
          v-if="newFailure"
          class="field-error"
          role="alert"
        >{{ newFailure }}</span>
      </label>
      <label class="field"><span>Description</span><input v-model="newDescription"></label>
    </ConfirmDialog>
    <AddSpaceContentDialog
      v-if="act === 'add' && opened"
      :space="opened"
      :engagements="engagements"
      @cancel="act = null"
      @added="act = null; load()"
    />
    <ConfirmDialog
      v-if="act === 'delete' && opened"
      :title="`Delete ${opened.name}?`"
      confirm-label="Delete space"
      destructive
      @cancel="act = null"
      @confirm="remove(opened)"
    >
      <p>The {{ opened.roles_assigned }} roles given on it end; its content stays where it is.</p>
    </ConfirmDialog>
  </div>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.spaces { display: flex; flex-direction: column; gap: 10px; }
.spaces__head { justify-content: space-between; }
.spaces__body { display: grid; grid-template-columns: minmax(0, 1fr) minmax(280px, 380px); gap: 16px; align-items: start; }
.spaces__list { list-style: none; margin: 0; padding: 0; }
.spaces__list > li { border-bottom: 1px solid var(--hair); font-size: 13px; }
.spaces__list > li:last-child { border-bottom: 0; }
.spaces__list > li:not(:has(button)) { padding: 10px 16px; }
.spaces__row {
  display: flex; flex-direction: column; gap: 2px; width: 100%; padding: 10px 16px; text-align: left; font: inherit;
  color: var(--text); background: none; border: 0; cursor: pointer;
}
.spaces__row:hover { background: var(--hover); }
.spaces__row--open { box-shadow: inset 3px 0 0 var(--accent); background: var(--accent-soft); }
.spaces__detail { display: flex; flex-direction: column; gap: 8px; font-size: 13px; }
.spaces__detail h2 { font-size: 16px; margin: 0; }
.spaces__detail p { margin: 0; }
.spaces__member { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
@media (max-width: 1100px) { .spaces__body { grid-template-columns: 1fr; } }
</style>
