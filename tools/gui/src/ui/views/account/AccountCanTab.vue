<script setup lang="ts">
/**
 * What I can do here, and why: the grid of what this account may read and write in this engagement, a
 * cell opened to the roles and policies that decide it — or, for a write it lacks, whom to ask — and the
 * roles the account holds.
 */
import { computed, ref } from 'vue'
import { AccessRefused, explainAccess } from '../../../adapters/http/accessClient'
import type { AccessExplanation } from '../../../domain/schemas/access'
import { kindName, placeName, type GridPlace } from '../../../domain/accessGrid'
import { grantsHere } from '../../../domain/accessRoles'
import { useAccess } from '../../composables/useAccess'
import AccessGridTable from '../../components/AccessGridTable.vue'
import AccessExplanationPanel from '../../components/AccessExplanationPanel.vue'
import GrantLine from '../../components/GrantLine.vue'

const { state } = useAccess()
const cells = computed(() => state.value?.mask?.cells ?? [])
const throughGroups = computed(() => new Set((state.value?.grants?.through_groups ?? []).map((grant) => grant)))
const roles = computed(() => (state.value === null ? [] : grantsHere(state.value)))

const openKey = ref<string | null>(null)
const heading = ref('')
const explanation = ref<AccessExplanation | null>(null)
const failure = ref<string | null>(null)

const open = async (place: GridPlace, kind: string): Promise<void> => {
  openKey.value = `${place.key}|${kind}`
  heading.value = `${placeName(place)} · ${kindName(kind)}`
  explanation.value = null
  failure.value = null
  try {
    explanation.value = await explainAccess({ kind, space: place.space })
  } catch (error) {
    failure.value = error instanceof AccessRefused ? error.message : 'The server could not be reached.'
  }
}
</script>

<template>
  <section
    class="can"
    data-testid="what-i-can-do"
  >
    <div class="can__grid">
      <AccessGridTable
        :cells="cells"
        :open-key="openKey"
        @open="open"
      />
      <AccessExplanationPanel
        v-if="openKey"
        :heading="heading"
        :explanation="explanation"
        :failure="failure"
      />
    </div>
    <h2 class="section-title">
      Your roles
    </h2>
    <p
      v-if="state?.principal?.system_administrator"
      class="page-lead"
    >
      <strong>System administrator</strong>: reaches everything in every engagement.
    </p>
    <p
      v-else-if="roles.length === 0"
      class="page-lead"
    >
      None here.
    </p>
    <ul class="can__roles">
      <li
        v-for="grant in roles"
        :key="`${grant.role}|${grant.engagement}|${grant.space}|${grant.subject_id}`"
      >
        <GrantLine
          :grant="grant"
          :through-group="throughGroups.has(grant)"
        />
      </li>
    </ul>
  </section>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.can__grid { display: flex; flex-wrap: wrap; gap: 20px; align-items: flex-start; }
.can__roles { list-style: none; margin: 0; padding: 0; max-width: 720px; font-size: 13px; }
.can__roles li { padding: 6px 0; border-bottom: 1px solid var(--hair); }
</style>
