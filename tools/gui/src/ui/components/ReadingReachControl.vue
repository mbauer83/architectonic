<script setup lang="ts">
/**
 * How far a reading follows the relations: **Incoming** and **Outgoing**, each none · 1 step · 2 steps · all.
 *
 * One control for every surface that offers a reading — the diagram's Reading panel and the graph
 * explorers — so a reach is chosen, named and announced the same way on each.
 */
import type { Reach, ReachSteps } from '../../domain/diagramReading'
import { REACH_STEPS } from '../../domain/diagramReading'

const props = defineProps<{ reach: Reach }>()
const emit = defineEmits<{ 'update:reach': [reach: Reach] }>()

const STEP_LABEL: Record<string, string> = { 0: 'none', 1: '1 step', 2: '2 steps', all: 'all' }
const WAYS = [['incoming', 'Incoming'], ['outgoing', 'Outgoing']] as const
const setReach = (way: keyof Reach, steps: ReachSteps) => emit('update:reach', { ...props.reach, [way]: steps })
</script>

<template>
  <div
    v-for="[way, label] in WAYS"
    :key="way"
    class="row"
  >
    <span class="lbl">{{ label }}</span>
    <span
      class="seg"
      role="group"
      :aria-label="`${label} reach`"
    >
      <button
        v-for="steps in REACH_STEPS"
        :key="steps"
        type="button"
        :aria-pressed="reach[way] === steps"
        :data-reach="`${way}:${steps}`"
        @click="setReach(way, steps)"
      >{{ STEP_LABEL[steps] }}</button>
    </span>
  </div>
</template>

<style scoped src="./ReadingControls.css"></style>
