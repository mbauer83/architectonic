<script setup lang="ts">
// The relations a promoted entity owns whose other end stays in the engagement, and what becomes of each.
// A reference cannot be the source of a directed relation, so each one is decided here before promoting.
import { computed } from 'vue'
import type { PromotionLeavingRelation, RelationChoice } from '../../domain'

const props = defineProps<{
  relations: readonly PromotionLeavingRelation[]
  loading: boolean
}>()

const emit = defineEmits<{
  choose: [connectionId: string, choice: RelationChoice]
  include: [relation: PromotionLeavingRelation]
}>()

const owed = computed(() => props.relations.filter((relation) => relation.outcome === null).length)

const typeLabel = (connectionType: string): string => connectionType.replace(/^[a-z]+-/, '')

const choiceLabel = (relation: PromotionLeavingRelation, choice: RelationChoice): string =>
  choice === 'downgrade'
    ? `Replace with an ${typeLabel(relation.stand_in ?? 'association')} owned by ${relation.target_name}`
    : 'Leave behind: no relation is kept in the model'
</script>

<template>
  <div
    v-if="props.relations.length"
    class="leaving-box"
    data-testid="promotion-leaving-relations"
  >
    <p class="leaving-head">
      {{ props.relations.length === 1 ? 'One relation ends' : `${props.relations.length} relations end` }}
      at an element that stays in this engagement. The reference that replaces a promoted element cannot
      own a directed relation, so each is decided here. The original is recorded on the reference and
      restored if the promotion is taken back.
    </p>
    <p
      v-if="owed"
      class="leaving-owed"
      data-testid="promotion-leaving-owed"
    >
      {{ owed === 1 ? 'One relation still needs' : `${owed} relations still need` }} a choice before promoting.
    </p>
    <div
      v-for="relation in props.relations"
      :key="relation.connection_id"
      class="leaving-item"
      :data-testid="`leaving-${relation.connection_id}`"
    >
      <p class="leaving-relation">
        <b>{{ relation.source_name }}</b>
        <span class="leaving-type mono">{{ typeLabel(relation.connection_type) }} →</span>
        <b>{{ relation.target_name }}</b>
      </p>
      <p
        v-if="relation.outcome === 'rehome'"
        class="leaving-automatic"
      >
        Kept unchanged, stored with {{ relation.target_name }}.
      </p>
      <fieldset
        v-else
        class="leaving-choices"
      >
        <legend class="sr-only">
          What becomes of the relation from {{ relation.source_name }} to {{ relation.target_name }}
        </legend>
        <label
          v-for="choice in relation.choices"
          :key="choice"
          class="leaving-choice"
        >
          <input
            type="radio"
            :name="`leaving-${relation.connection_id}`"
            :value="choice"
            :checked="relation.outcome === choice"
            :disabled="props.loading"
            @change="emit('choose', relation.connection_id, choice)"
          >
          {{ choiceLabel(relation, choice) }}
        </label>
        <p
          v-if="!relation.choices.includes('downgrade')"
          class="leaving-note"
        >
          No association can be written between these two elements here.
        </p>
      </fieldset>
      <button
        class="btn-include"
        type="button"
        :disabled="props.loading"
        @click="emit('include', relation)"
      >
        + Promote {{ relation.target_name }} as well
      </button>
    </div>
  </div>
</template>

<style scoped>
.leaving-box {
  background: var(--warn-soft); border: 1px solid var(--warn-border); border-radius: 6px; padding: 10px 14px;
  margin-bottom: 14px;
}
.leaving-head { font-size: 12.5px; color: var(--warn-text); margin: 0 0 6px; }
.leaving-owed { font-size: 12.5px; font-weight: 600; color: var(--danger); margin: 0 0 6px; }
.leaving-item { padding: 4px 0; }
.leaving-item + .leaving-item { border-top: 1px dashed var(--warn-border); margin-top: 8px; padding-top: 10px; }
.leaving-relation {
  font-size: 12.5px; color: var(--text); margin: 0 0 4px; display: flex; gap: 6px; align-items: baseline;
  flex-wrap: wrap;
}
.leaving-type { font-size: 11px; color: var(--text-2); }
.leaving-automatic, .leaving-note { font-size: 12px; color: var(--text-2); margin: 0 0 6px; }
.leaving-choices { border: none; margin: 0 0 6px; padding: 0; display: flex; flex-direction: column; gap: 3px; }
.leaving-choice {
  font-size: 12.5px; color: var(--text); display: flex; gap: 6px; align-items: baseline; cursor: pointer;
}
.btn-include {
  background: transparent; color: var(--accent); border: 1px solid var(--accent-border); border-radius: 6px;
  padding: 3px 10px; font-size: 12px; font-weight: 600; cursor: pointer;
}
.btn-include:hover:not(:disabled) { background: var(--accent-soft); }
.btn-include:disabled { opacity: .5; cursor: wait; }
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }
.mono { font-family: monospace; }
</style>
