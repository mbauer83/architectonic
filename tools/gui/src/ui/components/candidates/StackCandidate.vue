<script setup lang="ts">
/**
 * *New candidate on top…* on a candidate's page: the button, and in its place while open, the form that names the
 * new candidate and states its core idea. The candidate is created stacked on this one through *candidates*; the
 * page is told its id, to open it.
 */
import { ref } from 'vue'
import { DESCRIPTION_LIMIT } from '../../../domain/schemas/candidates'
import ActionButton from '../ActionButton.vue'
import type { useCandidates } from '../../composables/useCandidates'

const props = defineProps<{ candidates: ReturnType<typeof useCandidates>; candidateId: string; name: string }>()
const emit = defineEmits<{ stacked: [id: string] }>()

const open = ref(false)
const stackName = ref('')
const description = ref('')
const stackOn = async () => {
  const id = await props.candidates.stackOn(props.candidateId, stackName.value.trim(), description.value.trim())
  if (!id) return
  open.value = false
  stackName.value = ''
  description.value = ''
  emit('stacked', id)
}
</script>

<template>
  <ActionButton
    v-if="!open"
    operation="candidates_create_candidate"
    small
    data-testid="stack-candidate"
    @click="open = true"
  >
    New candidate on top…
  </ActionButton>
  <form
    v-else
    class="stack-form"
    @submit.prevent="stackOn"
  >
    <label>Name <input
      v-model="stackName"
      required
      autofocus
    ></label>
    <label>Core idea <input
      v-model="description"
      :maxlength="DESCRIPTION_LIMIT"
      placeholder="In a sentence or two"
      data-testid="stack-description"
    ></label>
    <button
      type="submit"
      class="btn btn--small btn--primary"
      :disabled="!stackName.trim()"
    >
      Stack on {{ name }}
    </button>
    <button
      type="button"
      class="btn btn--small"
      @click="open = false"
    >
      Cancel
    </button>
  </form>
</template>

<style scoped>
.stack-form { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; font-size: 12.5px; }
.stack-form input { font: inherit; margin-left: 4px; }
</style>
