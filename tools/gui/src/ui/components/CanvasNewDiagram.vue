<script setup lang="ts">
/**
 * Lets the canvases inside it start a new diagram (`canvasNewDiagram.ts`): it provides how the create form is
 * opened, and shows it in a dialog over the canvas. The form opens on the type of the diagram the canvas draws.
 */
import { provide, ref } from 'vue'
import CreateDiagramDialog from './CreateDiagramDialog.vue'
import { newDiagramKey } from './canvasNewDiagram'

defineProps<{ diagramType?: string }>()
const seed = ref<readonly string[] | null>(null)
provide(newDiagramKey, (entityIds) => { seed.value = [...entityIds] })
</script>

<template>
  <slot />
  <CreateDiagramDialog
    v-if="seed"
    :initial-type="diagramType"
    :seed="seed"
    @close="seed = null"
  />
</template>
