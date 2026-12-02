<script setup lang="ts">
/**
 * Check access: can this person do this, here — answered in one sentence, with the roles that apply and
 * the policies that decided, and for a refusal the reason, who administers the place and *Give a role…*.
 * *Whole grid* shows everything the person may do in this engagement. An engagement admin asks within
 * the places they administer; the server answers only those.
 */
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { explainAccess, refusalMessage } from '../../../adapters/http/accessClient'
import { listRoles } from '../../../adapters/http/adminAccessClient'
import type { AccessExplanation, Administrator } from '../../../domain/schemas/access'
import type { Role } from '../../../domain/schemas/accessAdministration'
import { kindName, orderedKinds, refusalWords } from '../../../domain/accessGrid'
import { rolePlaces } from '../../../domain/rolePlaces'
import { useAccess } from '../../composables/useAccess'
import { useAdministrationNames } from '../../composables/useAdministrationNames'
import AccessGridTable from '../../components/AccessGridTable.vue'
import GrantLine from '../../components/GrantLine.vue'
import GiveRolesDialog from '../../components/administration/GiveRolesDialog.vue'

const { state } = useAccess()
const route = useRoute()
const names = useAdministrationNames()
const asked = route.query.subject
const subject = ref(typeof asked === 'string' ? asked : (state.value?.principal?.id ?? ''))
const action = ref<'read' | 'write'>('write')
const places = computed(() => rolePlaces(state.value).filter((place) => place.on === 'engagement'))
const place = ref('engagement')
const kinds = computed(() => orderedKinds((state.value?.mask?.cells ?? []).map((cell) => cell.kind)))
const kind = ref('')
const roles = ref<readonly Role[]>([])
const answer = ref<AccessExplanation | null>(null)
const failure = ref<string | null>(null)
const giving = ref(false)
/** The names, roles and default kind are loaded: before that, a check would ask about the whole grid. */
const ready = ref(false)

const chosenPlace = computed(() => places.value.find((candidate) => candidate.key === place.value))
const decision = computed(() => answer.value?.decisions.find((candidate) => candidate.action === action.value) ?? null)
const sentence = computed(() => {
  if (answer.value === null || decision.value === null) return ''
  const who = names.nameOf(answer.value.subject.id)
  const verb = decision.value.permitted ? 'can' : 'cannot'
  const what = kindName(answer.value.kind ?? '').toLowerCase()
  return `${who} ${verb} ${action.value} ${what} in ${chosenPlace.value?.label ?? ''}.`
})
const nameOf = (who: Administrator): string => who.display_name ?? who.login

const ask = async (): Promise<void> => {
  failure.value = null
  try {
    answer.value = await explainAccess({
      subject: subject.value || undefined, kind: kind.value || undefined,
      space: chosenPlace.value?.space ?? null, action: kind.value ? action.value : undefined,
    })
  } catch (error) {
    answer.value = null
    failure.value = refusalMessage(error)
  }
}

onMounted(async () => {
  const [, everyRole] = await Promise.all([names.load(), listRoles().catch(() => [])])
  roles.value = everyRole
  kind.value = kinds.value[0] ?? ''
  ready.value = true
})
</script>

<template>
  <div class="check-access">
    <h1 class="page-title">
      Check access
    </h1>
    <form
      class="actions check-access__ask"
      data-testid="check-access"
      @submit.prevent="ask"
    >
      Can
      <select
        v-model="subject"
        class="input"
        aria-label="Who"
      >
        <option
          v-for="account in names.accounts.value"
          :key="account.id"
          :value="account.id"
        >
          {{ account.display_name ?? account.login }}
        </option>
      </select>
      <select
        v-model="action"
        class="input"
        aria-label="Do what"
      >
        <option value="read">
          read
        </option>
        <option value="write">
          write
        </option>
      </select>
      <select
        v-model="kind"
        class="input"
        aria-label="Which kind"
      >
        <option
          v-for="candidate in kinds"
          :key="candidate"
          :value="candidate"
        >
          {{ kindName(candidate).toLowerCase() }}
        </option>
        <option value="">
          (whole grid)
        </option>
      </select>
      in
      <select
        v-model="place"
        class="input"
        aria-label="Where"
      >
        <option
          v-for="candidate in places"
          :key="candidate.key"
          :value="candidate.key"
        >
          {{ candidate.label }}
        </option>
      </select>
      <button
        type="submit"
        class="btn btn--primary"
        :disabled="!ready"
      >
        Check
      </button>
    </form>
    <p
      v-if="failure"
      class="notice notice--danger"
      role="alert"
    >
      {{ failure }}
    </p>
    <section
      v-if="answer"
      class="card check-access__answer"
      data-testid="access-answer"
    >
      <template v-if="decision">
        <h2 :class="decision.permitted ? 'check-access__yes' : 'check-access__no'">
          {{ sentence }}
        </h2>
        <p
          v-for="grant in decision.grants"
          :key="`${grant.subject_kind}|${grant.subject_id}|${grant.role}|${grant.space}`"
        >
          <GrantLine
            :grant="grant"
            :through-group="grant.subject_kind === 'group'"
          />
        </p>
        <p v-if="!decision.permitted">
          {{ refusalWords(decision.reason) }}
          <template v-if="answer.administered_by.length > 0">
            Administered by {{ answer.administered_by.map(nameOf).join(', ') }}.
          </template>
          <button
            type="button"
            class="btn btn--small"
            @click="giving = true"
          >
            Give a role…
          </button>
        </p>
        <p
          v-if="decision.policies.length > 0"
          class="muted"
        >
          Decided by <code>{{ decision.policies.join(', ') }}</code>
        </p>
      </template>
      <template v-else>
        <h2>Everything {{ names.nameOf(answer.subject.id) }} may do in {{ answer.engagement }}</h2>
        <AccessGridTable :cells="answer.cells" />
        <p
          v-for="grant in answer.grants"
          :key="`${grant.subject_kind}|${grant.subject_id}|${grant.role}|${grant.space}`"
        >
          <GrantLine
            :grant="grant"
            :through-group="grant.subject_kind === 'group'"
          />
        </p>
      </template>
    </section>
    <GiveRolesDialog
      v-if="giving && answer"
      :subjects="[{ kind: 'account', id: answer.subject.id }]"
      :roles="roles"
      :places="rolePlaces(state)"
      :name-of="names.nameOf"
      :start-at="place"
      @cancel="giving = false"
      @done="giving = false; ask()"
    />
  </div>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.check-access { max-width: 1000px; display: flex; flex-direction: column; gap: 12px; }
.check-access__ask { font-size: 14px; }
.check-access__answer { display: flex; flex-direction: column; gap: 8px; font-size: 13px; }
.check-access__answer h2 { font-size: 16px; margin: 0; }
.check-access__answer p { margin: 0; }
.check-access__yes { color: var(--ok-text); }
.check-access__no { color: var(--danger-strong); }
</style>
