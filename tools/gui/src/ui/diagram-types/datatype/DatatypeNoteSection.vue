<script setup lang="ts">
import { computed } from 'vue'

/**
 * The free text stored under an item's `note`, added, edited and removed. *named* is what the surface calls it:
 * a classifier's note is drawn on the picture as a note, while a relation's is what the relation panel shows as its
 * description, so the relation's row names it that, as every other surface does.
 */
const props = withDefaults(defineProps<{ note?: string; named?: string }>(), { note: undefined, named: 'Note' })
const emit = defineEmits<{ update: [note: string | undefined] }>()
const lower = computed(() => props.named.toLowerCase())
</script>

<template>
  <div class="note-section">
    <template v-if="note !== undefined">
      <div class="note-header">
        <span>{{ named }}</span>
        <button
          class="btn btn--small"
          type="button"
          @click="emit('update', undefined)"
        >
          × Remove {{ lower }}
        </button>
      </div>
      <textarea
        rows="2"
        :placeholder="`${named} text…`"
        :aria-label="named"
        :value="note"
        @input="emit('update', ($event.target as HTMLTextAreaElement).value)"
      />
    </template>
    <button
      v-else
      class="add-note"
      type="button"
      @click="emit('update', '')"
    >
      + {{ named }}
    </button>
  </div>
</template>

<style scoped>
.note-section { display: flex; flex-direction: column; gap: 4px; }
.note-header { display: flex; align-items: center; gap: 6px; font-size: 11px; color: var(--muted); }
.add-note { font-size: 11px; color: var(--warn-text); background: none; border: 1px dashed var(--warn-border); border-radius: 4px; padding: 2px 7px; cursor: pointer; }
textarea { width: 100%; resize: vertical; font: inherit; font-size: 12px; padding: 4px 6px; border: 1px solid var(--warn-border); border-radius: 4px; background: var(--warn-soft); box-sizing: border-box; }
</style>
