<script setup lang="ts">
/**
 * The policies in force: when and by whom they were activated, the roles they define, the text itself
 * read only, and the system administrators' floor. Places held back since an upgrade are said in one
 * line with *Preview activating again*. *Edit* opens the text for a preview; the activations before it
 * can be compared and their text used again.
 */
import { computed, onMounted, ref } from 'vue'
import { AccessRefused } from '../../../adapters/http/accessClient'
import { readPolicySet } from '../../../adapters/http/policyClient'
import type { PolicySet } from '../../../domain/schemas/accessAdministration'
import { roleName } from '../../../domain/accessRoles'
import { shownWhen } from '../../../domain/posixTime'
import { useAdministrationNames } from '../../composables/useAdministrationNames'
import PolicyEditor from '../../components/policies/PolicyEditor.vue'
import PolicyHistory from '../../components/policies/PolicyHistory.vue'

const names = useAdministrationNames()
const policySet = ref<PolicySet | null>(null)
const failure = ref<string | null>(null)
const draft = ref<string | null>(null)
const showHistory = ref(false)

const heldPlaces = computed(() =>
  new Set((policySet.value?.awaiting_reactivation ?? []).map((cell) => `${cell.repository}|${cell.space ?? ''}`)).size)

const load = async (): Promise<void> => {
  try {
    policySet.value = await readPolicySet()
  } catch (error) {
    failure.value = error instanceof AccessRefused ? error.message : 'The server could not be reached.'
  }
}
const edit = (text: string): void => {
  draft.value = text
  showHistory.value = false
}
const activated = async (): Promise<void> => {
  await load()
}

onMounted(async () => {
  await Promise.all([names.load(), load()])
})
</script>

<template>
  <div class="policies">
    <div class="actions policies__head">
      <h1 class="page-title">
        Policies
      </h1>
      <button
        v-if="policySet && draft === null"
        type="button"
        class="btn btn--primary"
        @click="edit(policySet.policies)"
      >
        Edit
      </button>
    </div>
    <p
      v-if="failure"
      class="notice notice--danger"
      role="alert"
    >
      {{ failure }}
    </p>
    <p
      v-if="heldPlaces > 0 && policySet"
      class="notice notice--warn"
      data-testid="held-back"
    >
      {{ heldPlaces }} {{ heldPlaces === 1 ? 'place' : 'places' }} closed since the upgrade. Activate again to open them.
      <button
        type="button"
        class="btn btn--small"
        @click="edit(policySet.policies)"
      >
        Preview activating again
      </button>
    </p>
    <template v-if="policySet">
      <dl
        class="card facts policies__facts"
        data-testid="policies-in-force"
      >
        <dt>In force since</dt>
        <dd>
          {{ policySet.activated_at === null ? 'shipped, never activated' : shownWhen(policySet.activated_at) }}
          <template v-if="policySet.activated_by">
            by {{ names.nameOf(policySet.activated_by) }}
          </template>
        </dd>
        <dt>Engine</dt>
        <dd>{{ policySet.engine_version }}</dd>
        <dt>Roles</dt>
        <dd>
          <span
            v-for="role in policySet.roles"
            :key="role"
            class="chip policies__role"
          >{{ roleName(role) }}</span>
        </dd>
        <dt>Floor</dt>
        <dd>System administrators reach everything; no policy text takes that away.</dd>
      </dl>
      <PolicyEditor
        v-if="draft !== null"
        v-model="draft"
        :name-of="names.nameOf"
        @activated="activated"
        @cancel="draft = null"
      />
      <p
        v-else-if="policySet.policies.trim() === ''"
        class="card policies__none"
        data-testid="policy-text"
      >
        This deployment has no policies of its own; the shipped policies hold.
      </p>
      <details
        v-else
        class="card policies__text"
      >
        <summary>The policy text in force</summary>
        <pre data-testid="policy-text">{{ policySet.policies }}</pre>
      </details>
      <h2 class="section-title">
        <button
          type="button"
          class="btn btn--link"
          :aria-expanded="showHistory"
          @click="showHistory = !showHistory"
        >
          Activations {{ showHistory ? '▾' : '▸' }}
        </button>
      </h2>
      <PolicyHistory
        v-if="showHistory"
        :in-force="policySet.policies"
        :name-of="names.nameOf"
        @use="edit"
      />
    </template>
  </div>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.policies { max-width: 980px; display: flex; flex-direction: column; gap: 12px; }
.policies__head { justify-content: space-between; }
.policies__role { margin-right: 4px; }
.policies__none { font-size: 13px; margin: 0; }
.policies__text summary { cursor: pointer; font-size: 13px; font-weight: 600; }
.policies__text pre { font-size: 12px; max-height: 420px; overflow: auto; margin: 8px 0 0; }
</style>
