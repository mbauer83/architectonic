<script setup lang="ts">
/**
 * Deleting elements from the model asks first (sketch 03·6, B201): the question in the page's words, the
 * relations that go with them, the other diagrams that draw them, that it is undoable until Save, and —
 * where the canvas can — taking them off this diagram only, instead. The model's own rule decides what
 * goes (`canvasDeletion`): an element's relations from it are deleted with it, while a relation into it
 * from an element still there, or another diagram drawing it, keeps Save from deleting it, so each is
 * named. One element or a selection of several; *confirm* answers them in the order Save deletes them.
 * Cancel holds the focus, so Enter on arrival deletes nothing.
 */
import { computed, inject, onMounted, ref } from 'vue'
import { Effect, Exit } from 'effect'
import { modelServiceKey } from '../keys'
import type { ConnectionRecord } from '../../domain/schemas/connections'
import type { DiagramRef } from '../../domain/schemas/diagram-types'
import { stableEntityId } from '../../domain/artifactId'
import { connectionTypeLabel } from '../../domain/connectionTypeLabel'
import { deletionPlan } from '../../domain/layout/canvasDeletion'
import type { CanvasWords } from './canvasWords'

const props = defineProps<{
  elements: readonly { readonly id: string; readonly name: string }[]
  /** The diagram being edited: it draws them too, and is not one of the others. */
  diagramId: string | null
  words: CanvasWords
}>()
const emit = defineEmits<{ confirm: [ids: readonly string[]]; remove: []; cancel: [] }>()
const svc = inject(modelServiceKey)!

/** The elements' relations in the model; null while they are read or when they could not be. */
const relations = ref<readonly ConnectionRecord[] | null>(null)
/** The other diagrams drawing each element, by its id, as its entity read says where it is referenced. */
const drawnElsewhere = ref<ReadonlyMap<string, readonly DiagramRef[]>>(new Map())
const here = computed(() => (props.diagramId === null ? null : stableEntityId(props.diagramId)))

const read = async <A, E>(effect: Effect.Effect<A, E>): Promise<A | null> => {
  const exit = await Effect.runPromiseExit(effect)
  return Exit.isSuccess(exit) ? exit.value : null
}
onMounted(async () => {
  const each = await Promise.all(props.elements.map(async (one) => ({
    id: one.id, links: await read(svc.getConnections(one.id, 'any')), entity: await read(svc.getEntity(one.id)),
  })))
  relations.value = each.some((one) => one.links === null) ? null
    : [...new Map(each.flatMap((one) => one.links ?? []).map((link) => [link.artifact_id, link])).values()]
  drawnElsewhere.value = new Map(each.map((one) => [one.id, (one.entity?.referenced_in_diagrams ?? [])
    .filter((diagram) => stableEntityId(diagram.artifact_id) !== here.value)]))
})
const plan = computed(() => deletionPlan(props.elements.map((one) => one.id), relations.value ?? []))
const going = computed(() => plan.value.order.flatMap(plan.value.going))
const holding = computed(() => plan.value.order.flatMap(plan.value.holding))
const several = computed(() => props.elements.length > 1)
const nameOf = (id: string) => props.elements.find((one) => one.id === id)?.name ?? id
const drawing = computed(() => plan.value.order.flatMap((id) => (drawnElsewhere.value.get(id) ?? [])
  .map((diagram) => ({
    key: `${id}:${diagram.artifact_id}`, text: several.value ? `${nameOf(id)}: ${diagram.name}` : diagram.name,
  }))))
const subject = computed(() =>
  (several.value ? `these ${props.elements.length} elements` : nameOf(props.elements[0]?.id ?? '')))
const sentence = (one: ConnectionRecord) =>
  `${one.source_name} ${connectionTypeLabel(one.conn_type)} ${one.target_name}`
</script>

<template>
  <div class="cp-form">
    <h3 class="cp-title">
      {{ words.deleteQuestion(subject) }}
    </h3>
    <template v-if="relations">
      <p
        class="cp-note"
        data-testid="delete-relations-going"
      >
        {{ going.length ? (several ? 'Their relations go with them:' : 'Its relations go with it:')
          : (several ? 'They have no relations of their own to take with them.'
            : 'It has no relations of its own to take with it.') }}
      </p>
      <ul
        v-if="going.length"
        class="cp-list"
      >
        <li
          v-for="one in going"
          :key="one.artifact_id"
        >
          {{ sentence(one) }}
        </li>
      </ul>
      <template v-if="holding.length">
        <p
          class="cp-note"
          data-testid="delete-relations-holding"
        >
          {{ several ? 'Save cannot delete one while these relations point at it; delete them first:'
            : 'Save cannot delete it while these relations point at it; delete them first:' }}
        </p>
        <ul class="cp-list">
          <li
            v-for="one in holding"
            :key="one.artifact_id"
          >
            {{ sentence(one) }}
          </li>
        </ul>
      </template>
    </template>
    <template v-if="words.deletesFromTheModel && drawing.length">
      <p
        class="cp-note"
        data-testid="delete-diagrams-holding"
      >
        {{ several ? 'Save cannot delete one while another diagram draws it; remove it from them first:'
          : 'Save cannot delete it while other diagrams draw it; remove it from them first:' }}
      </p>
      <ul class="cp-list">
        <li
          v-for="one in drawing"
          :key="one.key"
        >
          {{ one.text }}
        </li>
      </ul>
    </template>
    <p class="cp-note">
      It joins this edit session; until Save, Undo brings it back.
    </p>
    <div class="cp-row-end">
      <button
        type="button"
        class="cp-btn"
        data-autofocus
        @click="emit('cancel')"
      >
        Cancel
      </button>
      <button
        v-if="words.removeEntry"
        type="button"
        class="cp-btn"
        @click="emit('remove')"
      >
        {{ words.removeEntry }} instead
      </button>
      <button
        type="button"
        class="cp-btn cp-btn--danger"
        @click="emit('confirm', plan.order)"
      >
        {{ words.deleteConfirm }}
      </button>
    </div>
  </div>
</template>
