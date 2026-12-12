<script setup lang="ts">
/**
 * What follows a diagram's picture on its page: its own icons, the sync and delete panels, and its PlantUML
 * source. The header's Sync and Delete buttons ask the panels here (`requestSync`, `requestDelete`, exposed);
 * the page reloads on `changed`. A deleted diagram leaves for the list of its tier.
 */
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import type { DiagramDetail } from '../../domain'
import DiagramOwnIcons from './DiagramOwnIcons.vue'
import DiagramSyncPanel from './DiagramSyncPanel.vue'
import DiagramDeletePanel from './DiagramDeletePanel.vue'
import PumlSourceToggle from './PumlSourceToggle.vue'

const props = defineProps<{ diagramId: string; detail: DiagramDetail; isGlobalDiagram: boolean }>()
const emit = defineEmits<{ changed: [] }>()
const router = useRouter()
const leave = () => {
  void router.push(props.isGlobalDiagram ? { path: '/diagrams', query: { tier: 'enterprise' } } : '/diagrams')
}

const syncPanel = ref<InstanceType<typeof DiagramSyncPanel> | null>(null)
const deletePanel = ref<InstanceType<typeof DiagramDeletePanel> | null>(null)

defineExpose({
  requestSync: (): void => { syncPanel.value?.requestSync() },
  requestDelete: (): void => { deletePanel.value?.requestDelete() },
})
</script>

<template>
  <DiagramOwnIcons
    v-if="!isGlobalDiagram"
    :diagram-id="diagramId"
    :diagram-entities="detail.diagram_entities ?? {}"
    @shared="emit('changed')"
  />
  <DiagramSyncPanel
    v-if="!isGlobalDiagram"
    ref="syncPanel"
    :diagram-id="diagramId"
    @synced="emit('changed')"
  />

  <DiagramDeletePanel
    ref="deletePanel"
    :diagram-id="diagramId"
    :is-global-diagram="isGlobalDiagram"
    @deleted="leave"
  />

  <PumlSourceToggle
    v-if="detail.puml_source"
    :source="detail.puml_source"
  />
</template>
