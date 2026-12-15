<script setup lang="ts">
/**
 * Which box is which, while a diagram is edited (B200 5.1): a small word at the top right corner of every box
 * — "automatic" on one the renderer computes, "own" on one the diagram states, and "empty — not saved" on one
 * the session keeps though nothing is in it. The canvas's own marks, drawn over the picture wherever it can
 * be edited, so no download and no reader's view carries them; a box drawn as an element holding its parts is
 * no grouping and has none.
 */
import { computed } from 'vue'
import type { GeometryBox } from '../../../domain/schemas/diagramLayoutGeometry'
import { isAutomaticBox } from '../../../domain/layout/canvasBoxes'
import type { ArrangementSession } from '../../composables/useArrangementSession'

const props = defineProps<{ session: ArrangementSession }>()

/** How far in from the corner a mark sits, and how tall it is, in the picture's own units. */
const INSET = 5
const SIZE = 9

const wordOf = (box: GeometryBox): string | null => {
  if (box.holds_nothing) return 'empty — not saved'
  if (isAutomaticBox(box)) return 'automatic'
  return box.kind === 'authored-grouping' ? 'own' : null
}

const marks = computed(() => {
  const where = props.session.placement.value
  return (props.session.geometry.value?.boxes ?? []).flatMap((box) => {
    const extent = where?.boxes.get(box.alias)
    const word = wordOf(box)
    return extent && word ? [{ alias: box.alias, word, x: extent.right - INSET, y: extent.top + INSET + SIZE }] : []
  })
})
</script>

<template>
  <g
    class="box-marks"
    data-testid="box-marks"
    aria-hidden="true"
  >
    <text
      v-for="mark in marks"
      :key="mark.alias"
      class="box-mark"
      :data-box="mark.alias"
      :x="mark.x"
      :y="mark.y"
      :font-size="SIZE"
      text-anchor="end"
    >
      {{ mark.word }}
    </text>
  </g>
</template>

<style scoped>
/* Drawn on the paper, so in the paper's fixed colours in either theme. */
.box-mark { fill: var(--paper-ink); opacity: 0.7; font-family: system-ui, sans-serif; pointer-events: none; }
</style>
