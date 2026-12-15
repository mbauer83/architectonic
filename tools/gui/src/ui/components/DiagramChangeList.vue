<script setup lang="ts">
/**
 * What Save will write (sketch 01·6), in groups headed in words rather than told apart by colour:
 * **Model** — what every diagram drawing these elements sees — and **Diagram** — what changes on this
 * diagram only, its arranging as the one line "Layout changed" (owner, 2026-11-25) — with the diagram's own
 * content (lanes, steps, fields; sketch 00·7) above it as **Diagram content**. A group with nothing in it is not
 * shown.
 */
import { computed } from 'vue'
import type { PendingChange } from '../../domain/layout/sessionChanges'
import { byWhatTheyChange } from '../../domain/layout/sessionSteps'
import { counted } from '../../domain/countedNoun'
import ActionButton from './ActionButton.vue'

const props = defineProps<{
  changes: readonly PendingChange[]
  /** What holds Save, each one thing to fix (CC-B14): shown first, as **Blocking Save**. */
  blocking?: readonly string[]
  /** Whether Save waits on this list: a button confirms it. */
  confirming: boolean
  saving: boolean
}>()
const emit = defineEmits<{ confirm: [] }>()

const groups = computed(() => byWhatTheyChange(props.changes))
/** How many changes each long heading counts. */
const said = computed(() => ({
  model: counted(groups.value.model.length, 'change'), content: counted(groups.value.content.length, 'change'),
}))
</script>

<template>
  <div
    class="pop"
    role="dialog"
    aria-label="What Save will write"
    data-testid="change-list"
  >
    <h3>Save will write</h3>
    <template v-if="blocking?.length">
      <p
        class="group"
        data-testid="change-group-blocking"
      >
        <span class="tag tag--blocking">Blocking Save</span> fix {{ blocking.length === 1 ? 'this' : 'these' }} first
      </p>
      <ul>
        <li
          v-for="row in blocking"
          :key="row"
        >
          {{ row }}
        </li>
      </ul>
    </template>
    <template v-if="groups.model.length">
      <p
        class="group"
        data-testid="change-group-model"
      >
        <span class="tag tag--model">Model</span> {{ said.model }} to the model — every diagram
        that draws these sees them
      </p>
      <ul>
        <li
          v-for="change in groups.model"
          :key="change.key"
        >
          {{ change.text }}
        </li>
      </ul>
    </template>
    <template v-if="groups.content.length">
      <p
        class="group"
        data-testid="change-group-content"
      >
        <span class="tag">Diagram content</span> {{ said.content }} to what this diagram holds
      </p>
      <ul>
        <li
          v-for="change in groups.content"
          :key="change.key"
        >
          {{ change.text }}
        </li>
      </ul>
    </template>
    <template v-if="groups.diagram.length">
      <p
        class="group"
        data-testid="change-group-diagram"
      >
        <span class="tag">Diagram</span> {{ counted(groups.diagram.length, 'change') }} to this diagram only
      </p>
      <ul>
        <li
          v-for="change in groups.diagram"
          :key="change.key"
        >
          {{ change.text }}
        </li>
      </ul>
    </template>
    <p
      v-if="groups.model.length"
      class="note"
    >
      Model and diagram are written together: if the model refuses one change, nothing is written and you are
      told why.
    </p>
    <p
      v-else
      class="note"
    >
      Only this diagram changes. The model is not touched.
    </p>
    <ActionButton
      v-if="confirming"
      class="confirm"
      variant="primary"
      type="button"
      :busy="saving"
      busy-label="Saving…"
      @click="emit('confirm')"
    >
      Confirm and save
    </ActionButton>
  </div>
</template>

<style scoped>
.pop {
  position: absolute; right: 0; top: calc(100% + 6px); z-index: 20; width: 400px; padding: 10px 12px;
  background: var(--surface); border: 1px solid var(--border-strong); border-radius: 8px; box-shadow: var(--shadow);
  color: var(--text);
}
h3 { font-size: 13px; margin: 0 0 6px; }
.group { font-weight: 600; margin: 0 0 4px; }
.tag {
  background: var(--soft); color: var(--text-2); border-radius: 3px; padding: 1px 6px; font-size: 11px;
  margin-right: 4px;
}
.tag--model { background: var(--warn-soft); color: var(--warn-text); }
.tag--blocking { background: var(--danger, #b91c1c); color: #fff; }
ul { margin: 0 0 6px 16px; padding: 0; }
li { margin-bottom: 3px; }
.note { margin: 4px 0 6px; color: var(--muted); font-size: 11.5px; }
.confirm { display: block; margin-left: auto; }
</style>
