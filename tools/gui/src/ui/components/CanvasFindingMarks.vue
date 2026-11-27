<script setup lang="ts">
/**
 * What the type's rules say about the session's content, marked on the picture (CC-B7, SQ-12): an advice is a blue
 * "ⓘ" beside the thing it is about (a reply that answers no call — A450), a warning an amber tag with its code; the
 * finding's sentence is the mark's tooltip. Neither is a dialog and neither blocks Save. A refusal never reaches the
 * picture: the step that would make one is not taken. Names no type.
 */
import { computed } from 'vue'
import type { PicturePlace } from '../../domain/canvasPicture'
import type { DiagramPartFinding } from '../../domain/schemas/diagramParts'

const props = defineProps<{
  findings: readonly DiagramPartFinding[]
  places: readonly PicturePlace[]
  placed: (x: number, y: number) => { left: string; top: string }
}>()

/** Each advice or warning at the first place drawn for each node it is about. */
const marks = computed(() => props.findings.filter((one) => one.severity !== 'error').flatMap((finding) =>
  finding.subjects.flatMap((subject) => {
    const place = props.places.find((one) => one.node === subject)
    return place ? [{ key: `${finding.code}-${subject}`, finding, place }] : []
  })))
</script>

<template>
  <span
    v-for="mark in marks"
    :key="mark.key"
    class="mark"
    :class="mark.finding.severity"
    :style="placed(mark.place.box.x + mark.place.box.width, mark.place.box.y)"
    :title="`${mark.finding.code} · ${mark.finding.message}`"
    :data-testid="`finding-mark-${mark.finding.code}`"
  >{{ mark.finding.severity === 'advice' ? 'ⓘ' : mark.finding.code }}</span>
</template>

<style scoped>
.mark { position: absolute; margin: -8px 0 0 2px; padding: 0 4px; border-radius: 8px; font-size: 11px;
  line-height: 16px; pointer-events: auto; cursor: help; }
.mark.advice { color: var(--accent, #2563eb); font-size: 14px; }
.mark.warning { background: #f59e0b; color: #111; }
</style>
