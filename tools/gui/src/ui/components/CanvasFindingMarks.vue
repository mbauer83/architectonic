<script setup lang="ts">
/**
 * What the type's rules say about the session's content, marked on the picture (CC-B7, SQ-12): an advice is a blue
 * "ⓘ" beside the thing it is about (a reply that answers no call — A450), a warning an amber tag with its code; the
 * finding's sentence is the mark's tooltip. Neither is a dialog and neither blocks Save. A refusal never reaches the
 * picture: the step that would make one is not taken. A loose end a deletion left (AC-26) is a numbered red stub
 * under the step that lost its flow, numbered as the *Blocking Save* rows are; those do block Save. A stub is dragged
 * onto a step to reconnect it: the press on it is the canvas's drag (`useStructureGesture`). Names no type.
 */
import { computed } from 'vue'
import type { PicturePlace } from '../../domain/canvasPicture'
import type { DiagramPartFinding } from '../../domain/schemas/diagramParts'

const props = defineProps<{
  findings: readonly DiagramPartFinding[]
  places: readonly PicturePlace[]
  placed: (x: number, y: number) => { left: string; top: string }
  /** The steps a deletion left without their flow, in the order they are numbered. */
  looseEnds?: readonly string[]
}>()

/** A stub under each loose end, at the foot of the first place drawn for it, with its number. */
const stubs = computed(() => (props.looseEnds ?? []).flatMap((node, index) => {
  const place = props.places.find((one) => one.node === node)
  return place ? [{ node, number: index + 1, x: place.box.x + place.box.width / 2, y: place.box.y + place.box.height }]
    : []
}))

/** A mark's tooltip: the finding's sentence, and — where the stored diagram already had it — that it never blocks Save
 * (CC-B8, AC-19). */
const titleOf = (finding: DiagramPartFinding): string => (finding.stored
  ? `${finding.code} · already in the stored diagram — reported, never blocks Save · ${finding.message}`
  : `${finding.code} · ${finding.message}`)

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
    :title="titleOf(mark.finding)"
    :data-testid="`finding-mark-${mark.finding.code}`"
    :data-stored="mark.finding.stored"
  >{{ mark.finding.severity === 'advice' ? 'ⓘ' : mark.finding.code }}</span>
  <span
    v-for="stub in stubs"
    :key="`loose-${stub.node}`"
    class="stub"
    :style="placed(stub.x, stub.y)"
    :title="`Loose end ${stub.number}: drag it onto a step to reconnect it, or undo`"
    :data-loose-end="stub.node"
    data-testid="loose-end"
  >{{ stub.number }}</span>
</template>

<style scoped>
.mark { position: absolute; margin: -8px 0 0 2px; padding: 0 4px; border-radius: 8px; font-size: 11px;
  line-height: 16px; pointer-events: auto; cursor: help; }
.mark.advice { color: var(--accent, #2563eb); font-size: 14px; }
.mark.warning { background: #f59e0b; color: #111; }
/* A red stub hanging from the step, its number in the disc at its end. */
.stub { position: absolute; margin: 0 0 0 -8px; padding: 14px 0 0; width: 16px; text-align: center;
  font: 700 11px/16px sans-serif; color: #fff; pointer-events: auto; cursor: grab;
  background: linear-gradient(var(--danger, #b91c1c), var(--danger, #b91c1c)) top center / 2px 14px no-repeat,
    radial-gradient(circle, var(--danger, #b91c1c) 8px, transparent 8.5px) bottom center / 16px 16px no-repeat; }
</style>
